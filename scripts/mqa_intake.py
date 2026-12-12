"""Draft config.json from a domain-wide analysis workbook (.xlsx) or a structural-alignment / page-map CSV.

Tabs and columns are found by NAME (layouts differ between clients), never by position. The draft is a
starting point: Claude reviews every entity form, synonym, city and industry before any API call.
Raw text input has no reader: Claude fills config.template.json from the text directly.
"""
import csv
import json
import pathlib
import re

import mqa_core as core

TEMPLATE = pathlib.Path(__file__).parent.parent / "config.template.json"
PAGE_TYPES = [("home", "home"), ("service", "service"), ("location", "location"), ("area", "location"),
              ("city", "location"), ("industr", "industry")]
ABBR_TO_STATE = {v: k for k, v in core.US_STATES.items()}


def _cells(row):
    return [core.clean(v) if v is not None else "" for v in row]


def find_header(rows, *names, scan=15):
    """First row (within `scan`) holding every name as a cell substring -> (row index, {name: col})."""
    for i, row in enumerate(rows[:scan]):
        cells = _cells(row)
        cols = {}
        for n in names:
            j = next((j for j, v in enumerate(cells) if n in v), None)
            if j is None:
                break
            cols[n] = j
        else:
            return i, cols
    return None, {}


def column_below(rows, start, col):
    out = []
    for row in rows[start + 1:]:
        v = row[col] if col < len(row) else None
        v = re.sub(r"\s*\[\+\]\s*$", "", str(v).strip()) if v not in (None, "") else ""
        if v and v != "-":
            out.append(v)
    return out


def page_type(raw):
    raw = core.clean(raw)
    return next((t for key, t in PAGE_TYPES if key in raw), None)


def money_pages(rows):
    i, cols = find_header(rows, "page name", "page type")
    if i is None:
        return []
    get = lambda r, name: (str(r[cols[name]]).strip() if name in cols and cols[name] < len(r) and r[cols[name]] else "")
    extra = find_header(rows[i:i + 1], "main keyword")[1], find_header(rows[i:i + 1], "current url")[1]
    cols.update(extra[0])
    cols.update(extra[1])
    out = []
    for r in rows[i + 1:]:
        name, typ = get(r, "page name"), page_type(get(r, "page type"))
        if not name or not typ:
            continue
        url = get(r, "current url").strip()
        out.append({"name": re.sub(r"\s*\[\+\]\s*$", "", name), "type": typ,
                    "main_keyword": "" if get(r, "main keyword") == "-" else core.clean(get(r, "main keyword")),
                    "url": "" if url in ("-", "") else url.split()[0]})
    return out


def structure(rows):
    """Structural Alignments tab or CSV: the first 'services' / 'areas' / 'industr' columns."""
    found = {}
    for key in ("services", "areas we serve", "locations", "industr"):
        i, cols = find_header(rows, key)
        if i is not None:
            found[key] = column_below(rows, i, cols[key])
    return found


def geography(rows):
    i, cols = find_header(rows, "top of hierarchy")
    if i is None:
        return None, []
    top = next((r[cols["top of hierarchy"]] for r in rows[i + 1:] if r[cols["top of hierarchy"]]), None)
    _, sc = find_header(rows, "surrounding")
    out = []
    if sc:
        j = sc["surrounding"]
        for r in rows[i + 1:]:
            if j < len(r) and r[j]:
                miles = re.search(r"([\d.]+)\s*mi", str(r[j + 1] if j + 1 < len(r) else ""))
                out.append((str(r[j]).strip(), float(miles.group(1)) if miles else None))
    return top, out


def overview(rows):
    i, cols = find_header(rows, "domain url")
    if i is None or i + 1 >= len(rows):
        return {}
    row = rows[i + 1]
    get = lambda n: str(row[cols[n]]).strip() if n in cols and cols[n] < len(row) and row[cols[n]] else ""
    cols.update(find_header(rows[i:i + 1], "location served")[1])
    return {"domain": re.sub(r"^https?://(www\.)?|/.*$", "", get("domain url")),
            "location_served": get("location served")}


def split_place(s):
    """'City, TX' / 'City, Texas' -> ('City', 'texas')."""
    name, _, st = (s or "").partition(",")
    st = core.clean(st)
    return name.strip(), ABBR_TO_STATE.get(st, st)


