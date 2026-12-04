"""Optional, immutable offering profiles, independent of the legacy SQLite snapshot."""
from functools import lru_cache
from copy import deepcopy
import hashlib
import json
import logging
import os
from pathlib import Path
import re

LOG = logging.getLogger(__name__)


def root():
    return Path(os.environ.get("OFFERING_PROFILE_DIR",Path(__file__).resolve().parents[1]/"data/offering_profiles"))


@lru_cache(maxsize=2)
def _load(path, sha, modified_ns, size):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=sha:raise ValueError("Offering checksum mismatch")
    def invalid(value):raise ValueError("Nonfinite offering value")
    data = json.loads(raw,parse_constant=invalid)
    if not isinstance(data, dict) or data.get("schema_version")!=1 or not isinstance(data.get("companies"),dict):
        raise ValueError("Unsupported offering schema")
    for ticker,profile in data["companies"].items():
        if not isinstance(profile, dict) or ticker!=profile.get("ticker") or not isinstance(profile.get("offerings"),list):
            raise ValueError("Offering identity mismatch")
        policy = profile.get("serving_policy", {})
        if not isinstance(policy, dict) or policy.get("legacy_peer_policy", "quarantine") not in (
            "quarantine", "retain_labeled",
        ):
            raise ValueError("Unknown legacy comparison policy")
        ids={o["id"] for o in profile["offerings"]}
        if len(ids)!=len(profile["offerings"]):raise ValueError("Duplicate offering")
        for o in profile["offerings"]:
            if o["revenue"]["status"] not in {"context_only_not_separately_verified", "reported_scope_reference_available"} or any(o["revenue"][k] is not None for k in ["amount","estimate","forecast"]):
                raise ValueError("Unsupported platform revenue claim")
            if o["revenue"]["status"] == "reported_scope_reference_available" and not o["revenue"].get("reference_scopes"):
                raise ValueError("Missing reported revenue reference")
    return data


def snapshot():
    directory=root().resolve()
    pointer_path=directory/"current.json"
    if not pointer_path.exists():return {},{}
    pointer=json.loads(pointer_path.read_text())
    if not isinstance(pointer, dict):
        raise ValueError("Invalid offering manifest")
    filename=pointer.get("file","")
    if pointer.get("schema_version")!=1 or not re.fullmatch(r"offerings-[a-f0-9]{20}\.json",filename):
        raise ValueError("Invalid offering manifest")
    path=(directory/filename).resolve()
    if path.parent!=directory:raise ValueError("Offering path escapes root")
    stat=path.stat()
    data=_load(str(path),pointer["sha256"],stat.st_mtime_ns,stat.st_size)
    return data["companies"], {k:pointer[k] for k in ["release_id","reviewed_at","schema_version"]}


def optional_profiles():
    try:return snapshot()[0]
    except (OSError,ValueError,KeyError,TypeError):
        LOG.warning("Offering supplement unavailable; legacy records unchanged")
        return {}


def profile_for(ticker):
    return optional_profiles().get(ticker.upper())


def replace_catalog(profile):
    return bool(profile) and profile.get("serving_policy", {}).get("catalog_mode", "replace") == "replace"


def quarantine_legacy(profile):
    return bool(profile) and profile.get("serving_policy", {}).get("legacy_peer_policy", "quarantine") == "quarantine"


def merge_products(existing, additions, profile):
    if replace_catalog(profile):
        return additions
    # Retain original identities and revenue links; canonical aliases prevent duplicate additions.
    names = {r["name"].casefold() for r in existing}
    aliases = {o["name"].casefold(): {o["name"].casefold(), *(a.casefold() for a in o["aliases"])}
               for o in profile["offerings"]}
    return list(existing) + [r for r in additions if not (aliases[r["name"].casefold()] & names)]


def product_rows(profile):
    sources={s["id"]:s for s in profile["sources"]}
    return [{"name":o["name"],"name_class":"named_product_line","granularity":o["granularity"],
        "is_entity":1,"source":"official_offering_profile","description":o["description"],
        "lanes":profile["subsector_label"],"source_url":sources[o["source_id"]]["url"]}
        for o in profile["offerings"]]


def enrich_revenue(body, metadata):
    profiles=optional_profiles()
    if not profiles:return body,metadata
    companies=dict(body["companies"])
    for ticker,p in profiles.items():
        if ticker not in companies:continue
        company=deepcopy(companies[ticker]); sources={s["id"]:s for s in p["sources"]}
        additions=[{"product_id":o["id"],"name":o["name"],"description":o["description"],
            "entity_type":o["granularity"],"source_url":sources[o["source_id"]]["url"],
            "same_scope_ids":o.get("revenue_reference_scope_ids",[]),
            "revenue_status":"named_revenue_available" if o.get("revenue_reference_scope_ids") else "not_separately_verified"} for o in p["offerings"]]
        company["products"]=merge_products(company["products"], additions, p)
        company["verified_product_count"]=len(company["products"])
        scopes={s["scope_id"]:s for s in company["reported_context"]}
        for r in p["revenue_observations"]:
            # Rollups and rounded cross-scopes stay in the dedicated multidimensional view.
            if r["dimension"] not in {"customer_segment","geography"}:continue
            if r["scope_id"] not in scopes:
                scopes[r["scope_id"]]={"scope_id":r["scope_id"],"name":r["name"],
                    "granularity":"segment" if r["dimension"]=="customer_segment" else "geography",
                    "scope_note":"Customer segments and geographies are separate partitions, not platform revenue. Do not add across dimensions.","observations":[]}
            scope=scopes[r["scope_id"]]
            observation=dict(r,observation_id=f"{r['scope_id']}:{r['period_end']}")
            scope["observations"]=[o for o in scope["observations"] if (o["period_start"],o["period_end"])!=(r["period_start"],r["period_end"])] + [observation]
        company["reported_context"]=list(scopes.values())
        company["reported_context_count"]=sum(len(s["observations"]) for s in scopes.values())
        company["status"]="named_revenue_available" if company["named_scope_count"] else "broader_revenue_only"
        company["offering_profile_reviewed_at"]=p["reviewed_at"]
        companies[ticker]=company
    coverage=[{**r,**{k:companies[r["ticker"]][k] for k in ["status","reported_context_count","verified_product_count"]}} for r in body["coverage"]]
    return {**body,"companies":companies,"coverage":coverage},metadata


def insight(profile):
    latest=max(r["period_end"] for r in profile["revenue_observations"])
    return {"ticker":profile["ticker"],"headline":"Source-backed offerings, separately scoped revenue","method":"deterministic_source_backed_offering_profile_v1",
        "summary":f"{len(profile['offerings'])} selected offerings have source-backed profiles. Reporting scopes do not establish standalone platform revenue; separately reported named scopes retain their original periods and precision.",
        "bullets":[{"point":", ".join(o["name"] for o in profile["offerings"]),"basis":"Official platform documentation and annual filing"},
            {"point":f"Financial evidence through {latest}; current product documents are a separate snapshot.","basis":"Reviewed filing dates and retrieval metadata"},
            {"point":"; ".join(m["name"] for m in profile["commercial_models"]),"basis":"Company-level commercial context, not an allocation to individual offerings"}],
        "caveats":["Selected offerings, not an exhaustive catalog. No new product revenue allocations or forecasts.","Functional comparables are evidence-backed analyst inferences, not validated substitutions or similarity probabilities."]}
