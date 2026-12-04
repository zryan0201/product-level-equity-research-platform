from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from .revenue_intelligence_v2 import deduplicate_company_quarter_panel


MODEL_NAMES = ("seasonal_naive", "robust_linear_trend", "median_yoy_growth", "conservative_blend")


def _forecast_values(history: list[float], model: str, horizon: int) -> list[float]:
    values = [max(0.0, float(value)) for value in history]
    if not values:
        return []
    if model == "robust_linear_trend":
        x = np.arange(len(values), dtype=float)
        y = np.asarray(values, dtype=float)
        if len(y) >= 8:
            low, high = np.quantile(y, [0.05, 0.95])
            y = np.clip(y, low, high)
        slope, intercept = np.polyfit(x, y, 1) if len(y) >= 2 else (0.0, y[-1])
        return [max(0.0, float(intercept + slope * (len(values) + step))) for step in range(horizon)]

    if len(values) >= 8:
        denominators = np.asarray(values[:-4], dtype=float)
        numerators = np.asarray(values[4:], dtype=float)
        valid = denominators > 0
        growth = np.median(numerators[valid] / denominators[valid] - 1.0) if valid.any() else 0.0
    else:
        growth = 0.0
    growth = float(np.clip(growth, -0.60, 1.50))

    forecasts: list[float] = []
    recursive = values.copy()
    for _ in range(horizon):
        seasonal = recursive[-4] if len(recursive) >= 4 else recursive[-1]
        yoy = seasonal * (1.0 + growth)
        if model == "seasonal_naive":
            prediction = seasonal
        elif model == "median_yoy_growth":
            prediction = yoy
        elif model == "conservative_blend":
            trend = _forecast_values(recursive, "robust_linear_trend", 1)[0]
            prediction = 0.45 * seasonal + 0.35 * yoy + 0.20 * trend
        else:
            raise ValueError(f"Unknown forecast model: {model}")
        recursive.append(max(0.0, float(prediction)))
        forecasts.append(recursive[-1])
    return forecasts


def _metrics(actual: list[float], predicted: list[float]) -> dict[str, float]:
    actual_array = np.asarray(actual, dtype=float)
    predicted_array = np.asarray(predicted, dtype=float)
    errors = predicted_array - actual_array
    absolute = np.abs(errors)
    denominator = float(np.abs(actual_array).sum())
    wape = float(absolute.sum() / denominator) if denominator > 0 else float("inf")
    smape_denominator = np.abs(actual_array) + np.abs(predicted_array)
    smape_parts = np.divide(2.0 * absolute, smape_denominator, out=np.zeros_like(absolute), where=smape_denominator > 0)
    residual_q90 = float(np.quantile(absolute, 0.90)) if len(absolute) else float("nan")
    return {
        "mae": float(absolute.mean()) if len(absolute) else float("nan"),
        "wape": wape,
        "smape": float(smape_parts.mean()) if len(smape_parts) else float("nan"),
        "residual_q90": residual_q90,
        "empirical_interval_coverage": float((absolute <= residual_q90).mean()) if len(absolute) else float("nan"),
    }


def rolling_origin_backtest(values: list[float], min_train: int = 8) -> tuple[pd.DataFrame, str]:
    rows: list[dict[str, Any]] = []
    for model in MODEL_NAMES:
        actual: list[float] = []
        predicted: list[float] = []
        start = max(min_train, len(values) - 8)
        for origin in range(start, len(values)):
            history = values[:origin]
            if len(history) < min_train:
                continue
            prediction = _forecast_values(history, model, 1)[0]
            actual.append(float(values[origin]))
            predicted.append(float(prediction))
        metrics = _metrics(actual, predicted)
        rows.append(
            {
                "model": model,
                "backtest_observations": len(actual),
                **metrics,
            }
        )
    frame = pd.DataFrame(rows)
    eligible = frame[frame["backtest_observations"].ge(4) & np.isfinite(frame["wape"])]
    if eligible.empty:
        return frame, ""
    selected = eligible.sort_values(["wape", "smape", "mae", "model"], kind="stable").iloc[0]["model"]
    return frame, str(selected)