def entity_guess(page, main_city_forms, state_forms):
    """Entity form from the page's main keyword (city/state/modifier words removed), else its name."""
    src = page.get("main_keyword") or page["name"]
    words = [w for w in core.clean(src).split() if w not in set(main_city_forms) | set(state_forms) | {"in"}]
    while words and words[-1] in {"repair", "repairs", "replacement", "installation", "service", "services",
                                  "company", "contractor", "maintenance"}:
        words.pop()
    return " ".join(words) or core.clean(page["name"])


def read_rows(path):
    path = pathlib.Path(path)
    if path.suffix.lower() == ".csv":
        with open(path, encoding="utf-8-sig") as f:
            return {path.stem: list(csv.reader(f))}
    if path.suffix.lower() in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        return {ws.title: [list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}
    raise SystemExit(f"{path.name}: intake reads .xlsx or .csv. For raw text, fill config.template.json directly.")


def draft(path, radius_mi=None):
    tabs = read_rows(path)
    pick = lambda *keys: next((rows for name, rows in tabs.items() if any(k in name.lower() for k in keys)), [])
    pages = money_pages(pick("money page", "page map", "keyword research"))
    if not pages:  # a CSV of the page map, or a workbook without a money-page tab
        for rows in tabs.values():
            pages = pages or money_pages(rows)
    struct = {}
    for rows in ([pick("structural")] if pick("structural") else tabs.values()):
        struct = struct or structure(rows)
    top, nearby = geography(pick("geographical"))
    ov = overview(pick("business overview"))
    with open(TEMPLATE, encoding="utf-8") as f:
        c = json.load(f)
    radius = radius_mi or c["radius_mi"]
    main_name, state = split_place(top or ov.get("location_served", ""))
    state = state or next((split_place(n)[1] for n, _ in nearby if split_place(n)[1]), "")
    review = [] if main_name and state else ["no main city / state found (no geography or overview tab): set "
                                              "main_location, state and state_abbr, and remove the main city from locations"]
    if not pages:  # fall back to the navigation columns
        pages = ([{"name": s, "type": "service", "main_keyword": "", "url": ""} for s in struct.get("services", [])] +
                 [{"name": s, "type": "location", "main_keyword": "", "url": ""}
                  for s in struct.get("areas we serve", struct.get("locations", []))] +
                 [{"name": s, "type": "industry", "main_keyword": "", "url": ""} for s in struct.get("industr", [])])
        review.append("pages came from navigation columns (no money-page tab): check every page and its type")
    if not any(p["type"] == "home" for p in pages):
        pages.insert(0, {"name": "Homepage", "type": "home", "main_keyword": "", "url": "/"})
        review.append("Homepage added: set its entity_forms to the business's head trade term")
    city_forms = [core.clean(main_name)]
    state_forms = [state, core.US_STATES.get(state, "")]
    out_pages = []
    for p in pages:
        q = {"name": p["name"], "type": p["type"], "url": p["url"]}
        if p["type"] in ("home", "service"):  # an added Homepage stays empty so the build fails until it is set
            q["entity_forms"] = [entity_guess(p, city_forms, state_forms)] if p["main_keyword"] or p["type"] == "service" else []
        if p.get("main_keyword"):
            q["_main_keyword"] = p["main_keyword"]
        out_pages.append(q)
    loc_pages = [p["name"] for p in pages if p["type"] == "location" and core.clean(p["name"]) != city_forms[0]]
    near = {split_place(n)[0]: d for n, d in nearby}
    names = loc_pages + [n for n, d in near.items() if n not in loc_pages and d is not None and d <= radius]
    c.update({
        "client": "", "domain": ov.get("domain", ""), "state": state.title(), "state_abbr": core.US_STATES.get(state, ""),
        "pages": out_pages, "synonyms": {},
        "main_location": {"name": main_name, "forms": city_forms},
        "locations": [{"name": n, "forms": [core.clean(n)], "distance_mi": near.get(n)} for n in names],
        "industries": [{"name": p["name"], "forms": [core.clean(p["name"])]} for p in pages if p["type"] == "industry"],
        "radius_mi": radius,
        "_intake": {"source": pathlib.Path(path).name, "review": review + [
            "entity_forms are guesses from each page's main keyword: add abbreviations and plural/alternate forms",
            "add synonyms (different term, same meaning) for the head term and services",
            "add industry forms (singular, plural, alternate names) and ambiguous_towns",
            f"locations = location pages + geography-tab cities within {radius} mi: trim or extend"]},
    })
    return c
