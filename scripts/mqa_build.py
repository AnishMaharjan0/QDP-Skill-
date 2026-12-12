"""Merge volumes + discovery, assign major/secondary roles per money page, rule the expansion pages with
the rmt-qdp-engine SERP arbiter, write the keyword CSV and the workbook."""
import csv
import glob
import json
import pathlib
import re
from collections import Counter, defaultdict

import mqa_core as core
import mqa_fetch as fetch

BUILD, SECTION, MENTION = "BUILD", "NO NEW PAGE - section on the city/industry page", "MENTION on the city/industry page"
HEAD, OOS = "HEAD TERM - belongs on the city/industry page itself", "NO PAGE - SERP is another state"
EXISTS = "EXISTS - own page already wins"
UNMEASURED = "UNVERIFIED - SERP not measurable (QDP)"
# audit of a page that already exists (rmt-qdp-engine retro-audit buckets)
KEEP, FIX = "KEEP - own page wins its slot", "KEEP AND FIX - QDP supports the page, it is not in the top 10"
MERGE, REVIEW = "MERGE INTO PARENT - QDP does not support the page", "REVIEW - split SERP"
NO_DEMAND = "NO MEASURED DEMAND - no phrasing reaches the volume floor"
AUDIT_OOS = "CHECK - SERP is another state"
INV_HEAD = ["url", "kind", "service_page", "axis", "axis_item"]
GREEN, YEL, BLK = "D9EAD3", "F5C518", "0A0A0A"
QDP_TEMPLATE = fetch.QDP_SCRIPTS.parent / "config.template.json"


def qdp_cfg(c):
    """rmt-qdp-engine's own thresholds, overridden by this config's optional 'qdp' block."""
    with open(QDP_TEMPLATE, encoding="utf-8") as f:
        base = json.load(f)
    cfg = {"serp": base["serp"], "self_coverage": base["self_coverage"]}
    for k, v in c.get("qdp", {}).items():
        cfg[k] = {**cfg.get(k, {}), **v}
    return cfg


def num(v):
    """'720' / '24.62' / '5.4k' / '' -> float or None."""
    v = (v or "").strip().lower().replace(",", "")
    if not v:
        return None
    return float(v[:-1]) * 1000 if v.endswith("k") else float(v)


def load_volumes(work):
    vol = {}
    for f in sorted(glob.glob(str(work / "ahrefs_vol_chunk*.csv"))):
        for r in csv.DictReader(open(f, encoding="utf-8")):
            cents = num(r.get("cpc_cents"))
            vol[core.clean(r["keyword"])] = (int(num(r["volume"]) or 0), None if cents is None else cents / 100)
    return vol


def make_inventory(c, work, src=None):
    """Site pages from the sitemap (or a URL list) -> site_pages.csv, each URL read from its slug."""
    urls = fetch.urls_from_file(src) if src else fetch.sitemap_urls(c)
    dom = core.norm_url(c["domain"])
    own = [u for u in urls if core.norm_url(u).split("/")[0] in (dom, "www." + dom)]
    inv = [core.classify_url(c, u) for u in own]
    write_csv(work / "site_pages.csv", INV_HEAD, [[r[k] for k in INV_HEAD] for r in inv])
    print(f"site_pages.csv: {len(own)} own URLs from {'the URL list' if src else 'the sitemap'}:",
          dict(Counter(r["kind"] for r in inv)))
    other = [r["url"] for r in inv if r["kind"] == "other"]
    if other:
        print(f"  REVIEW {len(other)} URLs match no service and no city / industry. A service or place missing from "
              "config? Add it, then re-run:", *other[:40], sep="\n    ")
    if not own:
        print("WARNING no own URLs found: existing pages are known only from config URLs and the SERPs. Re-run "
              "`mqa.py site-pages <work> <urls.csv>` with a crawl or Search Console pages export.")
    return inv


