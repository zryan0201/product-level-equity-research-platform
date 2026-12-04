# Mobile Agent App Architecture

This file lives in `app_building/` so the app-facing materials stay grouped together.

This project is now moving toward a **mobile-first app architecture** instead of a web-first demo.

## Product Direction

The Flutter app is treated as a **client for an agentic backend**, not as the place where crawling, filings analysis, and multi-step reasoning happen.

That split is intentional:

- the **mobile app** should stay fast, simple, and review-friendly
- the **backend pipeline** should handle source discovery, extraction, peer filtering, and payload building
- the **agent layer** should orchestrate tool calls, choose official sources, and decide when a result needs human review

## Recommended System Layers

### 1. Mobile client

The Flutter app should handle:

- company search and request submission
- job status updates
- completed workspace browsing
- review queue interaction

Current mobile app sections:

- `Discover`
- `Jobs`
- `Workspace`
- `Review`

### 2. Backend pipeline

The Python pipeline should continue to own:

- source discovery
- SEC / official source fetching
- anchor-company extraction
- peer filtering
- comparison generation
- app payload assembly

### 3. Agent orchestration

The agent layer should sit on top of the pipeline and decide:

- what source inventory to build
- when to search the web
- when to use official filings versus product pages
- when a result is strong enough to surface directly
- when to send a result to `needs_review`

### 4. Storage and app payloads

The app should never parse raw pipeline outputs one by one.

Instead, the backend should expose app-ready contracts such as:

- `app_dashboard_payload.json`
- `mobile_agent_app_state.json`

## Suggested API Shape

These are the next backend endpoints to build:

1. `POST /api/mobile/jobs`
Creates a new company-research job from a query like `Robinhood` or `Cisco`.

2. `GET /api/mobile/jobs`
Returns recent jobs for the signed-in user or current session.

3. `GET /api/mobile/jobs/{job_id}`
Returns job status, workflow stage, summary, and review counts.

4. `GET /api/mobile/companies/{company_id}/workspace`
Returns the app-ready workspace payload for a completed job.

## Why This Is Better

- the app remains responsive on phones
- heavy crawling and reasoning stay off-device
- agent behavior becomes observable through jobs and review states
- the same backend can support iOS, Android, macOS, and later web
- confidence gating stays consistent across every client

## Current Status

Already in place:

- mobile app state contract generation
- Flutter mobile-first shell
- queue/workspace/review information architecture
- payload-backed featured company workspace
- local mobile job API with `app-state`, `jobs`, and `workspace` endpoints
- real local background execution for `Ciena`, `Robinhood`, and `Cisco`

Next most important step:

- replace the local demo API with a production backend that can run real agent jobs
