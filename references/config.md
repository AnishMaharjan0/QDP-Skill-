# config.json fields

| Field | What it holds | Notes |
|---|---|---|
| `client`, `domain` | Brand and bare domain | `domain` marks own results in SERPs and builds page URLs |
| `state`, `state_abbr` | Full name and two-letter code | Stripped from contexts; used for the same-name-town check |
| `pages[]` | Every money page: `name`, `type` (`home` / `service` / `location` / `industry`), `url`, and for home/service `entity_forms` | Exactly one `home`. An empty `url` is filled from the sitemap. A location/industry page's `name` must equal its city/industry `name` |
| `pages[].entity_forms` | Names of the page's entity, **main form first** (e.g. `air conditioning`, `ac`) | Plurals are added automatically. Same thing named differently only: never a sub-type (`tankless water heater` is not a form of `water heater`) |
| `synonyms` | `{"different term": "entity form it means"}` (e.g. `heating and cooling` → `hvac`) | Joins the context but is **never** the major |
| `main_location` | Top-of-hierarchy city: `name`, `forms` | Its keywords go to the service/home pages themselves |
| `locations[]` | Area cities: `name`, `forms`, `distance_mi` | Each becomes a city page group; within `radius_mi` when taken from a geography list |
| `industries[]` | `name`, `forms` (singular, plural, alternate names) | Each becomes an industry page group |
| `ambiguous_towns` | City names that also exist in other states | SERP needs 3+ results naming the client's state |
| `out_of_state_extra` | Extra regex alternatives meaning "elsewhere" (countries, regions) | All other US state names are built in |
| `term_templates` | `{e}` = entity form (`"{e} repair"`, `"emergency {e} repair"`) | Generic service modifiers; trim to control volume calls |
| `term_templates_area` / `term_templates_industry` | Shorter template lists for area cities / industries | Fall back to `term_templates` when absent |
| `phrasings_main` / `_area` / `_industry` | `{s}` term, `{c}` city form, `{i}` industry form, `{city}` main city, `{st}` state abbr | |
| `lemmas` | Irregular word forms → base (`servicing` → `service`, `installer` → `installation`) | Regular plurals (`-s`, `-ies`) are handled |
| `stopwords` | Words ignored in a context (`in`, `near`, `me`, `for`, …) | |
| `exclude_rules` | `[["regex", "reason"], …]` for keywords that are not the business | Filled at the `groups` spot-check; word boundaries (`\\bjobs?\\b`) |
| `min_volume` | Volume floor for a SERP check and a BUILD (default 20) | |
| `chunks` | Parallel volume agents | |
| `qdp_scope` | New pages ruled for: `expansion` (area cities + industries), `all` (main city too) or `none` | Pages that already exist are always audited |
| `inventory_skip_markers` | URL path parts that are never money pages (`/blog/`, `/tag/`, ...) | Used by `site-pages` | |
| `serp_providers` | Order tried per keyword: `serper`, `dataforseo`, `ahrefs` | First that answers wins |
| `directories`, `social_domains`, `forum_domains`, `video_domains` | Bare domain labels (`yelp`, `x`) | Whole-label match, never substring |
| `directory_path_markers`, `spam_hosts`, `serp_ignore_words` | Path markers, free hosts, other-trade words | Other-trade results count as OFF_TOPIC |
| `content_start_marker`, `content_end_marker` | HTML strings around a page's main content | Open one live page and pick markers that exclude nav and footer |
| `output_prefix` | Output file name prefix | |
| `qdp` (optional) | Overrides for rmt-qdp-engine `serp` / `self_coverage` thresholds | Only when the user asks; defaults come from that skill |