def load_inventory(c, work):
    p = work / "site_pages.csv"
    if not p.exists():
        return make_inventory(c, work)
    with open(p, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def apply_inventory(c, inv):
    """Fill the page URLs the input did not give (city / industry hubs, service pages) and return
    {(axis_item, service_page): [urls of this service + city / industry page]}."""
    found, children = defaultdict(list), defaultdict(list)
    for r in inv:
        if r["kind"] == "child":
            children[(r["axis_item"], r["service_page"])].append(r["url"])
        elif r["kind"] in ("hub", "service"):
            found[r["axis_item"] if r["kind"] == "hub" else r["service_page"]].append(r["url"])
    for name, urls in found.items():
        page = c["_pages"].setdefault(name, {"name": name, "type": c["_axis_items"].get(name, "service"), "url": ""})
        if not page.get("url"):
            page["url"] = min(urls, key=len)  # shortest path = the hub, not a sub-page that also names it
    return children


def existing_urls(c, children, r):
    """This keyword group's own page, if it exists: the service page itself for the main city,
    the service + city / industry page otherwise. The home page is the head term, never audited."""
    if not r["service_page"] or r["service_page"] == c["_home"]:
        return []
    if r["axis"] == "main":
        u = page_url(c, r["service_page"])
        return [u] if u else []
    return children.get((r["axis_item"], r["service_page"]), [])


def load_rows(c, work):
    vol = load_volumes(work)
    rows = []
    for v in json.load(open(work / "variants.json", encoding="utf-8")):
        sv, cpc = vol.get(v["keyword"], (0, None))
        rows.append({**v, "source": "generated", "sv": sv, "cpc": cpc, "excluded": "", "note": "",
                     "page": core.target_page(c, v["service_page"], v["axis"], v["axis_item"])})
    seen = {r["keyword"] for r in rows}
    disc = work / "ahrefs_discovery.csv"
    found = []
    if disc.exists():
        with open(disc, encoding="utf-8") as f:
            found = list(csv.DictReader(f))
    for d in found:
        kw = core.clean(d["keyword"])
        if kw in seen:
            continue
        seen.add(kw)
        m = core.map_keyword(c, kw)
        cents = num(d.get("cpc_cents"))
        rows.append({"keyword": kw, "term": "", "phrasing": "discovered", "source": "Ahrefs discovery",
                     "sv": int(num(d["volume"]) or 0), "cpc": None if cents is None else cents / 100, **m,
                     "page": core.target_page(c, m["service_page"], m["axis"], m["axis_item"]) if not m["excluded"] else ""})
    children = apply_inventory(c, load_inventory(c, work))
    for r in rows:
        r["existing"] = existing_urls(c, children, r)
    return rows


def load_overrides(work):
    """Claude's corrections to auto result classes: serp_overrides.csv = keyword,position,result_class."""
    p, out = work / "serp_overrides.csv", defaultdict(dict)
    for r in csv.DictReader(open(p, encoding="utf-8")) if p.exists() else []:
        out[core.clean(r["keyword"])][int(r["position"])] = r["result_class"].strip().upper()
    return out


def page_url(c, name):
    p = c["_pages"].get(name)
    return fetch.full_url(c, p["url"]) if p and p.get("url") else ""


def in_scope(c, r):
    """Every page that already exists is audited; new pages are ruled per qdp_scope."""
    scope = c.get("qdp_scope", "expansion")
    return bool(r.get("existing")) or scope == "all" or (scope == "expansion" and r["axis"] in ("area", "industry"))


def parent_name(c, r):
    """The page a group's keywords fall back to: the city / industry page (else the service page);
    the home page for a main-city service page."""
    if r["axis"] == "main":
        return c["_home"]
    return r["axis_item"] if page_url(c, r["axis_item"]) else r["service_page"]


def serp_need(c, rows):
    return {r["keyword"]: fetch.serp_location(c, r["axis"], r["axis_item"]) for r in rows
            if in_scope(c, r) and not r["excluded"] and r["sv"] >= c["min_volume"] and r["service_page"] != c["_home"]}


def score(c, work, rows, cache):
    from serp_score import score_serp  # rmt-qdp-engine, on sys.path via mqa_fetch
    cfg, overrides = qdp_cfg(c), load_overrides(work)
    for r in rows:
        r.update(serp="", oos=False, qdp="", s3="", top3=None, D=None, PWD=0, override="", ded=None, blocked=None, ex="",
                 own_child="")
        e = cache.get(r["keyword"])
        if not fetch.results_ok(e) or not in_scope(c, r) or r["excluded"] or r["service_page"] == c["_home"]:
            continue
        org = e["results"]
        parents = ([page_url(c, c["_home"])] if r["axis"] == "main"
                   else [page_url(c, r["axis_item"]), page_url(c, r["service_page"])])
        q = core.qdp_rows(c, r["service_page"], r["axis_item"], org, overrides.get(r["keyword"]),
                          parent_urls=parents, child_urls=r["existing"])
        v = score_serp(q, cfg)
        r.update(serp=e["provider"], oos=r["axis"] == "area" and core.out_of_state(c, r["axis_item"], org),
                 qdp=v["verdict"], s3=v["s3_state"], top3=v["top3_dedicated"], D=v["D"], PWD=v["PWD"] or 0,
                 override=(v.get("self_coverage") or {}).get("override") or "", ded=v.get("dedicated_count"),
                 blocked=v.get("head_blocked_slots"),
                 own_child=next((f"#{x['position']} {x['url']}" for x in q if x["own_role"] == "CHILD"), ""),
                 ex=" | ".join(re.sub(r"^https?://(www\.)?", "", x["url"])[:70]
                               for x in q if x["result_class"] == "DEDICATED_EXACT")[:220])


def page_verdict(c, service_page, g):
    """BUILD needs volume >= min_volume AND an in-state QDP S3=STRONG SERP that is not self-covered."""
    if service_page == c["_home"]:
        return HEAD, None
    checked = [r for r in g if r["sv"] >= c["min_volume"] and r["serp"]]
    in_state = [r for r in checked if not r["oos"]]
    if checked and not in_state:
        return OOS, None
    best = max(in_state, key=lambda r: (r["s3"] == "STRONG", r["top3"] or 0, r["PWD"], r["sv"]), default=None)
    if any(r["override"] == "CONFIRMED_CHILD" for r in in_state):
        return EXISTS, best
    if best and best["s3"] == "STRONG" and best["override"] not in ("SECTION_OR_COMPONENT", "FAILED_CHILD"):
        return BUILD, best
    if in_state and all(r["s3"] == "NOT_PROVIDED" for r in in_state):
        return UNMEASURED, best
    return (SECTION, best) if g[0]["sv"] >= c["min_volume"] else (MENTION, best)


def audit_verdict(c, g, parent):
    """A page that exists, judged like rmt-qdp-engine's retro-audit: the SERP (S3) and the
    self-coverage override decide. -> (verdict, best keyword row, what to do)."""
    mv = c["min_volume"]
    ask = f"Check its Search Console clicks first; if they are low, move its content into a section on '{parent}' and 301 it there."
    if not any(r["sv"] >= mv for r in g):
        return NO_DEMAND, None, f"No phrasing has >= {mv} searches a month. {ask}"
    checked = [r for r in g if r["sv"] >= mv and r["serp"]]
    in_state = [r for r in checked if not r["oos"]]
    if checked and not in_state:
        return AUDIT_OOS, None, f"Searches for this place return another state's town. {ask}"
    best = max(in_state, key=lambda r: (r["s3"] == "STRONG", r["top3"] or 0, r["PWD"], r["sv"]), default=None)
    won = next((r for r in in_state if r["override"] == "CONFIRMED_CHILD"), None)
    if won:
        return KEEP, won, f"Protect it: holds {won['own_child'].split()[0]} for '{won['keyword']}'. Do not merge it."
    lost = next((r for r in in_state if r["override"] == "FAILED_CHILD"), None)
    if lost:
        return MERGE, lost, f"Own '{parent}' outranks it for '{lost['keyword']}' (QDP FAILED_CHILD). {ask}"
    if not in_state or all(r["s3"] == "NOT_PROVIDED" for r in in_state):
        return UNMEASURED, best, "Re-pull the SERP with another provider or classify results by hand (serp_overrides.csv)"
    if best["s3"] == "STRONG" and best["override"] != "SECTION_OR_COMPONENT":
        return FIX, best, (f"The SERP wants a dedicated page for '{best['keyword']}' and this one is not in the top 10: "
                           f"strengthen its content and link to it from '{parent}'.")
    if best["s3"] == "PARTIAL":
        return REVIEW, best, (f"Split SERP for '{best['keyword']}': keep and fix it only if it holds evidence '{parent}' "
                              f"cannot (rmt-qdp-engine S1/S2); otherwise merge. {ask}")
    why = ("own parent already holds the slot (SECTION_OR_COMPONENT)" if best["override"] == "SECTION_OR_COMPONENT"
           else "the top 3 are hub pages, not dedicated ones")
    return MERGE, best, f"QDP: {why}. {ask}"


def action(verdict, status, head, linked, top_kw):
    has_sec, has_text = status == "H2/H3 section exists", status == "mentioned in text only"
    link = " + add link to the service page" if linked == "no" else ""
    if verdict == BUILD:
        return (f"Build page; link it from the existing '{head}' section" if has_sec
                else "Build page + add a linked section on the city/industry page")
    if verdict == EXISTS:
        return "Keep and strengthen the existing page; it already holds the slot"
    if verdict == UNMEASURED:
        return "Re-pull the SERP with another provider or classify results by hand (serp_overrides.csv)"
    if verdict == SECTION:
        if has_sec:
            return f"Section exists ('{head}'): expand it to target '{top_kw}'{link}"
        return f"Add an H2/H3 section for '{top_kw}'" + (" (only a passing mention now)" if has_text else "") + link
    if verdict == MENTION:
        return ("Already covered" + link) if has_sec or has_text else f"Add a mention of '{top_kw}'{link}"
    if verdict == HEAD:
        return "Target on the city/industry page itself (see its keyword list)"
    return ""


def decisions(c, work, rows):
    groups = defaultdict(list)
    for r in rows:
        if in_scope(c, r) and not r["excluded"] and r["sv"] > 0:
            groups[(r["axis_item"], r["service_page"])].append(r)
    items = {item: page_url(c, item) for item, _ in groups}
    live = fetch.load_live_pages(c, work, items) if any(items.values()) else {}
    bad = {k: v["status"] for k, v in live.items() if v["status"] != 200 or not v.get("found_content_block")}
    if bad:
        print("WARNING live pages not usable (check content markers / URLs):", bad)
    out = []
    for (item, sp), g in groups.items():
        g.sort(key=lambda r: -r["sv"])
        existing = g[0]["existing"]
        status, head, linked = (fetch.presence(c, live, item, core.service_tokens(c, sp), page_url(c, sp))
                                if c["_axis_items"].get(item) != "main" else ("", "", ""))
        if existing:
            v, best, todo = audit_verdict(c, g, parent_name(c, g[0]))
            if len(existing) > 1:
                todo += f" {len(existing)} URLs target this one search: keep the strongest, 301 the rest."
        else:
            v, best = page_verdict(c, sp, g)
            todo = action(v, status, head, linked, g[0]["keyword"])
        b = best or {}
        own = next((r["own_child"] for r in g if r["own_child"]), "")
        out.append({"axis_page": item, "axis": c["_axis_items"].get(item, ""), "service_page": sp,
                    "mode": "Audit (page exists)" if existing else "New page?", "existing": " | ".join(existing)
                    or (own.split(" ", 1)[1] + " (found in SERP)" if own else ""), "own_rank": own.split(" ")[0],
                    "verdict": v, "action": todo, "status": status, "heading": head,
                    "linked": linked, "total_sv": sum(r["sv"] for r in g), "n": len(g), "top_kw": g[0]["keyword"],
                    "top_sv": g[0]["sv"], "best_kw": b.get("keyword", ""), "qdp": b.get("qdp", ""), "top3": b.get("top3"),
                    "D": b.get("D"), "override": b.get("override", ""), "serp": b.get("serp", ""), "ex": b.get("ex", ""),
                    "all": "; ".join(f"{r['keyword']} ({r['sv']})" for r in g[:12])})
    order = {v: i for i, v in enumerate([MERGE, FIX, REVIEW, AUDIT_OOS, NO_DEMAND, KEEP, BUILD, EXISTS, UNMEASURED,
                                          SECTION, MENTION])}
    out.sort(key=lambda d: (d["mode"] != "Audit (page exists)", order.get(d["verdict"], 99), -d["total_sv"]))
    verdict_of = {(d["axis_page"], d["service_page"]): d["verdict"] for d in out}
    for r in rows:
        r["decision"] = verdict_of.get((r["axis_item"], r["service_page"]), "") if in_scope(c, r) else ""
    return out


def page_order(c, rows):
    names = [p["name"] for p in c["pages"]]
    names += [n for n in dict.fromkeys(r["page"] for r in rows) if n and n not in names]
    return names


def keyword_sheet(c, rows):
    """Per money page: rows with any data (SV or CPC), roles assigned. -> [(page, [rows])]."""
    by_page = defaultdict(list)
    for r in rows:
        if not r["excluded"] and r["page"] and (r["sv"] > 0 or (r["cpc"] or 0) > 0):
            by_page[r["page"]].append(r)
    return [(p, core.assign_roles(c, by_page[p])) for p in page_order(c, rows) if by_page.get(p)]


# ------------------------------------------------------------------ writers

KW_HEAD = ["Money Pages", "Keywords", "SV", "CPC", "Role", "Placement", "Context", "Page decision", "Note"]


def kw_lines(sheet):
    """Their sheet's layout: page name on its first row only, one blank row between pages."""
    out = []
    for page, rs in sheet:
        for i, r in enumerate(rs):
            out.append([page if i == 0 else "", r["keyword"], r["sv"], round(r["cpc"] or 0, 2), r["role"],
                        r["placement"], r["context"], r.get("decision", ""), r["note"]])
        out.append([""] * len(KW_HEAD))
    return out


def write_csv(path, head, lines):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(head)
        w.writerows(lines)


def styled_sheet(wb, title, head, rows, widths, tab, fills=None):
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    ws = wb.create_sheet(title[:31])
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = tab
    thin = Side(style="thin", color="DDDDDD")
    for j, h in enumerate(head, 1):
        cell = ws.cell(1, j, h.upper())
        cell.font = Font(name="Outfit", bold=True, size=9.5, color=YEL)
        cell.fill = PatternFill("solid", fgColor=BLK)
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(j)].width = widths[j - 1]
    for i, r in enumerate(rows, 2):
        fill = (fills or {}).get(i - 2) or ("FFFFFF" if i % 2 else "F7F7F7")
        for j, v in enumerate(r, 1):
            cell = ws.cell(i, j, v)
            cell.font = Font(name="Outfit", size=9.5, bold=j == 1)
            cell.fill = PatternFill("solid", fgColor=fill)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(head))}{len(rows) + 1}"
    return ws


