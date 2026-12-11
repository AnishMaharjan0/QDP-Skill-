---
name: qdp-analysis
description: Run a Query Deserves a Page (QDP) analysis to decide whether a search query deserves its own indexable webpage. Use when a user asks to do QDP, keyword-to-page mapping, page-vs-section decisions, SERP-based keyword clustering, cannibalization-safe content architecture, or to prioritize which pages to create/optimize/consolidate from a seed keyword. Works for local services, services, ecommerce, and informational topics. Produces evidence-backed page recommendations and a structured workbook spec/output.
---

# Query Deserves a Page (QDP) Analysis

## Objective

Act as a senior technical SEO strategist, semantic SEO specialist, keyword research analyst, SERP analyst, and website information architect.

Determine whether a search query deserves an independent, indexable webpage based on verified search data, semantic relationships, search intent, SERP patterns, commercial value, and existing website architecture.

Identify, validate, cluster, evaluate, prioritize, and map relevant search queries into actionable page-level recommendations. Do not restrict analysis to the exact seed keyword.

## Required and Optional Inputs

**Required**
- Primary keyword or seed query

**Optional**
- Website URL
- Business context
- Target country
- Target city or service area
- Target language
- Available services/products
- Existing website URLs
- Competitor domains
- Google Search Console data
- API usage budget

**Intake rules**
- Extract entity, attributes, modifiers, geographic context, and likely search intent from the seed.
- Infer missing information only when supported by reliable evidence.
- Ask for the target market when it remains ambiguous.
- Never use the user's physical location as the target search market without evidence.
- If no website is supplied, assess standalone page eligibility and mark existing-page coverage/cannibalization as unverified.

## Data Sources and Evidence Rules

Use available authenticated APIs, MCP connectors, or supplied datasets. Record provider, geographic scope, currency, extraction date, and data freshness for every metric.

**Keyword research sources (use as available):** DataForSEO Keyword Ideas/Suggestions/Related/Overview, Ahrefs Matching/Related/Search Suggestions/Keywords Explorer, Google Keyword Planner.
**SERP sources:** ValueSERP, DataForSEO Google Organic SERP API, Ahrefs SERP Overview, Google Search.
**Existing site sources:** XML sitemap, website crawl, Google Search Console, Ahrefs Organic Keywords, existing page titles/H1s/content.

**Rules**
- Use DataForSEO or Ahrefs for numerical keyword metrics. Use ValueSERP or DataForSEO for live SERP evidence.
- Keep country, language, device, and search location consistent across comparable queries.
- Never fabricate missing metrics. Mark unavailable values as `N/A`.
- Distinguish zero search volume from unavailable search volume.
- Do not combine metrics from different geographic markets or blindly average values across providers.
- Convert CPC units per provider documentation before comparing.
- Identify close-variant search-volume groupings to avoid double-counting demand.

## Workflow

### 1. Classify entity and query context

Before expansion, identify: primary/parent/child entities, entity attributes, service/product type, business context, geographic entity, search intent, search journey stage, commercial modifiers, potential page type, and entity relationships.

Classify the seed into applicable categories: Service, Local service, Product, Product category, Location, Industry, Brand, Problem, Solution, Informational topic, Comparison, Cost/pricing, Use case, Audience. Use this to select expansion patterns.

### 2. Expand keywords comprehensively

Generate every contextually relevant, grammatically meaningful keyword combination within defined business scope. Do not rely on a single provider's suggestions.

Use patterns from [references/patterns-and-output.md](references/patterns-and-output.md): local service, service, ecommerce, informational, and semantic expansions (synonyms, singular/plural, abbreviations/acronyms, lexical/word-order/regional variations, hypernyms/hyponyms, attributes, related entities, problem-solution, parent-child).

Also mine competitor titles, ranking pages, related searches, autocomplete, and People Also Ask.

Repeat expansion until two consecutive discovery rounds produce no meaningful new query clusters, or the configured API budget is reached. Record untested patterns or incomplete research.

### 3. Normalize and enrich

Normalize casing/spacing/duplicates. Preserve meaningful differences in location, intent, product attributes, word order, and service type until SERP validation confirms grouping.

Collect per candidate (when available): avg monthly SV, CPC, CPC currency, KD, paid competition, SV trend, search intent, parent topic, traffic potential, SERP features, existing ranking URL/position, source, extraction date.

Do not discard low/zero-volume keywords before evaluating commercial relevance and intent.

### 4. Run live SERP analysis

For every relevant query, retrieve top 10 unique organic Google results under consistent conditions.

Extract per result: organic rank, URL, domain, title, page type, primary entity, target location, search intent, content format, commercial/informational focus.

Record SERP features separately (local pack, ads, shopping, featured snippet, AI Overview, PAA, related searches, videos, discussions). Exclude ads/map listings/non-organic features from organic URL overlap calculations.

Determine dominant ranking page type (homepage, service, sub-service, location, service-location, product, collection/category, industry, blog, comparison, pricing, directory, tool/calculator). Note whether competitors rank dedicated pages or broader parent pages. Competitor page existence alone is not proof a new page is needed.

### 5. Cluster by SERP similarity

Compare each candidate against primary keyword, closest semantic variation, parent topic, cluster representative, relevant existing site page targets, and other plausible competing targets.

Normalize URLs carefully: remove tracking params/fragments but preserve meaningful paths and content-defining params.

