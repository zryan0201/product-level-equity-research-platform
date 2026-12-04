# Offering-profile pilot: Palantir

## Purpose

Separate a company's named offerings, commercial models, customer segments,
geographies and recognized revenue. These are different dimensions, not one
additive tree. This is a reviewed Palantir pilot, not a claim of automatic
classification or complete platform-level revenue coverage for every company.

## Files and rebuild

- `PLTR.json`: reviewed source definitions, platform profiles and functional comparisons.
- `scripts/build_offering_profile.py`: cache validation, filing fact replay,
  dimensional reconciliation, metrics, deterministic export and optional publication.
- `data/raw/offering_profiles/PLTR/`: cached official web documents and retrieval metadata.
- `technology/outputs/offering_profiles/PLTR/profile.json`: full portable profile.
- `technology/outputs/offering_profiles/PLTR/validation.json`: build checks and DB fingerprint.
- Sibling `app_backend/data/offering_profiles/`: immutable, hash-checked serving bundle.

From the Technology Full Pipeline directory:

```bash
python scripts/build_offering_profile.py --fetch
python scripts/build_offering_profile.py --publish
python -m pytest tests/test_offering_profile.py -q
```

Requires Python 3.11+, requests and beautifulsoup4; tests require pytest.
`--fetch` downloads only missing configured official pages. Existing SEC caches
are reused. A missing filing cache fails explicitly. Reruns without `--fetch`
are offline. Publication preserves profiles for other companies and writes the
new manifest atomically. It never writes to `product_intel.db`.

## Method and limitations

The profiles and functional comparisons are source-backed editorial work, not
a newly trained ML model. Automated checks validate references, identities,
cached document hashes, selected source anchors, financial contexts and totals.
Anchor presence is not automatic semantic verification of every sentence.
Descriptions have been inspected against official documentation for this pilot.

The filing extractor checks CIK, USD units, the revenue concept, context dates,
dimensions and scale. It accepts full-year and standalone quarter durations,
not year-to-date amounts disguised as quarters. The Commercial member changed
between the reviewed filings; both explicit member aliases are mapped to the
same reporting scope. Unknown dimensions and unresolved conflicts are not
silently pooled.

Financial sources are the FY2025 10-K and Q1 2026 10-Q. They provide FY2023-25
and Q1 2025/Q1 2026 comparisons, not a continuous quarterly panel. This is not
a latest-filing discovery run. Product documents are current retrieval snapshots,
not historical feature vintages. Additional quarterly filings remain future work.

Revenue views:

1. Government + Commercial equals company revenue.
2. United States + United Kingdom + Rest of world independently equals company revenue.
3. International is calculated as United Kingdom + Rest of world; it is not
   added to those inputs again. The geographic basis is customer headquarters
   or agency location at the sale, not deployment or end-user location.
4. U.S. Government and U.S. Commercial are separately dated, rounded MD&A
   disclosures for Q1 2025 and Q1 2026. They are partial cross-scopes and must
   not be reconciled as exact numbers. No international customer split is guessed.

Share = scope revenue / same-period total. YoY = current / prior-year same
scope-period - 1. Growth contribution in percentage points = scope change /
prior-year company revenue * 100. Contributions add only within one complete
partition. QoQ is null if the immediately preceding quarter is absent. No
interpolation, annual-to-quarter spreading, text weighting or platform allocation
is performed.

Platform revenue, estimates and forecasts remain null. Professional services
are a company commercial model, not a fifth software platform. Named tools,
shared capabilities and deployment concepts have distinct kinds; none is
assumed to be a separately sold SKU.

Each functional comparable has evidence for both sides, an overlap, a difference,
and an explicit analyst-inference label. There is no calibrated similarity
percentage or claim of validated customer substitution. Databricks has no
stock ticker assigned by this profile. No Gotham comparable is forced.

## Serving and UI

`GET /companies/PLTR/offerings` returns the complete profile. Canonical product
names are reused by search and product endpoints. The existing revenue endpoint
gets four source-verified identities and five broader reporting scopes, without
creating any named-platform revenue. The original revenue bundle is unchanged.

