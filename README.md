# AutoForensic

An AI-assisted vehicle damage assessment and digital forensics application.

## Pricing and estimate API

The FastAPI application exposes:

- `GET /api/v1/pricing/catalog/vehicles` for the locally catalogued makes/models,
  vehicle segments, and supported part categories.
- `POST /api/v1/pricing/lookup` for a cache-aside part price lookup.
- `POST /api/v1/pricing/estimate` for an itemized indicative repair estimate.

Pricing checks the SQLite cache, then the curated local OEM catalog. If
`SERPER_API_KEY` is configured, it may query Serper's search index for matching
Boodmo product results; it does not scrape Boodmo pages. When neither source
provides a match, a segment-derived estimate is calculated only from observed
local catalog prices. Categories without a relevant catalog price remain
unpriced and require a verified supplier or surveyor input.

Set optional runtime configuration in the process environment (the application
does not load `.env` files itself):

- `SERPER_API_KEY` — optional Serper search API key.
- `PRICING_CACHE_TTL_DAYS` — cache lifetime in days (default `30`).
- `PRICING_CACHE_DB` — SQLite cache path (default `web/data/part_price_cache.sqlite3`).

Search-index and segment-derived prices are not supplier quotes. Estimates are
indicative and require fitment, labor-rate, tax, deductible, NCB, and policy-term
verification by the insurer or surveyor. Paint-material costs are excluded until
a verified rate is configured.

Vehicle claim totals and the assessment-page table use the same actuarial
estimate. The existing `cost_breakdown` fields remain in claim responses as a
backward-compatible projection of that estimate; repair actions do not include
replacement-part prices, while replacement actions retain catalog/provider
pricing.
