# Methodology

## Inputs → one config
Three inputs, one pipeline. `mqa.py intake` reads a domain-wide workbook or a CSV by tab/column NAME:
Money Pages / Page Map (Page Name, Page Type, Main Keyword, Current URLs), Structural Alignments
("Our Services", "Areas We Serve", "Industries" columns, used when there is no money-page tab),
Geographical Proximity (Top of Hierarchy + Surrounding Cities with miles) and Business Overview
(Domain URL, Location Served). Raw text is read by Claude into the same config. Entity forms are
guessed from each page's main keyword and always reviewed.

## Existing pages
The input rarely says which pages exist. `site-pages` reads the XML sitemap (or a URL list) and reads
each slug with the same detection as keywords: entity form + area city / industry → service + place
page; place only, or the head term + place → city / industry page; entity only (or + the main city)
→ service page; `inventory_skip_markers` → skipped; nothing → other (listed for review). Config URLs
win; empty ones are filled, the shortest URL first.

## Keyword universe
1. **Generated**: entity form × term template × axis form × phrasing, for the main city, every area
   city and every industry. Each keyword carries its service page and axis item.
2. **Discovered**: Ahrefs Matching Terms per axis seed filtered to entity terms. Mapped by the longest
   entity form in the keyword (a city word inside an entity is masked first), the axis by the longest
   city/industry form. Excluded with a reason: `exclude_rules`, another state named, no service term,
   no city/industry. Ambiguous page matches are noted. Nothing is deleted.
3. **Money page**: main-city keywords belong to the service/home page itself; area-city and industry
   keywords belong to that city's or industry's page.

## Context and roles (per money page)
Context key: entity forms → the page's main form; synonyms → their entity form (flagged); city,
industry, state, zip and stopwords removed; words lemmatised (`-s`, `-ies`, `lemmas`) and sorted.
Major = highest CPC among versions with SV > 0 that are not synonyms; equal CPC → higher SV. All
other versions are secondary. A context with no eligible version has no major. Majors are ordered by
CPC then SV; the first is the H1/title keyword. CPC 0 / null is treated as 0 and the row says
"chosen by SV".

## Page audit (groups whose page exists)
The group's page is the service page (main city) or the service + place page. Every phrasing with SV >=
`min_volume` gets a SERP (located as below). Own results: the group's page → CHILD, the page above it
(city / industry page and service page; the homepage for a service page) → PARENT, matched by host + path.
Verdict, in order: no phrasing reaches the floor → NO MEASURED DEMAND; every SERP another state → CHECK;
any `CONFIRMED_CHILD` → KEEP; any `FAILED_CHILD` → MERGE (rmt-qdp-engine's MERGE_TO_CANONICAL); all
NOT_PROVIDED → UNVERIFIED; best S3 STRONG without SECTION_OR_COMPONENT → KEEP AND FIX; S3 PARTIAL → REVIEW;
else MERGE. S1/S2 (entity and task separation) and the substance gate are not scored here: REVIEW rows
go to rmt-qdp-engine when the page is worth the full cascade. MERGE always defers to Search Console clicks.

## Page decisions (new pages: area city or industry × service page)
- Every in-scope keyword with SV >= `min_volume` (head term excluded) gets a top-10 from the first
  provider that answers: Serper or DataForSEO located at the city (industries use the main city),
  Ahrefs US-level. Stamped with provider, location and date.
- Each organic result gets a QDP class (auto, reviewed by Claude through `serp_overrides.csv`):
  social / forum / video / directory → non-contestable; other trade or free-host spam → OFF_TOPIC;
  service + this city/industry → DEDICATED_EXACT (a generic `/<city>/<head-term>/` page → PARENT_HUB);
  service + a sibling → DEDICATED_NARROW; service only → HYBRID_SECTION; head term + city or a
  homepage → PARENT_HUB.
- Own-domain results get `own_role`: the city/industry page or the service page → PARENT; another own
  page naming service + axis → CHILD.
- `rmt-qdp-engine` `score_serp` computes top-3 dedicated, D, PWD, verdict, S3 and the self-coverage
  override with that skill's own thresholds.
- Out of state (area cities only): >= 5 results name another state, or the town is ambiguous and
  fewer than 3 results name the client's state.

Group verdict, in order: head term → on the city/industry page; every SERP out of state → NO PAGE;
any CONFIRMED_CHILD → EXISTS; best in-state S3 STRONG without SECTION_OR_COMPONENT / FAILED_CHILD →
BUILD; all in-state NOT_PROVIDED → UNVERIFIED; top keyword >= `min_volume` → section; else mention.
Best keyword = in-state, sorted by (STRONG, top-3 dedicated, PWD, volume). The live city/industry
page is read between the content markers for an H2/H3 on the service and a link to the service page;
"What to do" combines both.

## Known limits (state them in the delivery)
- Result classes are auto-labelled; Claude reviews BUILD and borderline groups, not every SERP.
- One SERP snapshot per keyword from one location.
- Ahrefs volume and CPC are US-wide; same-name towns elsewhere inflate volume (the SERP state check
  catches the page decision, not the volume).
- Discovery seeds cap at 500 rows.