Old PLTR generic matches remain in SQLite for audit but are quarantined from
the served peer, comparable and graph endpoints. The graph keeps the PLTR node;
the three unscored functional comparisons live on its company page instead.
Other companies' revenue payloads are checked for equality against the base bundle.
Global graph edges incident to PLTR are intentionally removed, including those
visible from another company's graph.

The legacy company summary is replaced only for companies with a valid profile.
Missing optional profiles leave legacy endpoints usable; a corrupt profile
endpoint returns 503 and cannot silently invent data. Raw source files and local
paths are not included in public API responses.

Frontend: customer-type drill-down, four revenue-dimension views, period
selector, four platform profiles, component detail, relationships, functional
comparisons, company commercial models, source register and explicit revenue gaps.
The company-level baseline forecast in the existing header is not a platform
forecast and is not upgraded by this pilot.

## Revenue hierarchy and shared highlights

The default Palantir view now uses an explicit tree: company -> United States /
International -> U.S. Government / U.S. Commercial. Tree relationships come
from `revenue_tree_config`, not label similarity. Every parent/child relation
uses the same start date, end date, duration and currency. Cycles, repeated
scopes, missing members of a configured partition and bad reconciliations fail.
Rounded disclosures are checked using the sum of half-rounding units, not
rescaled to make the amounts add. Company share and parent share use different,
explicit denominators. International customer splits are not inferred. Annual
views never borrow children from quarterly periods. The hierarchy and highlight
period selectors are synchronized for the reviewed company profile.

`GET /companies/{ticker}/filing-highlights` is a shared, read-only revenue
summary for the whole serving universe. `app_backend/app/filing_highlights.py`
consumes the existing hash-checked revenue snapshot and reviewed offering
supplement. It does not mutate either source. Official methods, source traces,
currency, amounts, period duration and filed dates are checked again. Bounds
are not converted into point estimates. Conflicting same-scope observations
are withheld. Calculated subtotals must replay against their direct inputs.

YoY requires the same reporting scope, currency, dimensional identity, value
qualification and source-document fingerprint. Fiscal-year date differences
allow 52/53-week years; ambiguous comparisons are withheld. This is deliberately
stricter than just matching a company and product label. Annual and quarterly
facts are never mixed; year-to-date facts cannot masquerade as standalone
quarters. Each visible observation carries its scope, source, disclosure date,
precision qualifier and, when applicable, prior-period evidence.

This first shared layer covers revenue only. It is not a complete earnings
summary and does not yet summarize profit, cash flow, guidance, material risks
or causal management commentary. It uses cached evidence, not live discovery
of the latest filings. No LLM or paid API call is required.

The rollout is intentionally split into two statuses: usable revenue highlights
and a reviewed full offering chain. Receiving highlights does not certify the
company's products, commercial models, component relationships or comparable
products to the Palantir pilot's depth. Existing company and product routes are
preserved; companies without qualifying evidence show a pending state.

Rebuild the all-company readiness ledger:

```bash
python scripts/audit_company_information_rollout.py
```

Outputs: `technology/outputs/company_information_rollout/summary.json` and
`company_rollout_status.csv`. Each company has evidence coverage, source dates,
reviewed-chain status, exclusions and the remaining actions. This is a machine
generated work list, not another mandatory manual-review spreadsheet.

Next stages: add complete reviewed offering chains in representative hardware,
software and service batches; add earnings/cash-flow/risk evidence; then
discover newer filings and broaden history. Do not classify all companies as
Government/Commercial, and do not turn template availability into a coverage claim.

## Verification

Tests cover exact and rounded facts, independent partitions, International
subtotals, member-name drift, growth contributions, missing-quarter behavior,
numeric inheritance prohibitions, source references, two-sided comparisons,
idempotent publication and preservation of other companies' data. Backend tests
exercise search, profiles, coverage, missing/corrupt supplements and quarantined
graph edges. UI QA covers desktop/mobile dimensions and major drill-down paths.
Shared-highlight tests exercise every universe company's endpoint, no-source
states, source conflicts, bounds, invalid dates, nonfinite values, scope/currency
and disclosure-vintage mismatches, and immutable input data.
