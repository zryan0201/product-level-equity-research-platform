"""Central path configuration for the Full Pipeline project."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
OUTPUT_DIR = PROCESSED_DIR / "outputs"
BOOTSTRAP_DIR = DATA_DIR / "bootstrap"

CIENA_RAW_DIR = RAW_DIR / "ciena"
CIENA_FETCH_CACHE_DIR = CIENA_RAW_DIR / "fetched"
PEERS_RAW_DIR = RAW_DIR / "peers"
PEER_FETCH_CACHE_DIR = PEERS_RAW_DIR / "fetched"
DISCOVERY_RAW_DIR = RAW_DIR / "discovery"
DISCOVERY_CACHE_DIR = DISCOVERY_RAW_DIR / "crawler"
SEC_CACHE_DIR = DISCOVERY_RAW_DIR / "sec"
COMPANIES_RAW_DIR = RAW_DIR / "companies"

CIENA_PROCESSED_DIR = PROCESSED_DIR / "ciena"
PEERS_PROCESSED_DIR = PROCESSED_DIR / "peers"
DISCOVERY_PROCESSED_DIR = PROCESSED_DIR / "discovery"
COMPANIES_PROCESSED_DIR = PROCESSED_DIR / "companies"

CIENA_SOURCE_INVENTORY_PATH = CIENA_PROCESSED_DIR / "source_inventory.json"
CIENA_MASTER_PATH = CIENA_PROCESSED_DIR / "ciena_master.json"
CIENA_COMPANY_PROFILE_PATH = CIENA_PROCESSED_DIR / "company_profile.json"
CIENA_CLASSIFICATION_PATH = CIENA_PROCESSED_DIR / "classification.json"
CIENA_ROUTING_PATH = CIENA_PROCESSED_DIR / "routing_decision.json"
CIENA_SEGMENTS_PATH = CIENA_PROCESSED_DIR / "segments.json"
CIENA_PRODUCTS_PATH = CIENA_PROCESSED_DIR / "products.json"
CIENA_SOURCES_PATH = CIENA_PROCESSED_DIR / "sources.json"
PEER_SEED_REGISTRY_PATH = PEERS_PROCESSED_DIR / "peer_seed_registry.json"
PEER_SOURCE_INVENTORY_PATH = PEERS_PROCESSED_DIR / "peer_source_inventory.json"
PEER_PUBLIC_COMPANY_AUDIT_PATH = PEERS_PROCESSED_DIR / "public_company_audit.json"
PEER_CANDIDATE_SUGGESTIONS_PATH = PEERS_PROCESSED_DIR / "peer_candidate_suggestions.json"

COMPARISONS_PATH = PROCESSED_DIR / "verified_comparisons.json"
PEER_RECORDS_PATH = PROCESSED_DIR / "peer_records.json"
PIPELINE_PATH = PROCESSED_DIR / "ciena_complete_review_pipeline.json"
APP_PAYLOAD_PATH = PROCESSED_DIR / "app_dashboard_payload.json"
MOBILE_AGENT_STATE_PATH = PROCESSED_DIR / "mobile_agent_app_state.json"
MOBILE_API_DIR = PROCESSED_DIR / "mobile_api"
MOBILE_JOBS_STORE_PATH = MOBILE_API_DIR / "mobile_jobs_store.json"
FLUTTER_APP_DIR = BASE_DIR / "flutter_app"
FLUTTER_ASSET_DATA_DIR = FLUTTER_APP_DIR / "assets" / "data"


def company_raw_dir(company_id: str) -> Path:
    """Return the raw-data directory for a generic company build."""
    return COMPANIES_RAW_DIR / company_id


def company_fetch_cache_dir(company_id: str) -> Path:
    """Return the fetched-source cache directory for a generic company build."""
    return company_raw_dir(company_id) / "fetched"


def company_processed_dir(company_id: str) -> Path:
    """Return the processed-data directory for a generic company build."""
    return COMPANIES_PROCESSED_DIR / company_id


def company_source_inventory_path(company_id: str) -> Path:
    return company_processed_dir(company_id) / "source_inventory.json"


def reusable_company_inventory(company_id: str) -> Path | None:
    seed = BOOTSTRAP_DIR / f"{company_id}_source_inventory.json"
    cached = company_source_inventory_path(company_id)
    return next((path for path in (cached, seed) if path.is_file()), None)


def company_discovery_report_path(company_id: str) -> Path:
    return company_processed_dir(company_id) / "source_discovery_report.json"


def company_master_path(company_id: str) -> Path:
    return company_processed_dir(company_id) / f"{company_id}_master.json"


def company_profile_path(company_id: str) -> Path:
    return company_processed_dir(company_id) / "company_profile.json"


def company_classification_path(company_id: str) -> Path:
    return company_processed_dir(company_id) / "classification.json"


def company_routing_path(company_id: str) -> Path:
    return company_processed_dir(company_id) / "routing_decision.json"


def company_segments_path(company_id: str) -> Path:
    return company_processed_dir(company_id) / "segments.json"


def company_products_path(company_id: str) -> Path:
    return company_processed_dir(company_id) / "products.json"


def company_sources_path(company_id: str) -> Path:
    return company_processed_dir(company_id) / "sources.json"

__all__ = [
    "BASE_DIR",
    "BOOTSTRAP_DIR",
    "APP_PAYLOAD_PATH",
    "CIENA_CLASSIFICATION_PATH",
    "CIENA_COMPANY_PROFILE_PATH",
    "CIENA_FETCH_CACHE_DIR",
    "CIENA_MASTER_PATH",
    "CIENA_PRODUCTS_PATH",
    "CIENA_PROCESSED_DIR",
    "CIENA_RAW_DIR",
    "CIENA_ROUTING_PATH",
    "CIENA_SEGMENTS_PATH",
    "CIENA_SOURCE_INVENTORY_PATH",
    "CIENA_SOURCES_PATH",
    "COMPARISONS_PATH",
    "COMPANIES_PROCESSED_DIR",
    "COMPANIES_RAW_DIR",
    "company_classification_path",
    "company_discovery_report_path",
    "company_fetch_cache_dir",
    "company_master_path",
    "company_processed_dir",
    "company_products_path",
    "company_profile_path",
    "company_raw_dir",
    "company_routing_path",
    "company_segments_path",
    "company_source_inventory_path",
    "company_sources_path",
    "DATA_DIR",
    "FLUTTER_APP_DIR",
    "FLUTTER_ASSET_DATA_DIR",
    "DISCOVERY_CACHE_DIR",
    "DISCOVERY_PROCESSED_DIR",
    "DISCOVERY_RAW_DIR",
    "MOBILE_API_DIR",
    "MOBILE_AGENT_STATE_PATH",
    "MOBILE_JOBS_STORE_PATH",
    "OUTPUT_DIR",
    "PEER_CANDIDATE_SUGGESTIONS_PATH",
    "PEER_FETCH_CACHE_DIR",
    "PEER_PUBLIC_COMPANY_AUDIT_PATH",
    "PEER_RECORDS_PATH",
    "PEER_SEED_REGISTRY_PATH",
    "PEER_SOURCE_INVENTORY_PATH",
    "PEERS_PROCESSED_DIR",
    "PEERS_RAW_DIR",
    "PIPELINE_PATH",
    "PROCESSED_DIR",
    "RAW_DIR",
    "SEC_CACHE_DIR",
]
