"""Read-only comparison union. Preserve judgments; never infer revenue or review status."""
from collections import Counter
import hashlib
import json

from fastapi import HTTPException

from app import offering_store


def require_comparison_policy():
    """Do not fall back to unquarantined legacy data when policy cannot be read."""
    try:
        profiles, release = offering_store.snapshot()
        if not release:
            raise ValueError("Missing comparison serving policy")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise HTTPException(
            503, "Comparison policy unavailable; legacy status cannot be safely resolved",
        ) from exc
    return profiles, release


def normalized(value):
    return " ".join((value or "").casefold().split())


def build_library(db, ticker, profile, information, releases, unavailable):
    from app.offering_store import quarantine_legacy

    known = {r["ticker"] for r in db.execute("SELECT ticker FROM companies")}
    quarantined = quarantine_legacy(profile)
    offerings = (profile or {}).get("offerings", []) + (information or {}).get("offerings", [])
    aliases = {}
    for o in offerings:
        for name in [o["name"], *o.get("aliases", [])]:
            aliases.setdefault(normalized(name), set()).add(o["id"])

    records = []

    def add(*, key, origin, level, anchor, peer_ticker, peer_company, peer_product,
            review, tier, note, raw, sources=None, offering_ids=None, difference=""):
        held = origin == "legacy" and quarantined
        rejected = "reject" in normalized(tier)
        ambiguous = "review" in normalized(tier) or "general review" in normalized(anchor + " " + (peer_product or ""))
        status = "quarantined" if held else "rejected_or_review" if rejected or ambiguous else review
        records.append({
            "id": key, "origin": origin, "level": level, "anchor": anchor,
            "peer_ticker": peer_ticker, "peer_company": peer_company or peer_ticker or "Unknown company",
            "peer_in_universe": peer_ticker in known, "peer_product": peer_product,
            "offering_ids": sorted(offering_ids if offering_ids is not None else aliases.get(normalized(anchor), [])),
            "status": status, "recorded_review": review, "tier": tier or "unclassified",
            "note": note or "No relationship explanation stored.", "difference": difference,
            "score": raw.get("score"), "confidence": raw.get("confidence"),
            "sources": sources or [], "provenance": raw,
            "restriction": "Legacy relationship quarantined by the company serving policy; not individually disproven." if held else
                "Rejected or flagged for review in the legacy record; not an accepted peer." if rejected or ambiguous else
                "Historical judgment; supporting review evidence is not attached to this record." if review == "legacy_human_review" else
                "An existing pipeline claim, not independently validated product substitution." if origin == "legacy" else
                "Identity evidence alone does not establish competition." if review == "identity_candidate" else
                "Partner dependency, not a competitor." if review == "ecosystem" else
                "Source-backed analyst inference, not demonstrated substitution.",
        })

    peers = list(db.execute("""SELECT p.*, c.name AS peer_name FROM peers p
        LEFT JOIN companies c ON c.ticker=p.peer_ticker WHERE p.ticker=? ORDER BY p.id""", (ticker,)))
    matches = list(db.execute("""SELECT m.*, c.name AS peer_name, l.product_lane_label, l.subsector_code
        FROM product_matches m LEFT JOIN companies c ON c.ticker=m.peer_ticker
        LEFT JOIN listings l ON l.id=m.listing_id WHERE m.ticker=? ORDER BY m.id""", (ticker,)))
    for row in peers:
        r = dict(row)
        add(key=f"peers:{r['id']}", origin="legacy", level="company", anchor=ticker,
            peer_ticker=r["peer_ticker"], peer_company=r["peer_name"], peer_product=None,
            review="legacy_human_review" if r["source"] == "human" else "nlp_candidate",
            tier=r["tier"], note=r["note"], raw=r, offering_ids=[])
    for row in matches:
        r = dict(row)
        add(key=f"product_matches:{r['id']}", origin="legacy", level=r["level"], anchor=r["anchor_product"] or "Unspecified product",
            peer_ticker=r["peer_ticker"], peer_company=r["peer_name"], peer_product=r["peer_product"],
            review="legacy_human_review" if r["tier"] == "human_validated_product_peer" else
                "nlp_candidate" if r["tier"] in {"nlp_supported_product_peer", "product_category_retrieval_candidate"} else "legacy_pipeline_claim",
            tier=r["tier"], note=r["description"], raw=r)

    if profile:
        sources = {s["id"]: s for s in profile["sources"]}
        names = {o["id"]: o["name"] for o in profile["offerings"]}
        for kind, rows in [("editorial_inference", profile["comparables"]), ("ecosystem", profile.get("ecosystem_relationships", []))]:
            for i, c in enumerate(rows):
                add(key=f"editorial:{kind}:{i}", origin="editorial", level="offering",
                    anchor=c.get("anchor_component") or names[c["anchor_id"]],
                    peer_ticker=c["peer_ticker"], peer_company=c["peer_company"], peer_product=c["peer_product"],
                    review=kind, tier=c["relationship"], note=c.get("overlap") or c.get("description"),
                    difference=c.get("difference", ""), raw=c,
                    sources=[sources[s] for s in c["source_ids"]], offering_ids=[c["anchor_id"]])
    if information:
        names = {o["id"]: o["name"] for o in information["offerings"]}
        for i, c in enumerate(information["comparable_candidates"]):
            add(key=f"information:candidate:{i}", origin="machine_evidence", level="offering",
                anchor=names[c["anchor_offering_id"]], peer_ticker=c["peer_ticker"], peer_company=c["peer_ticker"],
                peer_product=c["peer_name"], review="identity_candidate", tier=c["candidate_tier"],
                note="Only the two offering identities have source evidence; functional overlap is not validated.", raw=c,
                sources=[{"title": "Anchor identity source", "url": c["anchor_source_url"]},
                         {"title": "Peer identity source", "url": c["peer_source_url"]}], offering_ids=[c["anchor_offering_id"]])

    # Collapse only identical identities within one origin and level. All row IDs,
    # contradictory tiers and review origins remain in the group; no score wins.
    grouped = {}
    for r in records:
        identity = (r["origin"], r["level"], normalized(r["anchor"]), r["peer_ticker"] or normalized(r["peer_company"]), normalized(r["peer_product"]))
        grouped.setdefault(identity, []).append(r)
    groups = []
    for identity, rows in grouped.items():
        tiers = sorted({r["tier"] for r in rows})
        statuses = sorted({r["status"] for r in rows})
        groups.append({
            "id": hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:20],
            **{k: rows[0][k] for k in ["origin", "level", "anchor", "peer_ticker", "peer_company", "peer_in_universe", "peer_product"]},
            "offering_ids": sorted({o for r in rows for o in r["offering_ids"]}),
            "statuses": statuses, "tiers": tiers, "mixed_judgments": len(tiers) > 1 or len(statuses) > 1,
            "audit_only": any(s in {"quarantined", "rejected_or_review"} for s in statuses),
            "records": rows, "record_count": len(rows),
        })
    groups.sort(key=lambda g: (g["audit_only"], g["origin"] != "editorial", g["level"] != "company", g["peer_company"], g["anchor"], g["id"]))
    return {
        "ticker": ticker, "schema_version": 1, "status": "partial" if unavailable else "available",
        "unavailable": unavailable, "releases": releases, "groups": groups,
        "summary": {"legacy_company_records": len(peers), "legacy_product_records": len(matches),
            "all_records": len(records), "relationship_groups": len(groups),
            "audit_only_groups": sum(g["audit_only"] for g in groups),
            "mixed_judgment_groups": sum(g["mixed_judgments"] for g in groups),
            "status_records": dict(Counter(r["status"] for r in records))},
        "policy": {"legacy_quarantined": quarantined, "company_review_inherited_by_products": False,
            "scores_are_probabilities": False, "revenue_allocation": False,
            "legacy_evidence_freshness": "not_recorded", "grouping": "exact_normalized_identity_within_origin_and_level"},
    }
