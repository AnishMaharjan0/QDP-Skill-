"""Config + pure logic: keyword generation, axis/page detection, contexts, major/secondary roles,
SERP result classes. No network, no file writes (except load_config reading config.json)."""
import json
import pathlib
import re
import urllib.parse

US_STATES = {
    "alabama": "al", "alaska": "ak", "arizona": "az", "arkansas": "ar", "california": "ca", "colorado": "co",
    "connecticut": "ct", "delaware": "de", "florida": "fl", "georgia": "ga", "hawaii": "hi", "idaho": "id",
    "illinois": "il", "indiana": "in", "iowa": "ia", "kansas": "ks", "kentucky": "ky", "louisiana": "la",
    "maine": "me", "maryland": "md", "massachusetts": "ma", "michigan": "mi", "minnesota": "mn",
    "mississippi": "ms", "missouri": "mo", "montana": "mt", "nebraska": "ne", "nevada": "nv",
    "new hampshire": "nh", "new jersey": "nj", "new mexico": "nm", "new york": "ny", "north carolina": "nc",
    "north dakota": "nd", "ohio": "oh", "oklahoma": "ok", "oregon": "or", "pennsylvania": "pa",
    "rhode island": "ri", "south carolina": "sc", "south dakota": "sd", "tennessee": "tn", "texas": "tx",
    "utah": "ut", "vermont": "vt", "virginia": "va", "washington": "wa", "west virginia": "wv",
    "wisconsin": "wi", "wyoming": "wy", "district of columbia": "dc"}
ZERO_WIDTH = re.compile("[​‌‍﻿]")
ZIP = re.compile(r"\b\d{5}\b")
MASK = "\x00{}\x00"


def clean(s):
    return re.sub(r"\s+", " ", ZERO_WIDTH.sub("", str(s or "")).lower()).strip()


def _wb(form):
    return re.compile(rf"(?<![\w]){re.escape(form)}(?![\w])")


def load_config(work):
    c = json.load(open(pathlib.Path(work) / "config.json", encoding="utf-8"))
    return compile_config(c)


def compile_config(c):
    """Validate the config and precompile the lookups every other function uses."""
    for k in ("pages", "main_location", "state", "state_abbr"):
        if not c.get(k):
            raise ValueError(f"config.json: '{k}' is required")
    c.setdefault("locations", [])
    c.setdefault("industries", [])
    st, sa = c["state"].lower(), c["state_abbr"].lower()
    pages = {p["name"]: p for p in c["pages"]}
    if len(pages) != len(c["pages"]):
        raise ValueError("config.json: page names must be unique")
    homes = [p["name"] for p in c["pages"] if p["type"] == "home"]
    if len(homes) != 1:
        raise ValueError("config.json: exactly one page needs type 'home'")
    c["_pages"], c["_home"] = pages, homes[0]
    # entity forms (eligible for major) and synonyms (secondary only), longest first
    ent = []
    for p in c["pages"]:
        if p["type"] in ("home", "service"):
            forms = [clean(f) for f in p.get("entity_forms", [])]
            if not forms:
                raise ValueError(f"config.json: page '{p['name']}' has no entity_forms")
            plurals = [f + "s" for f in forms if not f.endswith("s") and f + "s" not in forms]
            ent += [(f, p["name"], forms[0], False) for f in forms + plurals]
    ent += [(clean(syn), _page_of_form(ent, clean(canon)), clean(canon), True)
            for syn, canon in c.get("synonyms", {}).items()]
    c["_entity"] = sorted(ent, key=lambda x: -len(x[0]))
    # axis forms: main location, area locations, industries
    ax = [(clean(f), "main", c["main_location"]["name"]) for f in c["main_location"]["forms"]]
    ax += [(clean(f), "area", it["name"]) for it in c["locations"] for f in it["forms"]]
    ax += [(clean(f), "industry", it["name"]) for it in c["industries"] for f in it["forms"]]
    c["_axis"] = sorted(ax, key=lambda x: -len(x[0]))
    c["_axis_items"] = {name: kind for _, kind, name in ax}
    axis_words = " ".join(f for f, _, _ in ax)
    other = [s for s in US_STATES if s != st and s not in axis_words] + c.get("out_of_state_extra", [])
    c["_oos"] = re.compile(r"\b(" + "|".join(map(re.escape, other)) + r")\b")
    c["_state_mark"] = re.compile(rf"\b({re.escape(st)}|{re.escape(sa)})\b")
    c["_state_forms"] = [st, sa]
    c["_exclude"] = [(re.compile(p), why) for p, why in c.get("exclude_rules", [])]
    c["_lemmas"] = {clean(k): clean(v) for k, v in c.get("lemmas", {}).items()}
    c["_stop"] = set(c.get("stopwords", []))
    return c


