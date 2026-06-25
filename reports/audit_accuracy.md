# Accuracy Audit — product_intel.db

## 1. Revenue percent consistency
- listings with revenue sources: 888
- listings where every source has a percent: 304
- percent sum > 110 (impossible top-3): **0**
- single source > 100%: **0**
- negative percents: **0**

## 2-3. Referential validity
- peers pointing outside the 768-company universe: **0** / 4481
- product matches w/ peer ticker outside universe: **9** / 14235
- product matches w/o parseable peer ticker: 0

## 4. Pipeline granularity vs corrected name_class
- entities the pipeline called named-product/SKU but are generic categories: **3378** (24.6% of 13740)

| pipeline granularity | corrected class | n |
| --- | --- | --- |
| named_product_or_platform | product_category | 3319 |
| product_family | product_category | 3258 |
| named_product_or_platform | named_product_line | 2056 |
| product_family | named_product_line | 1707 |
| model_or_sku | specific_product | 1586 |
| named_product_or_platform | needs_review | 747 |
| product_family | needs_review | 634 |
| model_or_sku | named_product_line | 158 |
| product_family | specific_product | 130 |
| named_product_or_platform | specific_product | 86 |
| model_or_sku | product_category | 59 |

## 5. Extraction artifacts (needs_review)
- flagged names: **1381**
- worst offenders:
  - VPG: Read more about Safer, Smarter, and More Productive Latest Financial News VPG Adds Two New C-Suite P
  - VPG: Read more about Safer, Smarter, and More Productive Latest Financial News VPG Adds Two New C-Suite P
  - VPG: Read more about Safer, Smarter, and More Productive Latest Financial News VPG Adds Two New C-Suite P
  - NOK: Nokia to modernize Vietnam Air Traffic Management Corporation’s communication network for improved s
  - NVMI: IBM Research and Nova Jointly Awarded the “Best Metrology Paper” at SPIE Advanced Lithography Confer

## 6. Evidence coverage
- companies with >=1 public URL evidence: 768 / 768
- companies with any evidence row: 768 / 768
- companies with derived SEC EDGAR link: 756 / 768

## 7. Known-product spot checks
| ticker | expected | found |
| --- | --- | --- |
| NVDA | GeForce | yes |
| NVDA | CUDA | yes |
| NVDA | Blackwell | yes |
| AMD | Ryzen | yes |
| AMD | EPYC | yes |
| AMD | Instinct | yes |
| INTC | Xeon | yes |
| INTC | Core | yes |
| MSFT | Azure | yes |
| MSFT | Windows | yes |
| MSFT | LinkedIn | yes |
| CRM | Salesforce | yes |
| CRM | Tableau | yes |
| CRM | Slack | yes |
| ADBE | Photoshop | yes |
| ADBE | Acrobat | yes |
| ORCL | Oracle | yes |
| ORCL | Java | yes |
| QCOM | Snapdragon | yes |

Spot-check hit rate: 19/19
