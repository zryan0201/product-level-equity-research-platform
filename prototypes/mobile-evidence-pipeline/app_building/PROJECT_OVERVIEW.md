# Full Pipeline Overview

This file lives in `app_building/` so the demo-facing app materials stay in one place.

This document is the readable, presentation-friendly version of the technical `README.md`.

## What This Project Does

This project builds a source-backed company comparison pipeline.

Given a public company, the system:

1. finds official sources such as SEC filings, investor materials, and product pages
2. extracts a structured company profile with segments and products
3. builds a comparable peer universe using only currently listed public companies
4. compares anchor products against peer products with confidence scoring
5. publishes one app-ready payload for a dashboard or web product

## Current Goal

The current MVP is designed to answer:

**"Can we automatically build a reliable, source-backed comparable-company review workflow for a public company?"**

Right now, the answer is yes for supported company patterns, with stronger coverage in selected verticals.

## Current Workflow

```mermaid
flowchart TD
    A["Company Input<br/>name + ticker + domains"] --> B["Source Discovery<br/>SEC filings + IR pages + product pages"]
    B --> C["Industry Routing<br/>SEC SIC / NAICS / GICS -> profile"]
    C --> D["Anchor Extraction<br/>company / segments / products"]
    D --> E["Peer Catalog Build<br/>public-company filtered peers"]
    E --> F["Comparison Engine<br/>rule-based matching + confidence"]
    F --> G["App Payload<br/>dashboard-ready JSON"]
```

## What We Have Built So Far

### 1. Core data foundation

- Frozen shared schemas for anchor companies, segments, products, peer records, routing, and comparisons
- Centralized config and reusable JSON helpers
- A modular `scripts/` structure instead of notebook-only logic

### 2. Source-backed extraction pipeline

- Official source discovery across SEC, investor relations pages, sitemaps, and product pages
- Anchor-company extraction for company description, segments, and products
- Semi-manual where appropriate, but structured and reusable

### 3. Industry-aware routing

- Standard-taxonomy-first routing using official classifications
- Internal profile routing separated from official classification
- Generic fallback for unsupported industries

### 4. Comparable-company controls

- Comparable companies must be currently listed public companies
- SEC ticker-exchange verification is built into the pipeline
- Excluded companies are tracked in an audit file

### 5. App-ready output layer

- One aggregated payload for front-end or dashboard use
- Includes company summary, peer universe, comparisons, review queue, and source evidence

## Supported Coverage Right Now

### Full support

- `networking / telecom infrastructure`
- `fintech / brokerage`

### Partial / fallback support

- other industries through generic routing and stricter extraction gates

This is intentional. The project is designed to prefer **high-quality supported coverage** over weak "universal" coverage.

## Key Design Principles

### 1. Use official standards

We do not invent industry labels as the external truth.

We use official classification standards when available, such as:

- SEC SIC
- NAICS
- GICS-style mapping rules

### 2. Separate official classification from internal logic

- `classification.json` stores the official external classification
- `routing_decision.json` stores the internal extraction profile decision

This keeps the methodology clean and defensible.

### 3. Do not force low-confidence output

The system now uses confidence gating:

- strong results are kept
- weaker results are flagged for review
- unsupported cases fall back to generic extraction instead of pretending to know too much

## Main Outputs

These are the most important files in the current pipeline:

- `data/processed/ciena/ciena_master.json`
  Ciena anchor-company master record
- `data/processed/ciena/classification.json`
  official classification output
- `data/processed/ciena/routing_decision.json`
  internal profile-routing explanation
- `data/processed/peer_records.json`
  current peer catalog
- `data/processed/verified_comparisons.json`
  product-level comparison records
- `data/processed/app_dashboard_payload.json`
  front-end-ready payload for app or web display

## Best File To Show In A Demo

If you want to show only one file, use:

`data/processed/app_dashboard_payload.json`

This is the best demonstration file because it already combines:

- company snapshot
- classification
- routing decision
- peer universe
- comparison summary
- review queue
- source evidence

## Current Example Companies

We have already validated the framework on:

- `Ciena`
- `Robinhood`
- `Cisco`

These examples show:

- vertical specialization
- transferability across company types
- source-backed structured output

## Sample Pipeline Walkthrough

Here is one concrete example that is easy to show in a demo:

**Ciena `WaveRouter family` -> Arista `7800R4 Series`**

This example shows how one product-level comparison moves through the pipeline:

1. **Company input**
   - The system starts with `Ciena` as the anchor company.

2. **Industry routing**
   - Ciena is routed into the `networking / telecom infrastructure` profile using official classification logic.

3. **Anchor extraction**
   - The pipeline extracts `WaveRouter family` from official Ciena sources.
   - Product description:
     `Scalable coherent-routing platforms designed to deliver WAN capacity where and when it is needed.`

4. **Peer universe filtering**
   - The system keeps only currently listed public peers.
   - `Arista Networks` remains in the valid comparable universe.

5. **Product comparison**
   - The system matches `WaveRouter family` with `Arista 7800R4 Series`.
   - Result:
     - `confidence_score = 0.67`
     - `status = candidate_for_review`
     - `match_type = functional`

6. **Why the match was kept**
   - Both align on `routing` and `switching`
   - Both fit `cloud and AI infrastructure`
   - Both fit `service provider networks` and `wide area networking`
   - Both support use cases such as `capacity expansion`, `network transformation`, and `WAN scaling`

7. **Evidence retained**
   - Ciena evidence source:
     `src_10k_2025`
   - Arista evidence source:
     `src_arista_7800r4_page`

This is a good demo example because it shows:

- official-source extraction
- public-company filtering
- product-to-product matching
- confidence scoring
- evidence-backed output

## Current Product Interpretation

If this becomes a web app, the architecture is:

- **pipeline layer** for discovery, extraction, filtering, and matching
- **payload layer** for front-end consumption
- **presentation layer** for the final app or dashboard

This means the web app should primarily read:

- `app_dashboard_payload.json`

instead of directly reading every raw intermediate JSON file.

## Suggested Next Step

The next practical step is not more raw extraction complexity.

The next best step is to build the **web or app presentation layer** on top of the payload we already generate.

That would let us show:

- company overview
- segment and product cards
- comparable company cards
- top product matches
- analyst review queue
- source evidence panel

## Short Summary

This week, the project moved from a working pipeline to a more product-ready system.

We now have:

- stronger industry-specific extraction
- official classification-based routing
- current-public-company filtering
- confidence-based review controls
- a front-end-ready output file for app integration