def _page_of_form(ent, form):
    for f, page, _, _ in ent:
        if f == form:
            return page
    raise ValueError(f"config.json: synonym target '{form}' is not an entity form of any page")


# ------------------------------------------------------------------ keyword generation

def terms(c, axis="main"):
    """Every entity form x term template -> [(term, page)] (deduped, first wins). Area cities and
    industries use `term_templates_area` / `term_templates_industry` when set (shorter lists keep the
    keyword count in proportion), else `term_templates`."""
    out, seen = [], set()
    templates = c.get(f"term_templates_{axis}") or c["term_templates"]
    for p in c["pages"]:
        if p["type"] not in ("home", "service"):
            continue
        for form in p["entity_forms"]:
            for tpl in templates:
                t = clean(tpl.format(e=form))
                if t not in seen:
                    seen.add(t)
                    out.append((t, p["name"]))
    return out


def variants(c):
    """term x axis form x phrasing for the main city, area cities and industries."""
    rows, seen = [], set()
    main = c["main_location"]
    plan = [("main", main["name"], main["forms"], c["phrasings_main"])]
    plan += [("area", it["name"], it["forms"], c["phrasings_area"]) for it in c["locations"]]
    plan += [("industry", it["name"], it["forms"], c["phrasings_industry"]) for it in c["industries"]]
    city = clean(main["forms"][0])
    for kind, item, forms, phrasings in plan:
        for form in forms:
            for term, page in terms(c, kind):
                for vname, tpl in phrasings.items():
                    kw = clean(tpl.format(s=term, c=clean(form), i=clean(form), city=city, st=c["state_abbr"]))
                    if kw not in seen:
                        seen.add(kw)
                        rows.append({"keyword": kw, "term": term, "service_page": page, "axis": kind,
                                     "axis_item": item, "phrasing": vname})
    return rows


# ------------------------------------------------------------------ detection

def mask_entities(c, kw):
    """Replace entity/synonym spans (longest first) with placeholders so a city whose name is also
    a word inside a service term is not found inside that term. -> (masked text, [(form, page, canonical, is_syn)])."""
    found = []
    for e in c["_entity"]:
        rx = _wb(e[0])
        if rx.search(kw):
            kw = rx.sub(MASK.format(len(found)), kw)
            found.append(e)
    return kw, found


def find_page(c, kw):
    """-> (service/home page, matched form, is_synonym, other pages matched)."""
    _, found = mask_entities(c, clean(kw))
    if not found:
        return None, "", False, []
    page, form, syn = found[0][1], found[0][0], found[0][3]
    return page, form, syn, sorted({f[1] for f in found} - {page})


def find_axis(c, kw):
    masked, _ = mask_entities(c, clean(kw))
    for form, kind, item in c["_axis"]:
        if _wb(form).search(masked):
            return kind, item
    return None, None


def map_keyword(c, kw):
    """Discovered keyword -> dict(service_page, axis, axis_item, excluded, note)."""
    kw = clean(kw)
    for pat, why in c["_exclude"]:
        if pat.search(kw):
            return {"service_page": "", "axis": "", "axis_item": "", "excluded": why, "note": ""}
    if c["_oos"].search(kw):
        return {"service_page": "", "axis": "", "axis_item": "", "excluded": "names another state", "note": ""}
    page, _, _, also = find_page(c, kw)
    kind, item = find_axis(c, kw)
    why = "" if page else "no service term"
    why = why or ("" if item else "no location / industry in keyword")
    note = f"also matches: {', '.join(also)}" if also else ""
    return {"service_page": page or "", "axis": kind or "", "axis_item": item or "", "excluded": why, "note": note}


def target_page(c, service_page, axis, axis_item):
    """Which money page a keyword belongs to: main city -> the service/home page itself;
    area city / industry -> that city's or industry's page."""
    return service_page if axis == "main" else axis_item


# ------------------------------------------------------------------ contexts and roles