METHOD = [
    ("Keyword list", "Generated: every entity form x term template x city/industry form x phrasing. Discovered: "
                     "Ahrefs Matching Terms per city/industry seed. Every keyword is kept in All Keywords Checked."),
    ("Volume / CPC", "Ahrefs Keywords Explorer, country US. CPC is returned in cents and shown in USD. "
                     "CPC 0 means no ad data, not no value."),
    ("Context", "Versions that differ only by location form (city, state, zip, 'in'), word order, plural/singular, "
                "abbreviation/full form or a configured synonym are one context."),
    ("Major", "Per context: the highest-CPC version with search volume that uses the page's own entity term. "
              "Equal CPC goes to the higher SV. Majors go in headings and top sections; the page's first major "
              "is the H1/title keyword."),
    ("Secondary", "Every other version in the context, including synonyms and versions with no volume: later or "
                  "in-between sections, schema alternateName, anchors, minor mentions."),
    ("Existing pages", "Read from the site's XML sitemap (or a URL list) by slug: service + city / industry pages, "
                       "city / industry pages and service pages. The input file does not have to say which exist."),
    ("Page audit", "Every page that exists (service pages and service + city / industry pages) is scored on its own "
                   "keywords' live SERPs with the rmt-qdp-engine arbiter, like its retro-audit: KEEP when it holds "
                   "its slot (CONFIRMED_CHILD); MERGE when its own parent outranks it (FAILED_CHILD) or the top 3 "
                   "are hub pages; KEEP AND FIX when the SERP wants a dedicated page (S3 STRONG) and it is not in "
                   "the top 10; REVIEW on a split SERP. MERGE is a SERP ruling only: check Search Console clicks "
                   "before any 301."),
    ("New page decision", "Pages that do not exist, for area cities and industries (qdp_scope). BUILD needs >= "
                          "{min_volume} monthly searches AND a live SERP rated S3 STRONG by the rmt-qdp-engine "
                          "arbiter (2-3 of the top 3 contestable slots are dedicated pages) without a self-coverage "
                          "override."),
    ("Limits", "SERP result classes are auto-labelled; Claude reviews BUILD and borderline rows. One SERP snapshot "
               "per keyword. Ahrefs volume is US-wide, so same-name towns elsewhere can inflate it."),
]


