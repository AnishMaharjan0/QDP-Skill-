---
name: qdp-analyzer
description: >-
  Money-page keyword research for local service businesses. Input is a domain-wide analysis
  workbook, a structural-alignment or page-map CSV, or raw text naming the industry, services,
  locations and industries served. It builds every phrasing of service + city and service +
  industry, adds Ahrefs discovery, pulls volume and CPC, and groups the versions of each search
  into one context. Per context the highest-CPC version with volume is the major term (headings,
  top sections, H1); every other version, synonyms included, is secondary. Finds which pages
  already exist from the sitemap, audits each with the rmt-qdp-engine SERP arbiter (keep / fix /
  merge) and rules new city and industry pages BUILD / section / mention. Also assigns roles on
  a hand-built Money Pages / Keywords / SV / CPC sheet. Use for "money page keyword research",
  "which city or industry pages to build", "audit my existing pages", "local pages
  finalization", or /qdp-analyzer. Output: keyword CSV in the strategist layout + XLSX.
---

# Money Page QDP Analyzer

Replaces `rmt-service-location-research` (never installed). Scripts hold method only; every client
value lives in `<work>/config.json` (lessons 2026-10-07, 2026-10-13).

## The keyword rule (confirmed by the strategist; do not loosen it)

1. **Context** = one meaning. Versions that differ only by location form (city, `pa` / `pennsylvania`,
   zip, "in"), word order, plural/singular, abbreviation/full form (`ac` = `air conditioning`) or a
   configured **synonym** (`heating and cooling` = `hvac`) are one context.
2. **Major (green)** = one per context: the highest-**CPC** version with **SV > 0** that uses the page's
   own entity term. Equal CPC goes to the higher SV. Lower CPC is always secondary. A synonym is never the
   major, even with more volume. Majors sort by CPC; the page's first major is the **H1 / title** keyword;
   majors go in headings and top/starting sections.
3. **Secondary (white)** = every other version in the context, including synonyms and 0-SV versions:
   later and in-between sections, schema `alternateName`, anchors, minor mentions.
4. CPC first because money follows CPC; SV is the tie-break. **CPC 0 means no ad data**, not no value:
   such a context still gets a major (chosen by SV) and the row says so.
5. **Industry works exactly like location** (service + industry instead of service + city).

## Which pages exist (the input does not have to say)

`mqa.py site-pages <work>` reads the site's XML sitemap (robots.txt `Sitemap:` lines, else the usual
names) and sorts every URL by its slug: **service + city / industry page**, **city / industry page**,
**service page**, skipped (blog, tag ... `inventory_skip_markers`) or other. URLs the config left empty
are filled from it. `build` runs it when `site_pages.csv` is missing. No sitemap, or a gzipped one:
pass a URL list (crawl export, Search Console pages export) as a second argument. Read the REVIEW list
of unmatched URLs: it is how a service or place missing from the input shows up.

## Page audit (every page that exists)

Each existing service page (main city) and service + city / industry page is scored on its own
keywords' live SERPs (phrasings with >= 20 searches), the way rmt-qdp-engine's retro-audit does it.
Its own URL is the child and the page above it the parent (city / industry page, else the service
page; the homepage for a service page):

| Verdict | When |
|---|---|
| KEEP | Own page holds its slot (`CONFIRMED_CHILD`). Never merged on demand grounds. |
| KEEP AND FIX | SERP wants a dedicated page (S3 STRONG) and ours is not in the top 10 |
| MERGE INTO PARENT | Own parent outranks it (`FAILED_CHILD`), the top 3 are hub pages, or the parent already holds the slot |
| REVIEW | Split SERP (S3 PARTIAL): keep only with evidence the parent cannot hold |
| NO MEASURED DEMAND | No phrasing reaches the volume floor |

MERGE is a SERP ruling only: the action says to check Search Console clicks before any 301. Two URLs
for one service + place are flagged (keep the strongest, 301 the rest). Every audited page costs SERP
credits for its keywords, main-city service pages included.

## New page decision (pages that do not exist: area cities and industries)

A new service + city / service + industry page is **BUILD** only when a phrasing has **>= 20** searches
AND its live SERP is **S3 = STRONG** by `rmt-qdp-engine/scripts/serp_score.py` (2-3 of the top-3
contestable slots are dedicated pages; density only qualifies) and no self-coverage override fires.
Otherwise: EXISTS (own page already wins), UNVERIFIED (too few contestable slots), section or mention
on the city/industry page, or NO PAGE when the SERP is a same-name town in another state. The head
term (`<head term> <city>`) belongs on the city/industry page itself. `qdp_scope: all` also rules main-city
services that have no page yet.

This skill **imports** rmt-qdp-engine's `serp_score.py`, `serp_fetch.py` provider clients and its
`config.template.json` thresholds at run time. Never copy them.

## Run route

`S=~/.claude/skills/qdp-analyzer/scripts`; `<work>` = a folder in the client project.

