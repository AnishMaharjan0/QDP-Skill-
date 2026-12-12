"""Network: live Google top-10 per keyword (provider chain, cached) and live axis pages via curl (cached).

Reuses rmt-qdp-engine's provider clients (serp_fetch.py) instead of copying them.
"""
import csv
import datetime
import html
import json
import os
import pathlib
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

QDP_SCRIPTS = pathlib.Path.home() / ".claude/skills/rmt-qdp-engine/scripts"
sys.path.insert(0, str(QDP_SCRIPTS))
import serp_fetch as qdp_fetch  # noqa: E402  (rmt-qdp-engine)

KEY_VARS = ("SERPER_API_KEY", "DATAFORSEO_LOGIN", "AHREFS_API_KEY")


def read_json(p, default):
    if not p.exists():
        return default
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def write_json(p, data):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)


def env():
    """Keys from ~/.claude/.env (the file rmt-qdp-engine reads) overridden by the process env."""
    return {**qdp_fetch.load_env(), **os.environ}


def _items(doc):
    """A provider document (normalised or raw DataForSEO) -> [{pos, title, link}]."""
    if doc.get("provider"):
        items = doc.get("items") or []
    else:
        items = next((it for _, it, _ in qdp_fetch.extract_organic(doc)), [])
    return [{"pos": it["position"], "title": it["title"], "link": it["url"]} for it in items]


def p_dataforseo(kw, loc, c, e):
    """DataForSEO located by NAME (city), falling back to the state for towns it does not know."""
    if not (e.get("DATAFORSEO_LOGIN") and e.get("DATAFORSEO_PASSWORD")):
        return None
    for location in (loc, f"{c['state']},United States"):
        resp = qdp_fetch.post(qdp_fetch.ORGANIC, [{"keyword": kw, "location_name": location.replace(", ", ","),
                                                   "language_code": "en", "depth": 10}], e)
        task = (resp.get("tasks") or [{}])[0]
        if task.get("status_code") == 20000:
            return _items(resp)
        if task.get("status_code") not in (40501, 40503):  # anything but "invalid location" is fatal for this kw
            raise RuntimeError(f"DataForSEO {task.get('status_code')} {task.get('status_message')}")
    return []


def p_serper(kw, loc, c, e):
    doc = qdp_fetch.p_serper(kw, {"location_name": loc, "country": "us"}, e, 10)
    return None if doc is None else _items(doc)


def p_ahrefs(kw, loc, c, e):
    """Country-level only (no city), and often empty for low-volume keywords."""
    doc = qdp_fetch.p_ahrefs(kw, {"country": "us"}, e, 10)
    return None if doc is None else _items(doc)


PROVIDERS = {"serper": p_serper, "dataforseo": p_dataforseo, "ahrefs": p_ahrefs}


def serp_location(c, axis, axis_item):
    """Area city -> that city; main city and industries -> the main city."""
    city = axis_item if axis == "area" else c["main_location"]["name"]
    return f"{city}, {c['state']}, United States"


def fetch_one(kw, loc, c, e):
    tried = []
    for name in c["serp_providers"]:
        try:
            res = PROVIDERS[name](kw, loc, c, e)
        except Exception as ex:  # provider down / out of credit -> next provider, keep the reason
            tried.append(f"{name}: {ex}")
            continue
        if res is None:
            tried.append(f"{name}: no key")
        elif res:
            return {"provider": name, "location": loc if name != "ahrefs" else "United States (Ahrefs, not city-located)",
                    "retrieved_at": datetime.date.today().isoformat(), "results": res}
        else:
            tried.append(f"{name}: no results")
    return {"provider": None, "error": "; ".join(tried)}


def results_ok(entry):
    return bool(entry and entry.get("results"))


def fetch_serps(c, work, need):
    """need: {keyword: location}. Cached in serp_cache.json; only missing keywords are fetched."""
    p = pathlib.Path(work) / "serp_cache.json"
    cache = read_json(p, {})
    todo = {k: v for k, v in need.items() if not results_ok(cache.get(k))}
    print(f"SERP: {len(need) - len(todo)} cached, {len(todo)} to fetch via {c['serp_providers']}")
    if not todo:
        return cache
    e = env()
    if not any(e.get(k) for k in KEY_VARS):
        raise SystemExit(f"{len(todo)} keywords need a SERP and no provider key is set. Set SERPER_API_KEY / "
                         "DATAFORSEO_LOGIN+PASSWORD / AHREFS_API_KEY for this one command, or fill serp_cache.json "
                         "via the MCP route (`mqa.py serp-todo`, references/agent-prompts.md).")
    with ThreadPoolExecutor(8) as ex:
        for k, res in zip(todo, ex.map(lambda k: fetch_one(k, todo[k], c, e), todo)):
            cache[k] = res
    write_json(p, cache)
    failed = [k for k in todo if not results_ok(cache[k])]
    if failed:
        print(f"WARNING {len(failed)} keywords have no SERP from any provider, e.g. {failed[:3]}: {cache[failed[0]]['error']}")
    return cache


