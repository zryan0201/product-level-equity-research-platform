from __future__ import annotations

import itertools
import re
from typing import Any

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


DOMAIN_STOPWORDS = {
    "and",
    "for",
    "from",
    "inc",
    "platform",
    "platforms",
    "product",
    "products",
    "service",
    "services",
    "solution",
    "solutions",
    "system",
    "systems",
    "technology",
    "technologies",
    "the",
    "with",
}


def normalize_text(value: Any) -> str:
    if value is None or (not isinstance(value, (list, tuple, dict, set)) and pd.isna(value)):
        return ""
    text = str(value or "").lower()
    text = re.sub(r"\([^)]*(?:usd|million|billion|%)?[^)]*\)", " ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def clean_lane_name(value: Any) -> str:
    if value is None or (not isinstance(value, (list, tuple, dict, set)) and pd.isna(value)):
        return ""
    text = str(value or "").strip()
    text = re.sub(r"\s*\([^)]*(?:usd|million|billion|%)?[^)]*\)\s*$", "", text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip()


def _number(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def select_canonical_company_rows(universe: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Select one company identity row per ticker while preserving all scope conflicts."""
    frame = universe.copy()
    for column in ("ticker", "company_name", "subsector_code", "effective_subsector_code"):
        if column not in frame:
            frame[column] = ""
        frame[column] = frame[column].fillna("").astype(str).str.replace(r"\.0$", "", regex=True)

    frame = frame[frame["ticker"].str.strip().ne("")].copy()
    exact_validated = (
        frame.get("effective_scope_status", "").fillna("").eq("current_subsector_validated")
        & frame["effective_subsector_code"].eq(frame["subsector_code"])
    )
    frame["_exact_validated_rank"] = np.where(exact_validated, 0, 1)
    frame["_scope_rank"] = frame.get("comparison_scope", "").fillna("").map(
        {"primary_subsector": 0, "adjacent_product_service_candidate": 2}
    ).fillna(1)
    frame["_validated_rank"] = np.where(
        frame.get("effective_scope_status", "").fillna("").eq("current_subsector_validated"), 0, 1
    )
    frame["_icb_rank"] = np.where(
        frame.get("icb_subsector_code", "").fillna("").astype(str).str.replace(r"\.0$", "", regex=True)
        == frame["subsector_code"],
        0,
        1,
    )
    quality = frame["quality_score"] if "quality_score" in frame else pd.Series(0.0, index=frame.index)
    consistency = (
        frame["pipeline_consistency_score"]
        if "pipeline_consistency_score" in frame
        else pd.Series(0.0, index=frame.index)
    )
    frame["_quality"] = pd.to_numeric(quality, errors="coerce").fillna(0.0)
    frame["_consistency"] = pd.to_numeric(consistency, errors="coerce").fillna(0.0)
    frame = frame.sort_values(
        ["ticker", "_exact_validated_rank", "_scope_rank", "_validated_rank", "_icb_rank", "_quality", "_consistency", "subsector_code"],
        ascending=[True, True, True, True, True, False, False, True],
        kind="stable",
    )

    primary_counts = frame.assign(
        _is_primary=frame.get("comparison_scope", "").eq("primary_subsector") & exact_validated
    ).groupby("ticker")["_is_primary"].sum()
    validated_counts = frame.assign(
        _is_validated=frame.get("effective_scope_status", "").eq("current_subsector_validated")
    ).groupby("ticker")["_is_validated"].sum()
    canonical = frame.drop_duplicates("ticker", keep="first").copy()
    canonical["canonical_company_id"] = canonical.get("company_id", canonical["ticker"].str.lower()).fillna(
        canonical["ticker"].str.lower()
    )
    canonical["canonical_subsector_code"] = canonical["subsector_code"]
    canonical["canonical_subsector_label"] = canonical.get("subsector_label", "")
    canonical["candidate_row_count"] = canonical["ticker"].map(frame.groupby("ticker").size()).astype(int)
    canonical["primary_row_count"] = canonical["ticker"].map(primary_counts).fillna(0).astype(int)
    canonical["validated_row_count"] = canonical["ticker"].map(validated_counts).fillna(0).astype(int)
    canonical["identity_resolution_method"] = np.where(
        canonical.get("comparison_scope", "").eq("primary_subsector"),
        "primary_subsector_preferred",
        np.where(
            canonical.get("effective_scope_status", "").eq("current_subsector_validated"),
            "validated_scope_fallback",
            "best_available_quality_fallback",
        ),
    )
    canonical["identity_review_status"] = np.select(
        [canonical["primary_row_count"].gt(1), canonical["primary_row_count"].eq(0)],
        ["review_multiple_primary_rows", "pass_fallback_non_primary_scope"],
        default="pass",
    )

    audit_rows: list[dict[str, Any]] = []
    for ticker, group in frame.groupby("ticker", sort=True):
        chosen = canonical[canonical["ticker"].eq(ticker)].iloc[0]
        audit_rows.append(
            {
                "ticker": ticker,
                "company_name": chosen.get("company_name", ""),
                "selected_subsector_code": chosen.get("subsector_code", ""),
                "selected_subsector_label": chosen.get("subsector_label", ""),
                "candidate_row_count": int(len(group)),
                "candidate_subsector_codes": " | ".join(sorted(set(group["subsector_code"]))),
                "primary_row_count": int(primary_counts.get(ticker, 0)),
                "validated_row_count": int(validated_counts.get(ticker, 0)),
                "identity_resolution_method": chosen.get("identity_resolution_method", ""),
                "identity_review_status": chosen.get("identity_review_status", ""),
            }
        )

    canonical = canonical.drop(columns=[c for c in canonical.columns if c.startswith("_")])
    return canonical.reset_index(drop=True), pd.DataFrame(audit_rows)


def build_revenue_lanes(canonical_companies: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for company in canonical_companies.to_dict("records"):
        for rank in (1, 2, 3):
            raw_name = company.get(f"source_{rank}_name", "")
            lane_name = clean_lane_name(raw_name)
            if not lane_name or lane_name.lower() in {"source 3", "not applicable"}:
                continue
            rows.append(
                {
                    "ticker": company.get("ticker", ""),
                    "company_name": company.get("company_name", ""),
                    "canonical_company_id": company.get("canonical_company_id", ""),
                    "canonical_subsector_code": company.get("canonical_subsector_code", ""),
                    "canonical_subsector_label": company.get("canonical_subsector_label", ""),
                    "lane_rank": rank,
                    "lane_name": lane_name,
                    "lane_name_raw": raw_name,
                    "lane_revenue_raw": company.get(f"source_{rank}_revenue", ""),
                    "lane_percent_raw": company.get(f"source_{rank}_percent", ""),
                    "lane_percent_source": company.get(f"source_{rank}_percent_source", ""),
                    "lane_products": company.get(f"source_{rank}_products", ""),
                    "lane_product_descriptions": company.get(f"source_{rank}_product_descriptions", ""),
                    "lane_extraction_method": company.get(f"source_{rank}_extraction_method", ""),
                    "lane_source_confidence": company.get(f"source_{rank}_confidence", ""),
                    "lane_evidence_paths": company.get(f"source_{rank}_evidence_paths", ""),
                    "annual_filing_form_type": company.get("annual_filing_form_type", ""),
                    "annual_filing_date": company.get("annual_filing_date", ""),
                    "annual_filing_source_id": company.get("annual_filing_source_id", ""),
                    "sec_cik": company.get("sec_cik", ""),
                    "manual_source_urls": company.get("manual_revenue_override_source_urls", "")
                    or company.get("manual_accuracy_source_urls", ""),
                }
            )
    return pd.DataFrame(rows)


def _token_set(value: Any) -> set[str]:
    return {token for token in normalize_text(value).split() if len(token) > 1 and token not in DOMAIN_STOPWORDS}


def _tfidf_pair_scores(product_docs: list[str], lane_docs: list[str], analyzer: str) -> np.ndarray:
    if not product_docs or not lane_docs:
        return np.zeros((len(product_docs), len(lane_docs)))
    if analyzer == "word":
        vectorizer = TfidfVectorizer(
            analyzer="word", ngram_range=(1, 2), min_df=1, sublinear_tf=True, stop_words="english"
        )
    else:
        vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1, sublinear_tf=True)
    matrix = vectorizer.fit_transform(product_docs + lane_docs)
    return cosine_similarity(matrix[: len(product_docs)], matrix[len(product_docs) :])


def map_verified_products_to_lanes(
    verified_products: pd.DataFrame,
    canonical_companies: pd.DataFrame,
    revenue_lanes: pd.DataFrame,
    coverage: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Map official product truth to revenue lanes without converting text into revenue."""
    products = verified_products.copy()
    products["ticker"] = products["ticker"].fillna("").astype(str)
    companies = canonical_companies.set_index("ticker", drop=False)
    coverage_map = (
        coverage.set_index("ticker").to_dict("index") if coverage is not None and not coverage.empty else {}
    )
    output: list[dict[str, Any]] = []

    for ticker, product_group in products.groupby("ticker", sort=True):
        company = companies.loc[ticker].to_dict() if ticker in companies.index else {}
        lane_group = revenue_lanes[revenue_lanes["ticker"].eq(ticker)].sort_values("lane_rank")
        lane_rows = lane_group.to_dict("records")
        product_rows = product_group.to_dict("records")
        product_docs = [
            " ".join(
                [
                    str(row.get("product_name", "")) + " " + str(row.get("product_name", "")),
                    str(row.get("product_family", "")),
                    str(row.get("description", "")),
                ]
            )
            for row in product_rows
        ]
        lane_docs = [
            " ".join(
                [
                    str(row.get("lane_name", "")) + " " + str(row.get("lane_name", "")),
                    str(row.get("lane_products", "")),
                    str(row.get("lane_product_descriptions", "")),
                ]
            )
            for row in lane_rows
        ]
        word_scores = _tfidf_pair_scores(product_docs, lane_docs, "word")
        char_scores = _tfidf_pair_scores(product_docs, lane_docs, "char")

        for product_index, product in enumerate(product_rows):
            explicit_name = clean_lane_name(product.get("revenue_source_name", ""))
            candidates: list[dict[str, Any]] = []
            for lane_index, lane in enumerate(lane_rows):
                product_tokens = _token_set(product_docs[product_index])
                lane_tokens = _token_set(lane_docs[lane_index])
                union = product_tokens | lane_tokens
                token_overlap = len(product_tokens & lane_tokens) / len(union) if union else 0.0
                exact_explicit = bool(explicit_name) and normalize_text(explicit_name) == normalize_text(lane["lane_name"])
                product_name = normalize_text(product.get("product_name", ""))
                lane_products = normalize_text(lane.get("lane_products", ""))
                exact_product_mention = bool(product_name) and product_name in lane_products
                score = (
                    0.50 * float(word_scores[product_index, lane_index])
                    + 0.35 * float(char_scores[product_index, lane_index])
                    + 0.15 * token_overlap
                    + (0.15 if exact_product_mention else 0.0)
                )
                if exact_explicit:
                    score = 1.0
                candidates.append(
                    {
                        **lane,
                        "word_similarity": float(word_scores[product_index, lane_index]),
                        "char_similarity": float(char_scores[product_index, lane_index]),
                        "token_overlap": token_overlap,
                        "mapping_score": min(1.0, score),
                        "mapping_method": "official_existing_revenue_source" if exact_explicit else "hybrid_tfidf_token_retrieval",
                    }
                )

            best = max(candidates, key=lambda row: row["mapping_score"], default={})
            score = float(best.get("mapping_score", 0.0))
            lane_confidence = str(best.get("lane_source_confidence", "")).lower()
            explicit = best.get("mapping_method") == "official_existing_revenue_source"
            if explicit or score >= 0.58:
                mapping_label = "high"
                automation = "auto_accepted_direct" if explicit else "auto_accepted_high_confidence"
            elif score >= 0.42 and any(term in lane_confidence for term in ("high", "medium")):
                mapping_label = "medium"
                automation = "auto_accepted_constrained"
            else:
                mapping_label = "low" if candidates else "unmapped"
                automation = "human_exception_required" if candidates else "no_revenue_lane_available"

            raw_percent = re.search(r"[-+]?\d+(?:\.\d+)?", str(best.get("lane_percent_raw", "")))
            materiality = float(raw_percent.group(0)) / 100.0 if raw_percent else {1: 0.60, 2: 0.25, 3: 0.15}.get(
                int(best.get("lane_rank", 3) or 3), 0.15
            )
            review_priority = min(1.0, (1.0 - score) * (0.4 + 0.6 * min(1.0, materiality)))
            human_review = automation == "human_exception_required" and (materiality >= 0.20 or review_priority >= 0.45)
            coverage_row = coverage_map.get(ticker, {})
            output.append(
                {
                    "verified_product_id": product.get("verified_product_id", ""),
                    "ticker": ticker,
                    "company_name": product.get("company_name", "") or company.get("company_name", ""),
                    "canonical_company_id": company.get("canonical_company_id", ""),
                    "canonical_subsector_code": company.get("canonical_subsector_code", ""),
                    "canonical_subsector_label": company.get("canonical_subsector_label", ""),
                    "product_name": product.get("product_name", ""),
                    "product_family": product.get("product_family", ""),
                    "entity_type": product.get("entity_type", ""),
                    "product_description": product.get("description", ""),
                    "product_source_url": product.get("source_url", ""),
                    "product_evidence_quote": product.get("evidence_quote", ""),
                    "product_truth_score": product.get("truth_score", ""),
                    "product_verification_status": product.get("llm_verification_status", "")
                    or product.get("verification_status", ""),
                    "product_llm_confidence": product.get("llm_confidence", ""),
                    "product_coverage_status": coverage_row.get("coverage_status", "unknown"),
                    "company_verified_product_count": coverage_row.get("verified_specific_product_count", ""),
                    "mapped_revenue_lane_rank": best.get("lane_rank", ""),
                    "mapped_revenue_lane_name": best.get("lane_name", ""),
                    "lane_revenue_raw": best.get("lane_revenue_raw", ""),
                    "lane_percent_raw": best.get("lane_percent_raw", ""),
                    "lane_extraction_method": best.get("lane_extraction_method", ""),
                    "lane_source_confidence": best.get("lane_source_confidence", ""),
                    "lane_evidence_paths": best.get("lane_evidence_paths", ""),
                    "word_similarity": round(float(best.get("word_similarity", 0.0)), 6),
                    "char_similarity": round(float(best.get("char_similarity", 0.0)), 6),
                    "token_overlap": round(float(best.get("token_overlap", 0.0)), 6),
                    "mapping_score": round(score, 6),
                    "mapping_method": best.get("mapping_method", "no_candidate_lane"),
                    "mapping_confidence_label": mapping_label,
                    "automation_decision": automation,
                    "human_review_required": "yes" if human_review else "no",
                    "review_priority_score": round(review_priority, 6),
                    "review_reason": (
                        "High-materiality product-to-revenue-lane mapping is below the auto-accept threshold."
                        if human_review
                        else "Machine decision is within the configured accuracy guardrails."
                    ),
                }
            )
    return pd.DataFrame(output)


def enumerate_coherent_subsets(lanes: list[dict[str, Any]], total_revenue: float) -> list[dict[str, Any]]:
    """Expose candidate anchor subsets for diagnostics and deterministic tests."""
    candidates: list[dict[str, Any]] = []
    for size in range(1, min(3, len(lanes)) + 1):
        for subset in itertools.combinations(lanes, size):
            amount = sum(float(row["lane_revenue_amount"]) for row in subset)
            candidates.append(
                {
                    "lane_ranks": tuple(int(row["lane_rank"]) for row in subset),
                    "amount": amount,
                    "coverage": amount / total_revenue if total_revenue else 0.0,
                }
            )
    return candidates
