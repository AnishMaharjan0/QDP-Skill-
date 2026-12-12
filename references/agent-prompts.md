# Subagent prompts

Launch with the Agent tool (`general-purpose`); all chunk agents in one message so they run in parallel.
Replace `<WORK>` with the absolute work dir and `<i>` with the chunk number. The Ahrefs MCP tool names
carry a server prefix in this session: find them with ToolSearch ("keywords-explorer").

## Volume + CPC (Ahrefs) — one agent per chunk

```
Pull Ahrefs search volume and CPC for a fixed keyword list. Do not invent data.

Private temp dir: <WORK>/tmp_chunk<i>/ (create it; write nothing anywhere else except the final CSV).
Input: <WORK>/variants_chunk<i>.json (JSON array of keywords).

Load the Ahrefs keywords-explorer-overview tool via ToolSearch. Send keywords in batches of 500 in file
order. Each call: country "us", select ["keyword","volume","cpc"],
where {"or":[{"field":"volume","is":["gt",0]},{"field":"cpc","is":["gt",0]}]}, keywords=[batch].
Only keywords with volume or CPC come back. CPC is returned in USD CENTS: keep it as returned.

After each call save that call's returned rows to tmp_chunk<i>/r{n}.json exactly as returned. At the end
build <WORK>/ahrefs_vol_chunk<i>.csv from those files with python's csv module, header
keyword,volume,cpc_cents (cpc_cents = the returned cpc value unchanged; empty when null).

Verification (mandatory, python): every CSV keyword is in variants_chunk<i>.json; no duplicates.
Fix before finishing. Then delete tmp_chunk<i>/.

Report: batches, keywords sent (must equal file length), rows returned, units used, verification
result. Under 80 words.
```

DataForSEO fallback (Ahrefs unavailable): `keywords_data/google_ads/search_volume/live` returns `cpc`
in USD; write it as `cpc_cents` x 100 so the build reads one unit. It rate-limits at about 12 calls a
minute shared across agents.

## Discovery (Ahrefs) — one agent

Tell the user the likely unit cost first (about 3k units per seed at 500 rows).

```
Discovery: find every keyword Ahrefs knows that contains a city/industry seed plus a service term, so we
catch phrasings we did not generate. Do not invent data.

Seeds and terms: <WORK>/discovery_plan.json -> "seeds" and "terms".
Tool: the Ahrefs keywords-explorer-matching-terms tool (load via ToolSearch; call the Ahrefs doc tool
for "keywords-explorer-matching-terms" and "filter-syntax" first). Per seed: country "us", keywords
[seed], select ["keyword","volume","cpc"], limit 500, where: (volume > 0 OR cpc > 0) AND keyword
contains (isubstring) ANY of the terms (an OR of isubstring conditions on the keyword field). Several
seeds in parallel. A seed that returns exactly 500 rows is capped: note it.

Private temp dir <WORK>/tmp_disc/. Write <WORK>/ahrefs_discovery.csv (python csv), header
seed,keyword,volume,cpc_cents (cpc as returned, in cents), deduped by keyword (keep first seed).
Delete tmp_disc/.

Report: seeds queried, rows written, capped seeds, empty seeds, total units used. Under 100 words.
```

## SERP via MCP (no API keys) — split the list across 2–4 agents

Run `python3 $S/mqa.py serp-todo <WORK>`; it writes `serp_todo.json` ([keyword, location] pairs). Split
it into `serp_todo_<k>.json`, one per agent.

```
Fetch the live Google top-10 for each [keyword, location] pair in <WORK>/serp_todo_<k>.json.
Do not invent data. Private temp dir: <WORK>/tmp_serp<k>/.

Use ONE provider, in this order of preference:
 a) DataForSEO MCP api_request POST /v3/serp/google/organic/live/regular with
    [{"keyword": kw, "location_name": "<location without spaces after commas>", "language_code": "en",
    "depth": 10}]; if the location is rejected, retry with "<state>,United States". Organic items only,
    in rank order.
 b) Ahrefs serp-overview with keyword, country "us", select ["position","url","title"], top_positions 10
    (US-level only; empty for many low-volume keywords).

For each keyword write {"provider": "dataforseo"|"ahrefs", "location": "<what you used>",
"retrieved_at": "<YYYY-MM-DD>", "results": [{"pos": n, "title": ..., "link": ...}, ...]}, or
{"provider": null, "error": "<why>"} if nothing came back. Save all entries as one JSON object keyed by
keyword to <WORK>/serp_mcp_<k>.json. Delete tmp_serp<k>/.

Report: keywords done, empty, provider used, cost/units. Under 80 words.
```

Then `python3 $S/mqa.py merge-serp <WORK>` and `build` again.