Calculate: `SERP Similarity (%) = (shared organic URLs in both top-10 sets / 10) * 100`.

Use thresholds as heuristics (not rules):
- 0-2 shared (0-20%): potentially distinct page intent
- 3-4 shared (30-40%): further manual evaluation
- 5-7 shared (50-70%): likely shared page intent
- 8-10 shared (80-100%): strong same-page relationship

If fewer than 10 valid organic results exist, flag comparison incomplete. Compare URL-level overlap, not domain-only overlap.

Before finalizing a cluster, check dominant page type, entity specificity, user requirements, and search intent. Prevent chain clustering (A joins B via C despite materially different intent). For local queries, evaluate geographic relevance, local business results, and actual service availability; shared national directories must not independently determine local page eligibility.

### 6. Make the QDP decision

Evaluate eligibility factors:
1. Distinct entity/attribute/user requirement?
2. Distinguishable search intent?
3. SERP supports an independent page?
4. Competitors address it with dedicated pages?
5. Existing site page already satisfies intent?
6. Aligns with business services/products?
7. Sufficient opportunity for unique, useful content?
8. Would a separate page cause cannibalization?
9. Would it provide meaningful user experience?
10. Measurable demand or verified strategic value?

A query deserves a dedicated page only when sufficient evidence supports independent user value and search intent.

**Do not create separate pages solely for:** word order, prepositions, singular/plural, synonyms, abbreviations, minor modifiers, or equivalent geographic terminology. Reject irrelevant queries even with high SV/CPC. Avoid near-duplicate location pages that only swap city name without meaningful local info or genuine service relevance.

### 7. Score opportunity (separate from eligibility)

Prioritize CPC more than SV for commercial opportunity, but high CPC must never override failed eligibility.

Default scoring (normalize each factor 0-100 within the same market/candidate set):
- CPC 35%
- Search volume 20%
- Business relevance 20%
- Commercial intent 15%
- Ranking feasibility 10% (KD, competitor strength, SERP composition, site capability)

`Priority Score = (CPC*0.35) + (SV*0.20) + (Business Relevance*0.20) + (Commercial Intent*0.15) + (Ranking Feasibility*0.10)`

Priority: 80-100 Very High, 65-79 High, 45-64 Medium, <45 Low.

Do not assign arbitrary values to missing metrics; flag incomplete scores provisional and document missing evidence. Review high-CPC/low-volume queries individually. `SV x CPC` may be used as a supplemental paid-search demand proxy only; never present it as expected revenue/profit/organic traffic value.

### 8. Check existing pages and cannibalization

When a website URL is supplied: extract indexable URLs; review titles/H1s/primary content; identify existing ranking queries (GSC/Ahrefs); match clusters to existing pages; identify URLs competing for same intent; decide create/optimize/expand/consolidate; preserve valid parent-child architecture.

Do not recommend a new page when an existing page sufficiently satisfies the same intent.

### 9. Assign final decisions

Per query assign one QDP decision:
- `Yes` -> Create or retain an independent page
- `No - Same Intent` -> Map to same page as primary cluster
- `No - Supporting Intent` -> Include as a section within a broader page
- `No - Irrelevant` -> Exclude from content architecture
- `Review Required` -> Collect more evidence before deciding

Also assign implementation action: Create New Page / Optimize Existing Page / Expand Existing Page / Consolidate Pages / Map as Secondary Keyword / Add Content Section / Exclude / Manual Review.

Assign recommended page type, parent page, target URL or proposed slug to each eligible cluster. Select one primary keyword per page based on semantic accuracy, intent, business relevance, verified demand, and commercial value (not automatically highest SV/CPC).

### 10. Confidence

- **High:** strong agreement across live SERP evidence, intent, business relevance, and available site data.
- **Medium:** sufficient evidence with limited uncertainty.
- **Low:** incomplete/inconsistent/unavailable evidence.

Flag contradictory SERPs, mixed intent, missing metrics, and uncertain geo targeting for review.

## Output

Produce the deliverable as a structured Excel workbook/Google Sheet (or a CSV bundle when spreadsheet tooling is unavailable). Use the exact 8-sheet structure in [references/patterns-and-output.md](references/patterns-and-output.md): QDP Analysis, Keyword Clusters, SERP Evidence, SERP Comparison, Page Mapping, Keyword Pattern Coverage, Data Sources and Limitations, Executive Summary.

**Spreadsheet quality standards**
- Filters on all data tables; freeze headings.
- Numeric formatting for SV, CPC, percentages, scores.
- Formulas for calculated metrics where appropriate.
- Conditional formatting for priority and QDP decisions.
- Sort final page opportunity list by priority.
- Unique cluster IDs across sheets.
- Preserve source references and extraction dates.
- Keep raw evidence separate from analytical recommendations.
- Include one row for every evaluated query, including excluded queries.
- Do not double-count close-variant search volumes.

## Strict Execution Rules

- Never fabricate search volume, CPC, KD, rankings, competitors, URLs, or API responses.
- Never approve a page based on search volume alone or CPC alone.
- Never assume different keywords require different URLs.
- Never merge distinct search intents solely because wording appears similar.
- Never claim complete research when API limits or unavailable data restrict coverage.
- Treat SERPs as evidence, not absolute instructions.
- Return clear, evidence-backed recommendations and documented limitations.

The final objective is to identify the minimum number of useful, independently valuable pages required to capture the maximum relevant search demand and commercial opportunity.
