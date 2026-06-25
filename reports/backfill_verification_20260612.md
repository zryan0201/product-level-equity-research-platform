# Backfill Verification Report — 2026-06-12

Scope: all 149 manually curated backfill products. Method: every `source_url`
fetched and classified; high-risk ownership/recency claims cross-checked via
web search.

## URL check results

| Verdict | Count | Action |
| --- | --- | --- |
| Verified (page loads, product confirmed) | 128 | confidence → `medium_url_verified_20260612` |
| Bot wall / JS shell (page exists, content unverifiable by fetcher) | 19 | confidence → `medium_url_unverified_bot_wall`; spot-check in a browser |
| Page loads but brand not shown on it (MKSI ESI, VSAT Inmarsat GX) | 2 | confidence → `medium_url_loads_brand_not_shown` |
| Dead URLs found and **fixed** | 3 | CIEN 6500 → `/products/6500` (verified); ON Hyperlux → official `/solutions/technology/hyperlux`; ONTO Dragonfly → products index |

Bot-wall domains (likely fine, just block fetchers): arista.com (7800R),
analog.com (SHARC/Blackfin), seagate.com (Exos/IronWolf/Mozaic), sony.com
(Bravia/Alpha), microchip.com (PIC), motorolasolutions.com (APX NEXT), hp.com
(LaserJet), supermicro.com (SuperServer), zebra.com, sentinelone.com,
klaviyo.com, st.com (STM32Cube), rubrik.com (Ruby), docusign.com (IAM),
opentext.com (Aviator).

## Fact checks (web search, June 2026)

| Claim | Verdict |
| --- | --- |
| Tektronix belongs to Ralliant (RAL) | **Confirmed** — Fortive completed the Ralliant spin-off 2025-06-25; Tektronix is a Ralliant subsidiary (Fortive IR, SEC filings) |
| Keithley belongs to Ralliant | **Confirmed** — Keithley is a Tektronix sub-brand (since 2010), follows Tektronix into Ralliant; keithley page lives on tek.com |
| CoinDesk owned by Bullish (BLSH) | **Confirmed** — coindesk.com identifies as Bullish-owned |
| onsemi Hyperlux is a real product family | **Confirmed** — official page at onsemi.com/solutions/technology/hyperlux (LP/SG/Automotive families) |

## Product renames discovered (descriptions updated)

- Salesforce renamed its clouds in 2025: Sales Cloud → **Agentforce Sales**,
  Service Cloud → **Agentforce Service**, Marketing Cloud → **Agentforce
  Marketing**, Data Cloud → **Data 360**, Platform → **Agentforce 360
  Platform**. Old names kept as product names (still how filings refer to
  them), rename noted in descriptions.
- IonQ Aria: system **retired as of 2026** per IonQ's own page — noted; kept
  as a historical product entity.

## Human browser check (closed 2026-06-12)

All 19 bot-walled URLs + 2 brand-not-shown URLs were opened manually by Ryan:

- 9 confirmed working as-is → `medium_url_verified_human_20260612`
  (ANET 7800R, STX Exos/IronWolf/Mozaic, Sony Bravia/Alpha, STM32Cube,
  MKSI ESI, VSAT Inmarsat GX)
- 12 were genuinely dead (site restructures) → replaced with current official
  pages found via web search → `medium_url_replaced_search_verified_20260612`:
  ADI SHARC + Blackfin (analog.com new product-category paths), MCHP PIC
  (microcontrollers path change), MSI APX NEXT (two-way-radios path), HPQ
  LaserJet (`/printers/laserjet-printers.html`), SMCI SuperServer (moved to
  eStore), ZBRA Workcloud (`workcloud-solutions.html`), SentinelOne Purple AI
  (`/platform/purple/`), Klaviyo CDP (now branded Klaviyo Data Platform),
  Rubrik Ruby (docs page), Docusign IAM (`/intelligent-agreement-management`),
  OpenText Aviator (`/aviator-ai`).

Verification status: **149/149 closed.** No row remains unverified.

Sources: Fortive press release (investors.fortive.com), Ralliant SEC Form
10-12B / DEF 14A (sec.gov), Benzinga 2025-06 coverage, onsemi.com, coindesk.com.