def write_outputs(c, work, rows, sheet, decs):
    import openpyxl
    prefix = c.get("output_prefix", "money-qdp")
    lines = kw_lines(sheet)
    write_csv(work / f"{prefix}-keywords.csv", KW_HEAD, lines)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    fills = {i: GREEN for i, l in enumerate(lines) if l[4] == "Major"}
    styled_sheet(wb, "Money Page Keywords", KW_HEAD, lines, [22, 42, 8, 8, 11, 30, 26, 26, 48], YEL, fills)
    if decs:
        dh = ["City / industry", "Axis", "Service page", "Type", "Existing page", "Own page rank", "Verdict",
              "What to do", "City / industry page now", "Existing heading",
              "Links to service page", "Total SV (all phrasings)", "Keywords with volume", "Top keyword", "Top kw SV",
              "Best SERP keyword", "QDP SERP verdict", "Top-3 dedicated", "Density D", "Self-coverage override",
              "SERP provider", "Dedicated pages (exact)", "All keywords in group (SV)"]
        styled_sheet(wb, "Page Decisions", dh, [list(d.values()) for d in decs],
                     [18, 9, 20, 14, 36, 8, 28, 48, 18, 24, 10, 10, 9, 32, 8, 32, 24, 8, 8, 16, 10, 44, 70], "2E7D32")
    rows = sorted(rows, key=lambda r: (r["excluded"] != "", -r["sv"], r["keyword"]))
    styled_sheet(wb, f"All Keywords Checked ({len(rows):,})",
                 ["Keyword", "Source", "Money page", "Service page", "Axis", "City / industry", "Phrasing", "SV", "CPC",
                  "SERP provider", "QDP SERP verdict", "Top-3 dedicated", "Density D", "Self-coverage override",
                  "Own page rank", "Dedicated pages (exact)", "Excluded", "Note"],
                 [[r["keyword"], r["source"], r["page"], r["service_page"], r["axis"], r["axis_item"], r["phrasing"],
                   r["sv"], round(r["cpc"] or 0, 2), r.get("serp", ""), r.get("qdp", ""), r.get("top3"), r.get("D"),
                   r.get("override", ""), r.get("own_child", ""), r.get("ex", ""), r["excluded"], r["note"]] for r in rows],
                 [38, 14, 20, 20, 8, 16, 16, 8, 8, 10, 24, 8, 8, 16, 30, 40, 26, 30], BLK)
    styled_sheet(wb, "Method", ["Item", "Detail"], [[k, v.format(**c)] for k, v in METHOD], [18, 130], "888888")
    out = work / f"{prefix}.xlsx"
    wb.save(out)
    return work / f"{prefix}-keywords.csv", out


