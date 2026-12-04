"""Industry profile definitions and routing helpers for company extraction."""

from __future__ import annotations

from typing import Any

FINTECH_BROKERAGE_TRIGGER_TERMS = {
    "active trader",
    "broker-dealer",
    "brokerage",
    "cash sweep",
    "clearing broker-dealer",
    "custody",
    "equities trading",
    "futures commission merchant",
    "gold subscription",
    "margin interest",
    "options trading",
    "payment for order flow",
    "pfof",
    "registered investment adviser",
    "retail brokerage",
    "securities lending",
    "self-directed investing",
}

NETWORKING_TELECOM_TRIGGER_TERMS = {
    "coherent optics",
    "coherent routing",
    "communications service providers",
    "datacenter interconnect",
    "network control",
    "network operators",
    "open optical networking",
    "optical networking",
    "packet-optical",
    "photonic layer",
    "routing and switching",
    "service lifecycle management",
    "service providers",
    "submarine networks",
    "transport network",
}

PROFILE_TEXT_TRIGGER_MAP = {
    "fintech_brokerage": FINTECH_BROKERAGE_TRIGGER_TERMS,
    "networking_telecom_infrastructure": NETWORKING_TELECOM_TRIGGER_TERMS,
}

PROFILE_REGISTRY = {
    "generic": {
        "profile_label": "Generic",
        "technology_keywords": {},
        "deployment_keywords": {},
        "use_case_keywords": {},
        "disabled_technology_labels": set(),
        "disabled_deployment_labels": set(),
        "disabled_use_case_labels": set(),
        "core_offering_path_hints": set(),
        "generic_product_names": set(),
        "skip_combined_tokens": set(),
        "skip_url_tokens": set(),
        "skip_host_prefixes": set(),
        "segment_keyword_rules": {},
        "family_brand_tokens": set(),
        "segment_strategy": "default",
        "support_level": "fallback",
        "official_classification_rules": [],
        "inferred_product_gate": {
            "min_candidate_score": 5,
            "min_signal_groups": 2,
            "require_description_signal": True,
            "require_path_hint": False,
            "generic_fallback_min_candidate_score": 6,
            "generic_fallback_min_signal_groups": 2,
        },
        "peer_candidate_discovery": {
            "name_keywords": set(),
            "seed_tickers": set(),
            "target_sic_codes": set(),
        },
    },
    "fintech_brokerage": {
        "profile_label": "Fintech / Brokerage",
        "technology_keywords": {
            "options trading": ["options trading", "option trades", "options contracts"],
            "equities trading": ["stock trading", "stocks and etfs", "equities", "self-directed brokerage"],
            "brokerage platform": ["brokerage", "trading platform", "retail brokerage"],
            "wealth management": ["managed portfolio", "advisor", "advisory", "robo advisor", "wealth management"],
            "subscriptions": ["subscription", "gold subscriber", "premium membership", "gold membership"],
            "credit": ["credit card", "margin", "lending", "line of credit"],
            "cash management": ["cash sweep", "cash management", "spend account", "yield"],
            "self-custody wallet": ["self-custody", "self custody", "wallet"],
            "futures and event contracts": ["futures", "event contracts", "prediction markets", "forecast contracts"],
        },
        "deployment_keywords": {
            "self-directed investors": ["self-directed", "retail investor", "individual investor", "active trader"],
            "advised investing": ["expert-managed", "managed portfolio", "advisor"],
            "consumer finance": ["cash balances", "cash sweep", "credit card", "banking cash", "spend account"],
            "crypto investors": ["crypto", "wallet", "bitcoin", "ethereum"],
            "retirement savers": ["retirement", "ira"],
        },
        "use_case_keywords": {
            "options trading": ["options", "option trades", "options contracts"],
            "equity investing": ["stocks", "etf", "equities", "investing"],
            "cash management": ["cash sweep", "yield", "cash balances", "interest rate", "spend account"],
            "managed investing": ["managed portfolio", "robo advisor", "advisor"],
            "subscription upsell": ["gold subscription", "gold subscriber", "subscription fee"],
            "prediction markets": ["prediction markets", "event contracts", "forecast contracts"],
            "crypto trading": ["crypto", "wallet", "on-ramp", "bitcoin", "ethereum"],
            "retirement saving": ["retirement", "ira"],
        },
        "disabled_technology_labels": set(),
        "disabled_deployment_labels": set(),
        "disabled_use_case_labels": set(),
        "core_offering_path_hints": {
            "banking",
            "creditcard",
            "custodial",
            "futures",
            "gold",
            "invest",
            "legend",
            "margin",
            "on-ramp",
            "options",
            "predict",
            "retirement",
            "spend",
            "strategies",
            "trading",
            "wallet",
        },
        "generic_product_names": {
            "get started",
            "go home",
            "home",
            "investor index",
            "open account",
        },
        "skip_combined_tokens": {
            "customer story",
            "explore robinhood social",
            "get started",
            "learn",
            "open account",
            "partner with us",
            "review our products",
            "snacks",
        },
        "skip_url_tokens": {
            "/learn/",
            "/library/",
            "/news/",
            "/partner",
            "/signup",
            "applink.",
            "utm_",
        },
        "skip_host_prefixes": {
            "https://applink.",
            "https://go.",
        },
        "segment_keyword_rules": {
            "Transaction-Based Revenues": [
                "crypto",
                "equities",
                "legend",
                "options",
                "predict",
                "prediction",
                "trade",
                "trading",
                "wallet",
            ],
            "Net Interest Revenues": [
                "cash",
                "cash balances",
                "cash sweep",
                "credit card",
                "gold card",
                "interest",
                "margin",
                "platinum card",
                "yield",
            ],
            "Other Revenues": [
                "advisor",
                "advisory",
                "gold",
                "gold subscription",
                "managed portfolio",
                "proxy",
                "retirement",
                "subscription",
            ],
        },
        "family_brand_tokens": {"robinhood"},
        "segment_strategy": "fintech_brokerage",
        "support_level": "full",
        "official_classification_rules": [
            {
                "rule_name": "sec_sic_security_brokers",
                "standard_name": "SEC_SIC",
                "code_prefixes": {"6211", "6200", "6199"},
                "label_keywords": {
                    "broker",
                    "broker-dealer",
                    "capital markets",
                    "dealer",
                    "financial",
                    "investment",
                    "securities",
                },
            },
            {
                "rule_name": "naics_securities_and_brokerage",
                "standard_name": "NAICS",
                "code_prefixes": {"5231", "5239"},
                "label_keywords": {
                    "brokerage",
                    "financial investment",
                    "securities",
                },
            },
            {
                "rule_name": "gics_capital_markets",
                "standard_name": "GICS",
                "code_prefixes": {"402030", "402020"},
                "label_keywords": {
                    "capital markets",
                    "consumer finance",
                    "financial exchanges",
                },
            },
        ],
        "inferred_product_gate": {
            "min_candidate_score": 3,
            "min_signal_groups": 1,
            "require_description_signal": False,
            "require_path_hint": False,
            "generic_fallback_min_candidate_score": 5,
            "generic_fallback_min_signal_groups": 2,
        },
        "peer_candidate_discovery": {
            "name_keywords": {
                "brokerage",
                "financial",
                "markets",
                "securities",
                "trading",
            },
            "seed_tickers": set(),
            "target_sic_codes": {"6211", "6200", "6199"},
        },
    },
    "networking_telecom_infrastructure": {
        "profile_label": "Networking / Telecom Infrastructure",
        "technology_keywords": {
            "packet optical": ["packet-optical", "packet optical", "packet-optical transport"],
            "coherent routing": ["coherent routing", "coherent-router", "coherent route"],
            "routing and switching": ["routing and switching", "router", "routers", "switching", "ethernet switching"],
            "service lifecycle management": [
                "service lifecycle management",
                "lifecycle management",
                "service orchestration",
            ],
            "network assurance": ["network assurance", "assurance", "observability"],
            "network planning": ["network planning", "planning", "multi-layer planning"],
            "open optical networking": ["open optical", "open networking", "open line system"],
            "network fabric": ["fabric", "network fabric"],
            "optical systems": ["dwdm", "optical transport", "optical networking", "wavelength"],
            "professional services": ["professional services", "network services", "consulting", "support services"],
        },
        "deployment_keywords": {
            "cloud and ai networking": ["ai networking", "ai workloads", "cloud and ai", "webscale ai"],
            "communications networks": ["network operators", "communications network", "communications service provider"],
            "edge and metro": ["edge", "metro", "metro networks"],
            "core transport": ["core network", "backbone", "transport network"],
            "submarine connectivity": ["submarine", "subsea"],
            "data center fabrics": ["data center", "datacenter", "spine", "leaf", "fabric"],
            "enterprise campus": ["campus", "branch", "enterprise access"],
        },
        "use_case_keywords": {
            "high-capacity optical transport": ["high-capacity optical", "capacity expansion", "high-speed transport"],
            "coherent routing": ["coherent routing", "wan traffic", "wide area routing"],
            "network control and assurance": ["network control", "assurance", "operations software"],
            "service lifecycle automation": ["service lifecycle", "service activation", "automation"],
            "network transformation": ["network transformation", "modernize", "optimize", "transform"],
            "fabric simplification": ["fabric", "simplify operations", "single point of management"],
        },
        "disabled_technology_labels": {
            "brokerage",
            "cash management",
            "crypto",
            "payments",
            "retirement",
        },
        "disabled_deployment_labels": {
            "consumer finance",
            "mobile app",
            "retail investors",
        },
        "disabled_use_case_labels": {
            "cash yield",
            "crypto trading",
            "payments",
            "retirement saving",
            "self-directed investing",
        },
        "core_offering_path_hints": {
            "assurance",
            "automation",
            "coherent",
            "fabric",
            "navigator",
            "optical",
            "orchestration",
            "packet-optical",
            "routing",
            "router",
            "services",
            "transport",
            "waveserver",
            "wavelogic",
            "waverouter",
        },
        "generic_product_names": {
            "customer support",
            "resource center",
            "support portal",
        },
        "skip_combined_tokens": {
            "case study",
            "customer story",
            "documentation",
            "resource center",
            "support portal",
            "training course",
        },
        "skip_url_tokens": {
            "/blog/",
            "/customer-stories/",
            "/events/",
            "/news/",
            "/press-release",
            "/resources",
            "/support",
            "/webinars/",
        },
        "skip_host_prefixes": set(),
        "segment_keyword_rules": {
            "Networking Platforms": [
                "coherent",
                "optical",
                "packet-optical",
                "photonic",
                "router",
                "routing",
                "transport",
                "wavelogic",
                "waverouter",
                "waveserver",
            ],
            "Platform Software and Services": [
                "assurance",
                "multi-layer",
                "navigator",
                "network control",
                "operations software",
                "planning",
            ],
            "Blue Planet Automation Software and Services": [
                "automation",
                "intent-driven",
                "multi-domain",
                "orchestration",
                "oss",
                "service lifecycle",
            ],
            "Automation Software and Services": [
                "automation",
                "multi-domain",
                "orchestration",
                "oss",
                "service lifecycle",
            ],
            "Global Services": [
                "consulting",
                "deployment",
                "optimization",
                "services",
                "support",
                "transformation",
            ],
            "Professional Services": [
                "consulting",
                "deployment",
                "optimization",
                "services",
                "support",
            ],
            "Networking": [
                "routing",
                "switching",
                "optical",
                "transport",
                "fabric",
            ],
            "Security": ["security", "zero trust", "threat"],
            "Collaboration": ["collaboration", "voice", "meeting"],
            "Observability": ["observability", "monitoring", "assurance"],
            "Services": ["services", "support", "consulting"],
        },
        "family_brand_tokens": set(),
        "segment_strategy": "default",
        "support_level": "full",
        "official_classification_rules": [
            {
                "rule_name": "sec_sic_networking_telecom",
                "standard_name": "SEC_SIC",
                "code_prefixes": {
                    "3576",
                    "3661",
                    "3663",
                    "3669",
                    "3674",
                    "3827",
                    "4899",
                    "7373",
                },
                "label_keywords": {
                    "communications",
                    "network",
                    "optical",
                    "photonics",
                    "telecom",
                },
            },
            {
                "rule_name": "naics_communications_equipment",
                "standard_name": "NAICS",
                "code_prefixes": {"334210", "334220", "334290", "517"},
                "label_keywords": {
                    "communications equipment",
                    "networking",
                    "telecommunications",
                },
            },
            {
                "rule_name": "gics_comms_equipment",
                "standard_name": "GICS",
                "code_prefixes": {"452010", "452030"},
                "label_keywords": {
                    "communications equipment",
                    "electronic components",
                    "technology hardware",
                },
            },
        ],
        "inferred_product_gate": {
            "min_candidate_score": 3,
            "min_signal_groups": 1,
            "require_description_signal": False,
            "require_path_hint": False,
            "generic_fallback_min_candidate_score": 5,
            "generic_fallback_min_signal_groups": 2,
        },
        "peer_candidate_discovery": {
            "name_keywords": {
                "broadband",
                "coherent",
                "communications",
                "fiber",
                "network",
                "networks",
                "optical",
                "photonics",
                "telecom",
            },
            "seed_tickers": {
                "ADTN",
                "ANET",
                "ATEN",
                "CALX",
                "COHR",
                "COMM",
                "EXTR",
                "FFIV",
                "FN",
                "HLIT",
                "RBBN",
                "VIAV",
            },
            "target_sic_codes": {
                "3576",
                "3661",
                "3663",
                "3669",
                "3674",
                "3827",
                "4899",
                "7373",
            },
        },
    },
}