0. **Test:** `python3 $S/mqa.py test` (also proves rmt-qdp-engine imports).
1. **Intake.**
   - Workbook or CSV: `python3 $S/mqa.py intake <file> <work>` drafts `config.json` from the
     Money Pages / Page Map, Structural Alignments, Geographical Proximity and Business Overview tabs,
     found by name. It prints REVIEW lines: do every one.
   - Raw text: copy `config.template.json` to `<work>/config.json` and fill it from the text.
   - Either way, check against the live site and fill: every page's `entity_forms` (main form first,
     then abbreviations / alternate names), `synonyms`, industry forms (singular, plural, alternate
     names), `ambiguous_towns`, URLs. No city list and no geography tab: take the top city and the
     towns within `radius_mi` (default 25), sorted by distance. Field reference: `references/config.md`.
2. **Existing pages:** `python3 $S/mqa.py site-pages <work> [urls.csv]` (free). Do every REVIEW line:
   a service or city the site has and the input missed goes into config; then re-run it.
3. **Keywords:** `python3 $S/mqa.py variants <work>`. It prints the keyword count and Ahrefs calls.
   Trim `term_templates` / `phrasings_*` / cities if the count is out of proportion, then **state the
   expected Ahrefs cost** (about 12 units per returned row; rows return only for keywords with volume
   or CPC) before pulling.
4. **Volume + CPC:** one subagent per chunk, in parallel (`references/agent-prompts.md`). Then
   `python3 $S/mqa.py verify <work>`; re-run failed chunks.
5. **Discovery:** one subagent using `discovery_plan.json` (`references/agent-prompts.md`). Check units
   first (`subscription-info-limits-and-usage`).
6. **Mapping spot-check (free):** `python3 $S/mqa.py groups <work>`. Add `exclude_rules` for anything
   that is not the client's business (other trades, jobs, brands, supply stores); fix entity forms when
   a discovered keyword lands on the wrong page. Repeat until clean.
7. **SERPs + build:** `SERPER_API_KEY=<key> python3 $S/mqa.py build <work>` (or DataForSEO / Ahrefs keys,
   env or `~/.claude/.env`). No keys: `mqa.py serp-todo`, the MCP subagent prompt, `mqa.py merge-serp`,
   then `build`. Caches make re-runs free.
8. **Review (Claude's judgment; do not skip).**
   - Page decisions: for every BUILD and every close call, read the top-3 results in
     `serp_cache.json` against their auto class; write corrections to `serp_overrides.csv`
     (`keyword,position,result_class`) and re-run `build`. Read every NO PAGE (another state) row.
   - Page audit: read every MERGE and REVIEW row's SERP the same way. Before recommending a 301, pull the
     page's Search Console clicks (rmt-seo-gsc-diagnosis); a page with real clicks is fixed, not merged.
   - Keyword roles: read each page's majors. A wrong context almost always means a missing synonym,
     entity form or lemma in config, not a code change.
9. **Ask the user** only when the data raises it: services in demand the client does not offer,
   cities or industries to drop, synonyms you are unsure about.
10. **Deliver** `<prefix>-keywords.csv` (the strategist sheet layout: page name on its first row, majors
   then secondaries, blank row between pages) and `<prefix>.xlsx` (Money Page Keywords with majors in
   green, Page Decisions with audited pages first, All Keywords Checked, Method). Summarise: majors per
   page, audit verdicts, BUILD pages, overrides, exclusions, units and credits spent, limits.

**Existing hand-built sheet only** (Money Pages / Keywords / SV / CPC columns):
`python3 $S/mqa.py roles <sheet.csv> <work>` with a config holding the pages' entity forms, synonyms and
the city. It flags input problems it fixes (e.g. SV and CPC swapped) and strips hidden characters.

## Pitfalls that cost real time

- **One phrasing is not research**; a 0 is not "no value". Check every phrasing and keep every keyword.
- **Ahrefs CPC is in cents.** The volume CSV column is `cpc_cents`; the build divides by 100.
- **Entity forms decide contexts.** Listing a sub-type (`tankless water heater`) as a form of its parent
  (`water heater`) merges two contexts. Forms are the same thing named differently, never sub-types.
- **A city named like a service word** (`Spring`, `garage door spring`): entity spans are masked before
  the city is looked for. Keep it that way if you touch `mqa_core.mask_entities`.
- **Substring matching is a bug**: domains match whole labels (`bing` vs `plumbing.com`), and tokens of
  3 characters or fewer (`ac`) match whole words only (`hvac` is not `ac`).
- **Parallel agents + shared temp files = corrupted data.** Private temp dir per agent; always `verify`.
- **Live page check reads only the content block** (`content_start_marker` / `content_end_marker`);
  menus and footers list every service. curl, not urllib (IncompleteRead on large pages).
- **Existing pages are read from slugs.** A page whose URL names neither its service nor its place is
  "other" until config gains the missing form; an audit can only see what the sitemap lists.
- **API keys**: env for one command or `~/.claude/.env`, never a file in the work folder.

See `references/methodology.md` for the logic in detail.
