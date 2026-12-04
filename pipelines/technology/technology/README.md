# Technology Workspace

This workspace organizes the ICB v5.0 Technology mapping by sector and subsector.

The design goal is: each subsector can run independently, each sector can join its own subsectors, and the master layer can merge the whole Technology industry.

## Standard

- Standard: Industry Classification Benchmark (Equity)
- Version: v5.0
- Publication date: 2026-03
- Industry: `10 Technology`
- Taxonomy file: `data/taxonomy/icb_technology_v5_2026.json`

## Structure

- `master/`: Technology-level merge config
- `sectors/`: one folder per ICB sector
- `sectors/<sector>/subsectors/<subsector>/`: independent subsector pipeline workspace
- `registry.json`: generated index for the full workspace

## Sectors

- `101010` Software and Computer Services
- `101020` Technology Hardware and Equipment

Regenerate this workspace with:

```bash
python3 ciena_mvp_project/scripts/build_technology_mapping_scaffold.py
```

## Company Mapping

The classified company universe is stored at:

- `us_technology_sector_companies_icb_classified_2cols.csv`

Map that file into master, sector, and subsector registries with:

```bash
python3 ciena_mvp_project/scripts/build_technology_company_mappings.py
```

This writes:

- `master/inputs/company_universe_registry.json`
- `sectors/<sector>/inputs/company_registry.json`
- `sectors/<sector>/subsectors/<subsector>/inputs/company_seed_registry.json`

## First Subsector Pipeline

The first working subsector pipeline is:

- `10102010 Semiconductors`

Run it with:

```bash
python3 ciena_mvp_project/scripts/build_semiconductor_subsector_pipeline.py
```

Comparable-company candidates are matched at the product/service-lane level.
They do not have to come from the same ICB sector or subsector. Cross-taxonomy
matches are retained, labeled, and routed into the review queue.

## Official SEC Filing Cache

Cache official SEC filings for the semiconductor subsector with:

```bash
python3 ciena_mvp_project/scripts/cache_official_sec_filings.py \
  --scope semiconductors \
  --forms 10-K 10-Q 20-F 6-K \
  --limit-per-form 1
```

The cache checks local files first and does not re-download unless `--refresh`
is supplied. Raw SEC submissions and filing documents are stored under:

- `data/raw/sec/`

The semiconductor pipeline reads the generated SEC inventory from:

- `sectors/101020_technology_hardware_and_equipment/subsectors/10102010_semiconductors/inputs/sec_filing_inventory.json`

Foreign issuers may use `20-F` and `6-K` instead of `10-K` and `10-Q`.