def count_profile_text_trigger_matches(
    profile_name: str,
    *,
    company_name: str,
    ten_k_text: str,
) -> int:
    """Count how many profile-specific trigger terms appear in the text blob."""
    trigger_terms = PROFILE_TEXT_TRIGGER_MAP.get(profile_name, set())
    if not trigger_terms:
        return 0
    normalized_blob = f"{company_name} {ten_k_text}".lower()
    return sum(1 for term in trigger_terms if term in normalized_blob)


def infer_profile_name_from_text(
    *,
    company_name: str,
    ten_k_text: str,
) -> str:
    """Infer the best profile from company text alone."""
    best_profile = "generic"
    best_score = 0
    for profile_name in PROFILE_TEXT_TRIGGER_MAP:
        score = count_profile_text_trigger_matches(
            profile_name,
            company_name=company_name,
            ten_k_text=ten_k_text,
        )
        if score > best_score:
            best_profile = profile_name
            best_score = score
    return best_profile if best_score > 0 else "generic"


def infer_profile_name(
    *,
    company_name: str,
    ten_k_text: str,
    bootstrap: dict[str, Any],
) -> str:
    """Infer an industry profile when one is not explicitly configured."""
    configured = str(bootstrap.get("profile", "")).strip().lower()
    if configured:
        return configured

    return infer_profile_name_from_text(
        company_name=company_name,
        ten_k_text=ten_k_text,
    )


def resolve_profile(profile_name: str | None) -> dict[str, Any]:
    """Return a registered profile or the generic fallback."""
    if not profile_name:
        return PROFILE_REGISTRY["generic"]
    return PROFILE_REGISTRY.get(profile_name, PROFILE_REGISTRY["generic"])


def profile_support_level(profile_name: str | None) -> str:
    """Return the configured support level for a profile."""
    return str(resolve_profile(profile_name).get("support_level", "fallback"))


__all__ = [
    "FINTECH_BROKERAGE_TRIGGER_TERMS",
    "NETWORKING_TELECOM_TRIGGER_TERMS",
    "PROFILE_REGISTRY",
    "PROFILE_TEXT_TRIGGER_MAP",
    "count_profile_text_trigger_matches",
    "infer_profile_name",
    "infer_profile_name_from_text",
    "profile_support_level",
    "resolve_profile",
]
