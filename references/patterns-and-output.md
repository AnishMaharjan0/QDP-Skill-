# QDP Patterns and Output Templates

## Keyword Expansion Patterns

### Local Service Query Patterns
Evaluate (when relevant to the business/service area):
- Service + location
- Location + service
- Service + in + location
- Service + location + state
- Location + state + service
- Service + near me
- Service provider + location
- Location + service provider
- Service company + location
- Service contractor + location
- Service specialist + location
- Service technician + location
- Emergency + service + location
- Service + cost + location
- Service + residential + location
- Service + commercial + location

Also evaluate applicable city abbreviations, state abbreviations, neighborhoods, counties, regional names, and geographic synonyms. Only expand into locations supported by the business's actual or potential service area.

### Service Query Patterns
- Primary service
- Service installation / repair / replacement / maintenance / inspection / troubleshooting
- Emergency service
- Residential service / Commercial service
- Service company / contractor / provider
- Service cost / benefits / alternatives

### E-commerce Query Patterns
- Product type
- Product + material / size / color / feature / compatibility / audience / application / use case / brand / price
- Buy + product
- Product + for + intended purpose
- Product + problem solved

### Informational Query Patterns
- What / Why / How / When / Where
- Types / Benefits / Problems / Causes / Solutions
- Cost / Comparison / Examples / Alternatives
- Checklist / Process / Maintenance / Requirements

### Semantic Expansion
Extract relevant: synonyms, singular/plural variations, abbreviations, acronyms, lexical variations, word-order variations, regional terminology, hypernyms, hyponyms, entity attributes, related entities, problem-solution relationships, parent-child relationships.

Collect further opportunities from competitor titles, ranking pages, related searches, Google autocomplete, and People Also Ask.

## Spreadsheet Output (8 sheets)

Generate a structured Excel workbook or Google Sheet.

### Sheet 1: QDP Analysis
Columns:
`Primary Keyword | Keyword Variation | Query Pattern | Entity | Attribute | Location | SV | CPC | Currency | KD | Search Intent | Parent Topic | SERP Overlap | Dominant Page Type | Existing URL | Cluster ID | QDP Decision | Recommended Action | Proposed URL | Priority Score | Priority | Confidence | Decision Reason | Source`

### Sheet 2: Keyword Clusters
Columns:
`Cluster ID | Primary Keyword | Secondary Keywords | Verified Search Demand | Primary Keyword CPC | Highest Relevant CPC | Search Intent | Page Type | Parent Page | QDP Decision | Recommended URL | Priority`

Notes:
- "Verified Search Demand" should reflect deduped/close-variant-aware demand; do not double-count.
- One row per cluster (cluster representative).

### Sheet 3: SERP Evidence
Columns:
`Keyword | Search Location | Device | Rank | Ranking URL | Domain | Page Title | Page Type | Search Intent | SERP Features | Provider | Extraction Date`

Notes:
- One row per organic result per query. Record SERP features separately (semicolon-separated) or in a consistent format.

### Sheet 4: SERP Comparison
Columns:
`Query A | Query B | Shared URLs | SERP Similarity | Intent Match | Page Type Match | Entity Match | Geographic Match | Recommended Relationship | Reason`

Recommended Relationship values: `Same page`, `Different page`, `Parent/child`, `Section on parent`, `Review required`.

### Sheet 5: Page Mapping
Columns:
`Primary Keyword | Supporting Keywords | Existing URL | Recommended URL | Page Type | Parent Page | Implementation Action | Cannibalization Risk | Priority | Recommendation`

### Sheet 6: Keyword Pattern Coverage
Columns:
`Query Pattern | Generated Keyword | Discovery Source | Metric Retrieved | SERP Retrieved | Included or Excluded | Reason`

Purpose: prove coverage and document gaps/untested patterns.

### Sheet 7: Data Sources and Limitations
Columns:
`Provider | Endpoint or Report | Market | Language | Extraction Date | Metric | Data Status | Limitation | Notes`

Purpose: data freshness, scope, and explicit limitations (API budget, missing metrics, unavailable SERPs).

### Sheet 8: Executive Summary
Report (table or labeled rows):
- Total discovered queries
- Total validated queries
- Total keyword clusters
- Queries deserving independent pages
- New page opportunities
- Existing pages requiring optimization
- Consolidation opportunities
- High-CPC opportunities
- Excluded queries
- Queries requiring further research
- Highest-priority page opportunities (list top items with URL/slug, action, priority, reason)

## Decision Values (use exactly)

**QDP Decision**
- `Yes`
- `No - Same Intent`
- `No - Supporting Intent`
- `No - Irrelevant`
- `Review Required`

**Implementation Action**
- `Create New Page`
- `Optimize Existing Page`
- `Expand Existing Page`
- `Consolidate Pages`
- `Map as Secondary Keyword`
- `Add Content Section`
- `Exclude`
- `Manual Review`

**Confidence**
- `High`
- `Medium`
- `Low`

## Scoring Reference

Normalize factors 0-100 within the same relevant market/candidate set.

`Priority Score = (CPC Score * 0.35) + (SV Score * 0.20) + (Business Relevance * 0.20) + (Commercial Intent * 0.15) + (Ranking Feasibility * 0.10)`

Priority bands: 80-100 Very High, 65-79 High, 45-64 Medium, <45 Low.

- Mark incomplete scores as provisional; document missing evidence.
- High CPC must never override failed page eligibility.
- `SV x CPC` is a supplemental paid-search demand proxy only (not revenue/profit/organic value).