def lemma(c, w):
    if w in c["_lemmas"]:
        return c["_lemmas"][w]
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def context_key(c, kw):
    """One key per meaning: entity forms -> canonical, synonyms -> canonical, axis forms / state /
    zip / stopwords removed, words lemmatised and sorted. -> (key, used_synonym)."""
    masked, found = mask_entities(c, clean(kw))
    for form, _, _ in c["_axis"]:
        masked = _wb(form).sub(" ", masked)
    for s in c["_state_forms"]:
        masked = _wb(s).sub(" ", masked)
    masked = ZIP.sub(" ", masked)
    words = []
    for w in masked.split():
        m = re.fullmatch("\x00(\\d+)\x00", w)
        if m:
            words += found[int(m.group(1))][2].split()
        elif w not in c["_stop"]:
            words.append(lemma(c, w))
    return " ".join(sorted(words)), any(f[3] for f in found)


PLACE_H1 = "H1 / title + opening section"
PLACE_MAJOR = "Headings / top sections"
PLACE_SECONDARY = "Later sections, schema alternateName, anchors"


def assign_roles(c, rows):
    """rows of ONE page: dicts with keyword, sv, cpc (USD or None). Adds context, role, placement, note.
    Per context the major is the highest-CPC version with SV > 0 that is not a synonym; equal CPC ->
    higher SV. Everything else in the context is secondary. Returns rows ordered majors then secondaries,
    each by CPC then SV."""
    groups = {}
    for r in rows:
        r["context"], r["synonym"] = context_key(c, r["keyword"])
        groups.setdefault(r["context"], []).append(r)
    rank = lambda r: ((r["cpc"] or 0), r["sv"] or 0)
    for ctx, g in groups.items():
        cands = [r for r in g if (r["sv"] or 0) > 0 and not r["synonym"]]
        major = max(cands, key=rank) if cands else None
        for r in g:
            r["role"] = "Major" if r is major else "Secondary"
            r["note"] = r.get("note", "")
            if major is None:
                r["note"] = _join(r["note"], "no major: no non-synonym version has volume")
            elif r is not major:
                r["note"] = _join(r["note"], f"variant of '{major['keyword']}'" + (" (synonym)" if r["synonym"] else ""))
            if (r["cpc"] or 0) == 0 and r is major:
                r["note"] = _join(r["note"], "CPC 0 / unknown: chosen by SV")
    majors = sorted((r for r in rows if r["role"] == "Major"), key=rank, reverse=True)
    secs = sorted((r for r in rows if r["role"] == "Secondary"), key=rank, reverse=True)
    for i, r in enumerate(majors):
        r["placement"] = PLACE_H1 if i == 0 else PLACE_MAJOR
    for r in secs:
        r["placement"] = PLACE_SECONDARY
    return majors + secs


def _join(a, b):
    return f"{a}; {b}" if a else b


# ------------------------------------------------------------------ SERP classification (QDP)

def _slugs(forms):
    out = []
    for f in forms:
        f = clean(f)
        out += [f, f.replace(" ", "-"), f.replace(" ", "")]
    return tuple(dict.fromkeys(out))


def service_tokens(c, page):
    forms = c["_pages"][page]["entity_forms"] + [s for s, t in c.get("synonyms", {}).items()
                                                  if _page_of_form(c["_entity"], clean(t)) == page]
    return _slugs(forms)


def axis_tokens(c, item):
    if item == c["main_location"]["name"]:
        return _slugs(c["main_location"]["forms"])
    for it in c["locations"] + c["industries"]:
        if it["name"] == item:
            return _slugs(it["forms"])
    return _slugs([item])