def build(work):
    c = core.load_config(work)
    rows = load_rows(c, work)
    assert len({r["keyword"] for r in rows}) == len(rows), "duplicate keywords after merge"
    need = serp_need(c, rows)
    cache = fetch.fetch_serps(c, work, need) if need else {}
    score(c, work, rows, cache)
    decs = decisions(c, work, rows)
    sheet = keyword_sheet(c, rows)
    paths = write_outputs(c, work, rows, sheet, decs)
    print(*[p.name for p in paths], "| pages", len(sheet), "| keywords", len(rows),
          "| majors", sum(r["role"] == "Major" for _, rs in sheet for r in rs),
          "| decisions", dict(Counter(d["verdict"] for d in decs)))
    return decs


# ------------------------------------------------------------------ roles on an existing keyword sheet

def read_sheet(path):
    """A hand-built sheet with Money Pages / Keywords / SV / CPC columns (page name on its first row only)."""
    with open(path, encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    head = [core.clean(h) for h in rows[0]]
    col = {k: next(i for i, h in enumerate(head) if h.startswith(k)) for k in ("money page", "keyword", "sv", "cpc")}
    out, page = [], ""
    for r in rows[1:]:
        page = (r[col["money page"]].strip() if col["money page"] < len(r) and r[col["money page"]].strip() else page)
        kw = core.clean(r[col["keyword"]]) if col["keyword"] < len(r) else ""
        if not kw:
            continue
        sv, cpc = num(r[col["sv"]]) or 0, num(r[col["cpc"]])
        note = ""
        if sv != int(sv) and cpc is not None and cpc == int(cpc) and cpc >= 10:
            sv, cpc, note = cpc, sv, "SV and CPC looked swapped in the input (SV was not a whole number): swapped"
        out.append({"page": page, "keyword": kw, "sv": int(sv), "cpc": cpc, "note": note})
    return out


def roles_only(sheet_path, work):
    c = core.load_config(work)
    rows = read_sheet(sheet_path)
    flagged = [r["keyword"] for r in rows if r["note"]]  # input fixes, before roles add their own notes
    by_page = defaultdict(list)
    for r in rows:
        by_page[r["page"]].append(r)
    sheet = [(p, core.assign_roles(c, rs)) for p, rs in by_page.items()]
    import openpyxl
    lines = kw_lines(sheet)
    stem = pathlib.Path(sheet_path).stem
    write_csv(work / f"{stem} - roles.csv", KW_HEAD, lines)
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    styled_sheet(wb, "Money Page Keywords", KW_HEAD, lines, [22, 42, 8, 8, 11, 30, 26, 26, 48], YEL,
                 {i: GREEN for i, l in enumerate(lines) if l[4] == "Major"})
    wb.save(work / f"{stem} - roles.xlsx")
    print(f"{len(rows)} keywords, {len(sheet)} pages, {sum(l[4] == 'Major' for l in lines)} majors"
          + (f" | input fixes: {flagged}" if flagged else ""))
    return sheet
