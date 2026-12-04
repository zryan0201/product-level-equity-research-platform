"""Validate the links between company, product, source, and comparison records."""

from urllib.parse import urlsplit

from scripts.public_company_filters import is_current_public_company


def index_records(records, key):
    index = {}
    for record in records:
        value = record.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Missing or invalid {key}: {value!r}")
        if value in index:
            raise ValueError(f"Duplicate {key}: {value}")
        index[value] = record
    return index


def validate_source_links(record, source_index, label, *, required=False):
    source_ids = record.get("sources", [])
    if required and not source_ids:
        raise ValueError(f"{label} has no sources")
    for source_id in source_ids:
        if not isinstance(source_id, str) or source_id not in source_index:
            raise ValueError(f"{label} references unknown source: {source_id}")


def validate_research_links(anchor, peers, comparisons, anchor_sources, peer_sources):
    """Check provenance and ownership before publishing a research payload."""
    anchor_source_index = index_records(anchor_sources, "source_id")
    peer_source_index = index_records(peer_sources, "source_id")
    for source_id, source in index_records([*anchor_sources, *peer_sources], "source_id").items():
        url = urlsplit(source.get("url", ""))
        if url.scheme not in {"http", "https"} or not url.hostname:
            raise ValueError(f"Source {source_id} has no usable URL")

    segments = index_records(anchor["segments"], "segment_id")
    products = index_records(anchor["products"], "product_id")
    validate_source_links(anchor, anchor_source_index, anchor["company_id"])
    for product_id, product in products.items():
        if product["segment_id"] not in segments:
            raise ValueError(f"{product_id} references unknown segment: {product['segment_id']}")
        validate_source_links(product, anchor_source_index, product_id, required=True)
    for segment_id, segment in segments.items():
        validate_source_links(segment, anchor_source_index, segment_id)

    index_records([peer["peer_company"] for peer in peers], "company_id")
    peer_products = {}
    for peer in peers:
        company = peer["peer_company"]
        company_id = company["company_id"]
        validate_source_links(company, peer_source_index, company_id)
        peer_products[company_id] = index_records(peer["products"], "product_id")
        for product_id, product in peer_products[company_id].items():
            validate_source_links(product, peer_source_index, product_id, required=True)
    peer_companies = {peer["peer_company"]["company_id"]: peer["peer_company"] for peer in peers}

    seen_pairs = set()
    for comparison_id, comparison in index_records(comparisons, "comparison_id").items():
        anchor_product = products.get(comparison["anchor_product_id"])
        peer_company_id = comparison["peer_company_id"]
        peer_company = peer_companies.get(peer_company_id)
        peer_product = peer_products.get(peer_company_id, {}).get(comparison["peer_product_id"])
        if comparison["anchor_company_id"] != anchor["company_id"] or not anchor_product:
            raise ValueError(f"{comparison_id} references an unknown anchor product or company")
        if not peer_product or not peer_company or not is_current_public_company(peer_company):
            raise ValueError(f"{comparison_id} references an ineligible peer or a product it does not own")
        pair = (anchor_product["product_id"], peer_company_id, peer_product["product_id"])
        if pair in seen_pairs:
            raise ValueError(f"Duplicate comparison pair: {pair}")
        seen_pairs.add(pair)

        evidence_ids = {evidence["source_id"] for evidence in comparison["evidence"]}
        anchor_ids = set(anchor_product["sources"])
        peer_ids = set(peer_product["sources"])
        if not (evidence_ids <= anchor_ids | peer_ids and evidence_ids & anchor_ids and evidence_ids & peer_ids):
            raise ValueError(f"{comparison_id} must cite sources attached to both compared products")
        if any(
            (anchor_source_index.get(source_id) or peer_source_index[source_id]).get("fetch_status") == "unavailable"
            for source_id in evidence_ids
        ):
            raise ValueError(f"{comparison_id} cites an unavailable source")