def build_company_revenue_forecasts(
    quarterly_total: pd.DataFrame,
    *,
    forecast_horizon: int = 4,
    min_numeric_quarters: int = 12,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    panel, duplicate_conflicts = deduplicate_company_quarter_panel(quarterly_total)
    panel = panel.sort_values(["ticker", "period_end"], kind="stable")
    forecasts: list[dict[str, Any]] = []
    metric_rows: list[dict[str, Any]] = []
    eligibility_rows: list[dict[str, Any]] = []

    for ticker, group in panel.groupby("ticker", sort=True):
        group = group[group["period_end"].notna()].sort_values("period_end")
        numeric = group[group["total_value"].notna()].copy()
        latest_period = group["period_end"].max() if not group.empty else pd.NaT
        latest_numeric_period = numeric["period_end"].max() if not numeric.empty else pd.NaT
        reasons: list[str] = []
        if len(numeric) < min_numeric_quarters:
            reasons.append("fewer_than_minimum_numeric_quarters")
        if pd.isna(latest_period) or pd.isna(latest_numeric_period) or latest_period != latest_numeric_period:
            reasons.append("latest_continuous_quarter_is_missing")
        if numeric.get("duplicate_value_conflict", "").eq("yes").any():
            reasons.append("duplicate_company_quarter_value_conflict")
        source_backed_count = int(numeric.get("panel_value_status", "").eq("source_backed").sum())
        imputed_count = int(numeric.get("panel_value_status", "").eq("imputed").sum())
        fallback_count = int(numeric.get("strict_source_rank", "").eq("D_third_party_fallback").sum())
        if source_backed_count < 8:
            reasons.append("fewer_than_8_source_backed_quarters")
        if fallback_count > 8:
            reasons.append("more_than_8_third_party_fallback_quarters")
        last_values = numeric.tail(min_numeric_quarters)
        if len(last_values) >= 2:
            gaps = last_values["period_end"].diff().dropna().dt.days
            if not gaps.between(65, 125).all():
                reasons.append("training_window_not_contiguous")

        eligible = not reasons
        eligibility_rows.append(
            {
                "ticker": ticker,
                "company_name": numeric.iloc[-1].get("company_name", "") if not numeric.empty else "",
                "numeric_quarter_count": len(numeric),
                "source_backed_quarter_count": source_backed_count,
                "imputed_quarter_count": imputed_count,
                "third_party_fallback_quarter_count": fallback_count,
                "latest_period_end": latest_period.date().isoformat() if pd.notna(latest_period) else "",
                "forecast_eligible": "yes" if eligible else "no",
                "forecast_ineligibility_reasons": " | ".join(reasons),
            }
        )
        if not eligible:
            continue

        values = [float(value) for value in numeric["total_value"].tolist()]
        backtest, selected = rolling_origin_backtest(values)
        if not selected:
            eligibility_rows[-1]["forecast_eligible"] = "no"
            eligibility_rows[-1]["forecast_ineligibility_reasons"] = "insufficient_backtest_observations"
            continue
        selected_metrics = backtest[backtest["model"].eq(selected)].iloc[0]
        for row in backtest.to_dict("records"):
            metric_rows.append(
                {
                    "ticker": ticker,
                    "company_name": numeric.iloc[-1].get("company_name", ""),
                    "model": row["model"],
                    "selected_model": "yes" if row["model"] == selected else "no",
                    "backtest_observations": row["backtest_observations"],
                    "mae": row["mae"],
                    "wape": row["wape"],
                    "smape": row["smape"],
                    "residual_q90": row["residual_q90"],
                    "empirical_interval_coverage": row["empirical_interval_coverage"],
                }
            )

        if float(selected_metrics["wape"]) > 0.50 or float(selected_metrics["smape"]) > 0.50:
            eligibility_rows[-1]["forecast_eligible"] = "no"
            eligibility_rows[-1]["forecast_ineligibility_reasons"] = "selected_model_backtest_wape_or_smape_above_0.50"
            continue

        predictions = _forecast_values(values, selected, forecast_horizon)
        interval = max(float(selected_metrics["residual_q90"]), 0.10 * max(values[-1], 1.0))
        date_deltas = numeric["period_end"].diff().dropna().dt.days.tail(8)
        step_days = int(round(float(date_deltas.median()))) if not date_deltas.empty else 91
        last_date = numeric.iloc[-1]["period_end"]
        source_quality = "high" if fallback_count == 0 and imputed_count <= 1 else "medium" if fallback_count <= 2 else "low"
        for horizon, prediction in enumerate(predictions, start=1):
            forecasts.append(
                {
                    "ticker": ticker,
                    "company_name": numeric.iloc[-1].get("company_name", ""),
                    "forecast_horizon_quarters": horizon,
                    "forecast_period_end": (last_date + pd.Timedelta(days=step_days * horizon)).date().isoformat(),
                    "training_period_end": last_date.date().isoformat(),
                    "currency": "USD",
                    "forecast_revenue_low": max(0.0, prediction - interval * math.sqrt(horizon)),
                    "forecast_revenue_mid": prediction,
                    "forecast_revenue_high": prediction + interval * math.sqrt(horizon),
                    "selected_model": selected,
                    "backtest_wape": float(selected_metrics["wape"]),
                    "backtest_smape": float(selected_metrics["smape"]),
                    "backtest_mae": float(selected_metrics["mae"]),
                    "interval_method": "rolling_origin_absolute_error_q90_scaled_by_sqrt_horizon",
                    "training_quarter_count": len(values),
                    "source_quality": source_quality,
                    "direct_or_estimated": "forecast",
                    "data_leakage_guard": "forecast_period_strictly_after_training_period",
                }
            )
    return pd.DataFrame(forecasts), pd.DataFrame(metric_rows), pd.DataFrame(eligibility_rows)


def build_product_revenue_forecasts(
    product_estimates: pd.DataFrame,
    company_forecasts: pd.DataFrame,
) -> pd.DataFrame:
    if product_estimates.empty or company_forecasts.empty:
        return pd.DataFrame()
    numeric = product_estimates.copy()
    for column in (
        "company_total_revenue",
        "estimated_product_revenue_low",
        "estimated_product_revenue_mid",
        "estimated_product_revenue_high",
    ):
        numeric[column] = pd.to_numeric(numeric[column], errors="coerce")
    numeric = numeric[numeric["estimated_product_revenue_mid"].notna() & numeric["company_total_revenue"].gt(0)]
    rows: list[dict[str, Any]] = []
    forecasts_by_ticker = {ticker: group for ticker, group in company_forecasts.groupby("ticker", sort=True)}
    for estimate in numeric.to_dict("records"):
        company_rows = forecasts_by_ticker.get(str(estimate.get("ticker", "")))
        if company_rows is None:
            continue
        total = float(estimate["company_total_revenue"])
        share_mid = max(0.0, min(1.0, float(estimate["estimated_product_revenue_mid"]) / total))
        share_low = max(0.0, min(1.0, float(estimate["estimated_product_revenue_low"]) / total))
        share_high = max(0.0, min(1.0, float(estimate["estimated_product_revenue_high"]) / total))
        for company_forecast in company_rows.to_dict("records"):
            low = float(company_forecast["forecast_revenue_low"]) * share_low
            mid = float(company_forecast["forecast_revenue_mid"]) * share_mid
            high = min(float(company_forecast["forecast_revenue_high"]), float(company_forecast["forecast_revenue_high"]) * share_high)
            base_confidence = float(estimate.get("confidence_score") or 0.0)
            forecast_confidence = max(0.10, base_confidence - 0.15)
            rows.append(
                {
                    "forecast_id": f"{estimate.get('estimate_id', '')}:Q+{company_forecast['forecast_horizon_quarters']}",
                    "estimate_id": estimate.get("estimate_id", ""),
                    "verified_product_id": estimate.get("verified_product_id", ""),
                    "ticker": estimate.get("ticker", ""),
                    "company_name": estimate.get("company_name", ""),
                    "canonical_subsector_code": estimate.get("canonical_subsector_code", ""),
                    "canonical_subsector_label": estimate.get("canonical_subsector_label", ""),
                    "mapped_revenue_lane_rank": estimate.get("mapped_revenue_lane_rank", ""),
                    "mapped_revenue_lane_name": estimate.get("mapped_revenue_lane_name", ""),
                    "product_name": estimate.get("product_name", ""),
                    "product_family": estimate.get("product_family", ""),
                    "row_type": estimate.get("row_type", ""),
                    "forecast_horizon_quarters": company_forecast["forecast_horizon_quarters"],
                    "forecast_period_end": company_forecast["forecast_period_end"],
                    "training_period_end": company_forecast["training_period_end"],
                    "currency": "USD",
                    "forecast_product_revenue_low": low,
                    "forecast_product_revenue_mid": mid,
                    "forecast_product_revenue_high": max(mid, high),
                    "forecast_product_share_low": share_low,
                    "forecast_product_share_mid": share_mid,
                    "forecast_product_share_high": share_high,
                    "method": "company_revenue_forecast_x_constrained_product_share",
                    "selected_company_model": company_forecast["selected_model"],
                    "company_backtest_wape": company_forecast["backtest_wape"],
                    "confidence_score": round(forecast_confidence, 4),
                    "confidence_label": "medium" if forecast_confidence >= 0.60 else "low" if forecast_confidence >= 0.40 else "needs_more_research",
                    "direct_or_estimated": "forecast_estimate",
                    "important_limitation": "Product share is a constrained estimate, not a separately reported quarterly product series.",
                    "data_leakage_guard": company_forecast["data_leakage_guard"],
                }
            )
    return pd.DataFrame(rows)
