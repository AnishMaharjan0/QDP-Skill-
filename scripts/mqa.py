"""CLI for qdp-analyzer. <work> = a folder in the client project holding config.json.

  python3 mqa.py intake   <file.xlsx|file.csv> <work>  -> <work>/config.json draft (never overwrites; writes config.draft.json then)
  python3 mqa.py variants <work>   -> variants.json + variants_chunk{1..N}.json + discovery_plan.json, with counts
  python3 mqa.py verify   <work>   -> every ahrefs_vol_chunk{i}.csv holds only its own chunk's keywords, no duplicates
  python3 mqa.py site-pages <work> [urls.csv] -> site_pages.csv: which pages already exist (sitemap, or a crawl /
                                   Search Console URL list). `build` runs it from the sitemap when the file is missing
  python3 mqa.py groups   <work>   -> spot-check discovery mapping and exclusions (no API calls)
  python3 mqa.py serp-todo <work>  -> serp_todo.json: keywords that still need a SERP (MCP route)
  python3 mqa.py merge-serp <work> -> merge serp_mcp_*.json into serp_cache.json
  python3 mqa.py build    <work>   -> SERPs (cached) + live pages + <prefix>-keywords.csv + <prefix>.xlsx
  python3 mqa.py roles    <sheet.csv> <work> -> major/secondary roles for a hand-built Money Pages/Keywords/SV/CPC sheet
  python3 mqa.py test              -> offline unit tests
"""
import csv
import glob
import json
import pathlib
import subprocess
import sys
from collections import Counter

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # works under `python3 -I` too
import mqa_core as core  # noqa: E402


def cmd_intake(src, work):
    import mqa_intake
    work.mkdir(parents=True, exist_ok=True)
    c = mqa_intake.draft(src)
    out = work / ("config.draft.json" if (work / "config.json").exists() else "config.json")
    json.dump(c, open(out, "w", encoding="utf-8"), indent=2)
    kinds = Counter(p["type"] for p in c["pages"])
    print(f"{out.name}: {dict(kinds)} pages, main city {c['main_location']['name']!r}, state {c['state']!r}, "
          f"{len(c['locations'])} area cities, {len(c['industries'])} industries")
    for line in c["_intake"]["review"]:
        print("  REVIEW:", line)


