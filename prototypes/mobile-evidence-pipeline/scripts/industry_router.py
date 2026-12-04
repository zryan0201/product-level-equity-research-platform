"""Route companies into internal extraction profiles using standard classifications first."""

from __future__ import annotations

from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1]))

from scripts.company_profiles import (
    PROFILE_REGISTRY,
    count_profile_text_trigger_matches,
    infer_profile_name_from_text,
    resolve_profile,
)


def route_company_profile(
    *,
    company_name: str,
    ten_k_text: str,
    bootstrap: dict[str, Any],
    official_classifications: list[dict[str, Any]],
    requested_profile_name: str | None = None,
) -> dict[str, Any]:
    """Resolve the internal extraction profile with standard-taxonomy routing first."""
    explicit_profile = normalize_profile_name(requested_profile_name)
    bootstrap_profile = normalize_profile_name(bootstrap.get("profile"))

    if explicit_profile and explicit_profile in PROFILE_REGISTRY:
        return build_routing_decision(
            profile_name=explicit_profile,
            routing_mode="manual_override",
            confidence_label="high",
            notes=["Profile explicitly supplied to the builder and treated as a manual override."],
        )

    standard_match = find_best_standard_profile_match(official_classifications)
    if standard_match is not None:
        matched_profile = standard_match["profile_name"]
        notes = [standard_match["note"]]
        if bootstrap_profile and bootstrap_profile == matched_profile:
            notes.append("Bootstrap profile aligns with the matched standard classification.")
        elif bootstrap_profile and bootstrap_profile != matched_profile:
            return build_routing_decision(
                profile_name=bootstrap_profile,
                routing_mode="bootstrap_override",
                confidence_label="high",
                matched_standard_name=standard_match["standard_name"],
                matched_standard_code=standard_match["standard_code"],
                matched_standard_label=standard_match["standard_label"],
                matched_rule=standard_match["matched_rule"],
                notes=[
                    "Bootstrap profile overrides a conflicting standard-classification route.",
                    standard_match["note"],
                ],
            )
        return build_routing_decision(
            profile_name=matched_profile,
            routing_mode="standard_classification",
            confidence_label=standard_match["confidence_label"],
            matched_standard_name=standard_match["standard_name"],
            matched_standard_code=standard_match["standard_code"],
            matched_standard_label=standard_match["standard_label"],
            matched_rule=standard_match["matched_rule"],
            notes=notes,
        )

    if bootstrap_profile and bootstrap_profile in PROFILE_REGISTRY:
        return build_routing_decision(
            profile_name=bootstrap_profile,
            routing_mode="bootstrap_override",
            confidence_label="high",
            notes=["Bootstrap profile used because no standard-classification match was available."],
        )

    inferred_profile = infer_profile_name_from_text(
        company_name=company_name,
        ten_k_text=ten_k_text,
    )
    if inferred_profile != "generic":
        trigger_hits = count_profile_text_trigger_matches(
            inferred_profile,
            company_name=company_name,
            ten_k_text=ten_k_text,
        )
        confidence_label = "high" if trigger_hits >= 4 else "medium"
        return build_routing_decision(
            profile_name=inferred_profile,
            routing_mode="text_inference",
            confidence_label=confidence_label,
            notes=[
                f"Profile inferred from {trigger_hits} profile-specific trigger terms in company text.",
            ],
        )

    return build_routing_decision(
        profile_name="generic",
        routing_mode="generic_fallback",
        confidence_label="low",
        notes=[
            "No supported industry route matched a standard classification or strong text pattern, so the pipeline fell back to the generic profile.",
        ],
    )


def normalize_profile_name(value: Any) -> str:
    """Normalize an optional profile name."""
    return str(value or "").strip().lower()


def find_best_standard_profile_match(
    official_classifications: list[dict[str, Any]],
) -> dict[str, str] | None:
    """Return the strongest standard-taxonomy route across all registered profiles."""
    best_match = None
    best_score = -1

    for entry in official_classifications:
        standard_name = str(entry.get("standard_name", "")).strip().upper()
        if standard_name == "SIC":
            standard_name = "SEC_SIC"
        code = str(entry.get("code", "")).strip()
        label = str(entry.get("label", "")).strip()
        normalized_label = label.lower()

        for profile_name, profile in PROFILE_REGISTRY.items():
            if profile_name == "generic":
                continue
            for rule in profile.get("official_classification_rules", []):
                if standard_name != str(rule.get("standard_name", "")).strip().upper():
                    continue
                code_match = any(code.startswith(prefix) for prefix in rule.get("code_prefixes", set()))
                keyword_match = any(keyword in normalized_label for keyword in rule.get("label_keywords", set()))
                if not code_match and not keyword_match:
                    continue

                score = 0
                if code_match:
                    score += 3
                if keyword_match:
                    score += 1
                if entry.get("is_primary"):
                    score += 1

                if score <= best_score:
                    continue

                best_score = score
                best_match = {
                    "profile_name": profile_name,
                    "standard_name": str(entry.get("standard_name", "")).strip(),
                    "standard_code": code,
                    "standard_label": label,
                    "matched_rule": str(rule.get("rule_name", "")).strip(),
                    "confidence_label": "high" if code_match else "medium",
                    "note": (
                        f"Matched {entry.get('standard_name')} {code} ({label}) "
                        f"to {resolve_profile(profile_name).get('profile_label', profile_name)}."
                    ),
                }

    return best_match


def build_routing_decision(
    *,
    profile_name: str,
    routing_mode: str,
    confidence_label: str,
    matched_standard_name: str = "",
    matched_standard_code: str = "",
    matched_standard_label: str = "",
    matched_rule: str = "",
    notes: list[str] | None = None,
) -> dict[str, Any]:
    """Create a stable routing-decision payload."""
    profile = resolve_profile(profile_name)
    support_level = derive_support_level(profile_name, routing_mode)
    return {
        "profile_name": profile_name,
        "profile_label": str(profile.get("profile_label", profile_name)),
        "support_level": support_level,
        "routing_mode": routing_mode,
        "confidence_label": confidence_label,
        "matched_standard_name": matched_standard_name,
        "matched_standard_code": matched_standard_code,
        "matched_standard_label": matched_standard_label,
        "matched_rule": matched_rule,
        "notes": notes or [],
    }


def derive_support_level(profile_name: str, routing_mode: str) -> str:
    """Map profile coverage and routing certainty into a product support tier."""
    if profile_name == "generic" or routing_mode == "generic_fallback":
        return "fallback"
    if routing_mode == "text_inference":
        return "partial"
    return "full"


__all__ = [
    "route_company_profile",
]