# ------------------------------------------------------------------ live axis pages

def _strip(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip().lower()


def extract(c, raw):
    """Main content only (between the configured markers) so menus and footers do not count as mentions."""
    start = raw.find(c["content_start_marker"])
    end = raw.find(c["content_end_marker"], start) if start != -1 else -1
    body = raw[start:end if end != -1 else None] if start != -1 else raw
    body = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", body, flags=re.S)
    heads = [(int(lv), _strip(t)) for lv, t in re.findall(r"<h([1-4])[^>]*>(.*?)</h\1>", body, re.S)]
    dom = re.escape(c.get("domain", ""))
    links = sorted(set(re.findall(rf'href="(?:https?://(?:www\.)?{dom})?(/[^"#?]*)', body)))
    return {"found_content_block": start != -1, "headings": heads, "text": _strip(body), "links": links}


def full_url(c, url):
    return url if url.startswith("http") else f"https://{c['domain']}{url}"


def curl(url, timeout=60):
    """-> (200 or an error string, body). curl, not urllib (urllib hit IncompleteRead on ~1 MB pages
    through the sandbox proxy)."""
    r = subprocess.run(["curl", "-sL", "--compressed", "--max-time", str(timeout), "-w", "\n%{http_code}", url],
                       capture_output=True)
    raw, _, code = r.stdout.decode("utf-8", "ignore").rpartition("\n")
    return (200 if r.returncode == 0 and code == "200" else f"error: curl {r.returncode} http {code}"), raw


def load_live_pages(c, work, items):
    """items: {page name: url}. Cached in live_pages.json."""
    p = pathlib.Path(work) / "live_pages.json"
    pages = read_json(p, {})
    for name, url in items.items():
        if not url or (name in pages and pages[name]["status"] == 200):
            continue
        url = full_url(c, url)
        status, raw = curl(url)
        pages[name] = ({"url": url, "status": 200, **extract(c, raw)} if status == 200 else
                       {"url": url, "status": status, "headings": [], "text": "", "links": []})
    write_json(p, pages)
    return pages


def sitemap_urls(c, limit=5000):
    """Every page URL in the site's XML sitemaps: robots.txt Sitemap lines, else the usual names.
    shortcut: gzipped (.xml.gz) sitemaps are not read; pass a URL list instead when a site only has those."""
    base = f"https://{c['domain']}"
    robots = curl(base + "/robots.txt", 20)[1]
    todo = (re.findall(r"(?im)^\s*sitemap:\s*(\S+)", robots)
            or [base + p for p in ("/sitemap.xml", "/sitemap_index.xml", "/wp-sitemap.xml")])
    seen, pages = set(), []
    while todo and len(pages) < limit:
        sm = todo.pop(0)
        if sm in seen:
            continue
        seen.add(sm)
        status, xml = curl(sm)
        if status != 200:
            continue
        locs = [html.unescape(x) for x in re.findall(r"<loc>\s*(.*?)\s*</loc>", xml, re.S)]
        if "<sitemapindex" in xml:
            todo += locs
        else:
            pages += locs
    return list(dict.fromkeys(pages))[:limit]


def urls_from_file(path):
    """Any cell that is a URL, from a crawl export, a Search Console pages export or a plain list."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        cells = [x.strip() for row in csv.reader(f) for x in row]
    return list(dict.fromkeys(x for x in cells if x.lower().startswith("http")))


def path_of(url):
    return re.sub(r"^https?://[^/]+", "", url or "") or "/"


def presence(c, pages, axis_page, tokens, service_url):
    """-> (status, existing heading, linked) for one axis page and one service."""
    p = pages.get(axis_page)
    if not p:
        return "no page", "", ""
    if p["status"] != 200:
        return f"page not checked ({p['status']})", "", ""
    head = next((t for lv, t in p["headings"] if lv >= 2 and any(k in t for k in tokens)), "")
    linked = "yes" if service_url and path_of(service_url) in p["links"] else "no"
    if head:
        return "H2/H3 section exists", head, linked
    if any(k in p["text"] for k in tokens):
        return "mentioned in text only", "", linked
    return "NOT on page", "", linked