def cmd_variants(work):
    c = core.load_config(work)
    rows = core.variants(c)
    json.dump(rows, open(work / "variants.json", "w", encoding="utf-8"))
    for f in work.glob("variants_chunk*.json"):
        f.unlink()
    n, kws = c["chunks"], [r["keyword"] for r in rows]
    size = -(-len(kws) // n)
    for i in range(n):
        json.dump(kws[i * size:(i + 1) * size], open(work / f"variants_chunk{i + 1}.json", "w", encoding="utf-8"))
    seeds = list(dict.fromkeys(f for f, _, _ in sorted(c["_axis"], key=lambda x: x[1] != "main")))
    terms = list(dict.fromkeys(f for f, _, _, _ in c["_entity"]))
    json.dump({"seeds": seeds, "terms": terms}, open(work / "discovery_plan.json", "w", encoding="utf-8"), indent=1)
    by = Counter(r["axis"] for r in rows)
    print(f"{len(core.terms(c))} terms -> {len(rows):,} keywords {dict(by)} in {n} chunks of <= {size}; "
          f"{-(-len(rows) // 500)} Ahrefs calls of 500. Discovery: {len(seeds)} seeds x {len(terms)} terms "
          f"(discovery_plan.json).")


def cmd_verify(work):
    ok = True
    for f in sorted(work.glob("variants_chunk*.json")):
        i = f.stem.removeprefix("variants_chunk")
        out = work / f"ahrefs_vol_chunk{i}.csv"
        if not out.exists():
            print(f"chunk {i}: MISSING {out.name}")
            ok = False
            continue
        inp = set(json.load(open(f, encoding="utf-8")))
        rows = list(csv.DictReader(open(out, encoding="utf-8")))
        missing_cols = {"keyword", "volume", "cpc_cents"} - set(rows[0] if rows else {"keyword", "volume", "cpc_cents"})
        foreign = [r["keyword"] for r in rows if core.clean(r["keyword"]) not in inp]
        dups = len(rows) - len({r["keyword"] for r in rows})
        ok &= not foreign and not dups and not missing_cols
        print(f"chunk {i}: {len(rows)} rows, foreign {len(foreign)} {foreign[:3]}, dups {dups}"
              + (f", MISSING COLUMNS {sorted(missing_cols)}" if missing_cols else ""))
    print("VERIFY", "OK" if ok else "FAILED - re-run the bad chunks with a private temp dir")
    return ok


def cmd_groups(work, n=12):
    import mqa_build
    c = core.load_config(work)
    rows = [r for r in mqa_build.load_rows(c, work) if r["source"] != "generated"]
    print("excluded:", Counter(r["excluded"] for r in rows if r["excluded"]).most_common())
    kept = [r for r in rows if not r["excluded"]]
    for page, cnt in Counter(r["page"] for r in kept).most_common():
        top = sorted((r for r in kept if r["page"] == page), key=lambda r: -r["sv"])[:n]
        print(f"== {page} ({cnt}): " + " | ".join(f"{r['keyword']}({r['sv']})" for r in top))
    print("ambiguous page matches:", [(r["keyword"], r["note"]) for r in kept if r["note"]][:30])
    print("no service term (top 30 by SV):",
          [r["keyword"] for r in sorted(rows, key=lambda r: -r["sv"]) if r["excluded"] == "no service term"][:30])


def cmd_serp_todo(work):
    import mqa_build
    import mqa_fetch
    c = core.load_config(work)
    need = mqa_build.serp_need(c, mqa_build.load_rows(c, work))
    p = work / "serp_cache.json"
    cache = json.load(open(p, encoding="utf-8")) if p.exists() else {}
    todo = sorted([k, loc] for k, loc in need.items() if not mqa_fetch.results_ok(cache.get(k)))
    json.dump(todo, open(work / "serp_todo.json", "w", encoding="utf-8"), indent=0)
    print(f"serp_todo.json: {len(todo)} [keyword, location] pairs need a SERP ({len(need) - len(todo)} cached)")


def cmd_merge_serp(work):
    import mqa_fetch
    p = work / "serp_cache.json"
    cache = json.load(open(p, encoding="utf-8")) if p.exists() else {}
    added = 0
    for f in glob.glob(str(work / "serp_mcp_*.json")):
        for k, v in json.load(open(f, encoding="utf-8")).items():
            if not mqa_fetch.results_ok(cache.get(k)):
                cache[core.clean(k)] = v
                added += 1
    json.dump(cache, open(p, "w", encoding="utf-8"), indent=1)
    print(f"merged {added} SERPs into serp_cache.json ({len(cache)} total)")


def main(argv):
    cmd, *rest = argv or ["help"]
    if cmd == "test":
        sys.exit(subprocess.call([sys.executable, "-m", "unittest", "discover", "-s", str(HERE.parent / "tests")]))
    if cmd == "intake" and len(rest) == 2:
        return cmd_intake(pathlib.Path(rest[0]), pathlib.Path(rest[1]).resolve())
    if cmd == "site-pages" and rest:
        import mqa_build
        work = pathlib.Path(rest[0]).resolve()
        return mqa_build.make_inventory(core.load_config(work), work, rest[1] if len(rest) > 1 else None)
    if cmd == "roles" and len(rest) == 2:
        import mqa_build
        return mqa_build.roles_only(pathlib.Path(rest[0]), pathlib.Path(rest[1]).resolve())
    simple = {"variants": cmd_variants, "groups": cmd_groups, "serp-todo": cmd_serp_todo, "merge-serp": cmd_merge_serp}
    if rest and cmd in simple:
        return simple[cmd](pathlib.Path(rest[0]).resolve())
    if rest and cmd == "verify":
        sys.exit(0 if cmd_verify(pathlib.Path(rest[0]).resolve()) else 1)
    if rest and cmd == "build":
        import mqa_build
        return mqa_build.build(pathlib.Path(rest[0]).resolve())
    print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