def has_token(text, toks):
    """Short tokens (<= 3 chars, e.g. abbreviations) must stand alone so they are not found inside a
    longer word; longer tokens may sit inside a domain or slug (springrepairco.com)."""
    return any((re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", text) if len(t) <= 3 else t in text)
               for t in toks)


def host_is(host, names):
    """Whole domain-label match: 'bing' matches bing.com but not somethingbing.com; 'x' not fix.com."""
    return any(re.search(rf"(^|\.){re.escape(n)}\.[a-z.]+$", host) for n in names)


def result_class(c, service_page, axis_item, o):
    """Auto-label one organic result with an rmt-qdp-engine class (Claude reviews via serp_overrides.csv)."""
    link, title = (o.get("link") or "").lower(), clean(o.get("title"))
    text, path = f"{title} {link}", re.sub(r"^https?://[^/]+", "", link)
    host = re.sub(r"^https?://", "", link).split("/")[0]
    has = lambda toks: has_token(text, toks)
    on = lambda names: host_is(host, names)
    if on(c["social_domains"]):
        return "SOCIAL"
    if on(c["forum_domains"]) or "forum" in host or "/forum" in path:
        return "UGC_FORUM"
    if on(c["video_domains"]):
        return "VIDEO"
    if on(c["directories"]) or any(m in path for m in c["directory_path_markers"]):
        return "MARKETPLACE"
    if has(c.get("serp_ignore_words", [])) or any(h in link for h in c["spam_hosts"]):
        return "OFF_TOPIC"
    st, at = service_tokens(c, service_page), axis_tokens(c, axis_item)
    head = service_tokens(c, c["_home"])
    if has(st) and has(at):
        # a generic city/industry page (/<city>/<head-term>/) that only lists the service in its title is a hub
        if service_page != c["_home"] and has_token(path, head) and not has_token(path, st):
            return "PARENT_HUB"
        return "DEDICATED_EXACT"
    siblings = [t for x in c["_axis_items"] if x != axis_item for t in axis_tokens(c, x)]
    if has(st) and has(siblings):
        return "DEDICATED_NARROW"
    if has(st):
        return "HYBRID_SECTION"
    if has(head) and (has(at) or path in ("", "/")):
        return "PARENT_HUB"
    return "OFF_TOPIC"


def norm_url(u):
    """Compare URLs by host + path only: no scheme, www, query, fragment or trailing slash."""
    u = re.sub(r"^https?://(www\.)?", "", (u or "").strip().lower())
    return re.split(r"[?#]", u)[0].rstrip("/")


def classify_url(c, url):
    """One site URL, read from its slug -> kind: 'child' (service + area city / industry), 'hub' (a city /
    industry page: no service, or only the head term), 'service' (a service, no area city / industry),
    'skipped' (blog, tag, feed ... per inventory_skip_markers) or 'other'."""
    path = urllib.parse.unquote(re.sub(r"^https?://[^/]+", "", url or "")).lower()
    out = {"url": url, "kind": "other", "service_page": "", "axis": "", "axis_item": ""}
    if any(m in path for m in c.get("inventory_skip_markers", [])):
        return {**out, "kind": "skipped"}
    text = clean(re.sub(r"[^a-z0-9]+", " ", path))
    page = find_page(c, text)[0] if text else None
    kind, item = find_axis(c, text) if text else (None, None)
    service = page if page and page != c["_home"] else ""
    if item and kind != "main":
        return {**out, "kind": "child" if service else "hub", "service_page": service, "axis": kind, "axis_item": item}
    if service:
        return {**out, "kind": "service", "service_page": service, "axis": "main", "axis_item": c["main_location"]["name"]}
    return out


def qdp_rows(c, service_page, axis_item, organic, overrides=None, parent_urls=(), child_urls=()):
    """Organic top-10 -> rows for rmt-qdp-engine serp_score.score_serp (with own-domain roles).
    parent_urls: the hub(s) above this group's page; child_urls: this group's own page(s), if they exist."""
    st, at = service_tokens(c, service_page), axis_tokens(c, axis_item)
    parents, children = {norm_url(u) for u in parent_urls if u}, {norm_url(u) for u in child_urls if u}
    rows = []
    for i, o in enumerate(organic[:10], 1):
        link = (o.get("link") or "").lower()
        host, dom = norm_url(link).split("/")[0], norm_url(c.get("domain"))
        own = bool(dom) and (host == dom or host.endswith("." + dom))
        text = f"{clean(o.get('title'))} {link}"
        role = ""
        if own:
            u = norm_url(link)
            role = ("CHILD" if u in children else "PARENT" if u in parents
                    else "CHILD" if has_token(text, st) and has_token(text, at) else "PARENT")
        cls = (overrides or {}).get(i) or result_class(c, service_page, axis_item, o)
        rows.append({"position": o.get("pos") or i, "result_class": cls, "url": o.get("link") or "",
                     "is_own_domain": own, "own_role": role})
    return rows


def out_of_state(c, axis_item, organic):
    """SERP is about a same-name town in another state?"""
    texts = [clean(f"{o.get('title') or ''} {o.get('link') or ''}") for o in organic]
    return (sum(bool(c["_oos"].search(t)) for t in texts) >= 5 or
            (axis_item in c.get("ambiguous_towns", []) and sum(bool(c["_state_mark"].search(t)) for t in texts) < 3))
