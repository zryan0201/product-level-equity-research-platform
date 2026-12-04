"""Conservative, replayable financial facts and offering evidence for all issuers.

Labels and ownership checks are rules, not learned truth. Unknown relationships
stay unknown. Financial scopes never transfer numeric values to products.
"""
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
import hashlib
import re

from bs4 import BeautifulSoup
from official_product_structure import exact_product_phrase, product_text
from build_verified_specific_product_layer import (
    distinctive_named_product, strong_model_tokens, GENERIC_NAME, NON_PRODUCT_EXACT,
    PAGE_OR_CATEGORY_PHRASES, GENERIC_OR_BROKEN_NAME,
)

VERSION = "company_information_evidence_v1"
TOTAL_CONCEPTS = ["us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax",
    "us-gaap:RevenueFromContractWithCustomerIncludingAssessedTax", "us-gaap:Revenues",
    "us-gaap:SalesRevenueNet", "ifrs-full:Revenue"]
METRICS = {"us-gaap:GrossProfit":"Gross profit", "us-gaap:OperatingIncomeLoss":"Operating income / loss",
    "us-gaap:NetIncomeLoss":"Net income / loss", "us-gaap:NetCashProvidedByUsedInOperatingActivities":"Operating cash flow",
    "ifrs-full:GrossProfit":"Gross profit", "ifrs-full:ProfitLoss":"Net income / loss",
    "ifrs-full:CashFlowsFromUsedInOperatingActivities":"Operating cash flow"}
CONTEXT_CONCEPTS = set(TOTAL_CONCEPTS) | {"us-gaap:SalesRevenueGoodsNet", "us-gaap:SalesRevenueServicesNet"}
GENERIC_BUSINESS = re.compile(r"^(?:government|commercial|international|domestic|united states|north america|"
    r"asia|europe|china|other|subscription|subscriptions|consulting|managed services|digital media|"
    r"creative .? marketing professionals|professional services|maintenance|support|licen[cs]es?|"
    r"product revenues?|service revenues?|subscription and support|products and services|software and services|"
    r"total|net sales|data center|automotive|industrial|consumer|tax|liquidity|financing|recurring|re-occurring|"
    r"saas(?: and license| and related solutions| platform)?|subscription services|value added services|"
    r"advertising|social|custody|transaction|interchange|interest|merchant|rental|research|processing|"
    r"corporate(?: and other)?|delivery|deliveries|mobility|financial services|financial solutions|"
    r"merchant solutions|employer services|expertise|mission|partner|assignment|redemption|review|"
    r"electronics|municipalities|these|this|they|below|above|leadframe|contactors|microinverters|"
    r"probe cards|probe stations|cryogenic systems|programming platform|control systems|"
    r"classroom audio|silicon photonics|transportation|bitcoin mining|hpc infrastructure|"
    r"cash|travel|self.mining|physical modeling|spares|public cloud|chemical metrology|"
    r"banking|corporate payments|pay.in|freight|robotaxi|advertisement saas)$",re.I)
RISK_CONTEXT = re.compile(r"\b(?:competitors?|third.party|compatible with|powered by|resell|reseller|"
    r"license[ds]? from|supplied by|partner['s ]|discontinued|obsolete|end.of.life|ethical issues|"
    r"risk factors|may adversely|could adversely)\b",re.I)
PRODUCT_FUNCTION = re.compile(r"\b(?:software|platform|application|solution|service|processor|GPU|CPU|"
    r"system|device|tool|sensor|chip|module|model|suite|cloud|product|technology|enables?|provides?|"
    r"allows?|helps?|supports?|designed|develop|deliver|offer)\w*\b",re.I)
FUNCTION_VERB = re.compile(r"\b(?:is|are|provides?|enables?|allows?|helps?|supports?|designed|delivers?|"
    r"offers?|includes?|combines?|automates?|connects?|creates?)\b",re.I)
OFFERING_TYPE = re.compile(r"\b(?:software|platform|application|solution|service|processor|GPU|CPU|"
    r"system|device|tool|sensor|chip|module|suite|cloud|smartphones?|tablets?|computers?|"
    r"laptops?|headsets?|offering|management stack|AI assistant|product|retimer)\b",re.I)
NOT_OFFERING_DEFINITION = re.compile(r"\b(?:officer|chairman|director|president|employee|subsidiary|"
    r"chief|co.founder|venture|acquisition|ability to generate funds|non.GAAP|accounting|"
    r"goodwill|impairment|retention levels|tax rate|GMV|charitable|philanthrop|grant program|"
    r"sales agent|investment|equity distribution|ATM offering|raw material)\w*\b",re.I)


def compact(text):
    return " ".join(str(text).split())


def sid(*parts):
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:20]


def readable_member(value):
    value=re.sub(r"Member$", "", value.split(":")[-1])
    value=re.sub(r"([A-Z]+)([A-Z][a-z])",r"\1 \2",value)
    return re.sub(r"([a-z0-9])([A-Z])",r"\1 \2",value).replace("_"," ")


def dimension_kind(axis):
    a=axis.casefold()
    if any(t in a for t in ["geograph","country","region"]):return "geography"
    if "customer" in a:return "customer"
    if "endmarket" in a:return "end_market"
    if "segment" in a or "business" in a or "division" in a:return "segment"
    if "productorservice" in a:return "product_service_category"
    return "other_reporting_scope"


def normalized_dimensions(dimensions):
    return {k:v for k,v in dimensions.items() if not (k=="srt:ConsolidationItemsAxis" and v=="us-gaap:OperatingSegmentsMember")}


def number(fact):
    transform = fact.get("format", "").split(":")[-1].lower()
    if transform not in {"", "numdotdecimal", "num-dot-decimal"}:return None
    raw=compact(fact.get_text("",strip=True)).replace(",","").replace("\u2212","-")
    if fact.get("xsi:nil") in {"true","1"} or raw in {"", "-", "\u2014", "\u2013"}:return None
    parens=raw.startswith("(") and raw.endswith(")")
    if parens:raw=raw[1:-1]
    if not re.fullmatch(r"-?\d+(?:\.\d+)?",raw):return None
    try:
        value=Decimal(raw)*Decimal(10)**int(fact.get("scale",0))
        if fact.get("sign")=="-" or parens:value=-abs(value)
        return float(value) if value.is_finite() else None
    except (ValueError,InvalidOperation,OverflowError):return None


def filing_facts(soup, source, cik, ticker, as_of):
    """Extract USD standalone periods; reject typed, mixed-unit or wrong-issuer facts."""
    rows=[]; issues=[]
    contexts={c.get("id"):c for c in soup.find_all("xbrli:context")}
    units={u.get("id"):u.get_text(strip=True) for u in soup.find_all("xbrli:unit")}
    tables={id(t):i for i,t in enumerate(soup.find_all("table"))}
    concepts=CONTEXT_CONCEPTS | set(METRICS)
    expected=str(cik).lstrip("0")
    for fact in soup.find_all("ix:nonfraction"):
        concept=fact.get("name","")
        if concept not in concepts or units.get(fact.get("unitref"))!="iso4217:USD":continue
        ctx=contexts.get(fact.get("contextref"))
        if ctx is None or ctx.find("xbrldi:typedmember"):continue
        identifier=ctx.find("xbrli:identifier")
        if identifier is None or identifier.text.strip().lstrip("0")!=expected:
            issues.append("issuer_mismatch");continue
        start,end=ctx.find("xbrli:startdate"),ctx.find("xbrli:enddate")
        if not start or not end:continue
        try:
            start,end=start.text.strip(),end.text.strip()
            days=(date.fromisoformat(end)-date.fromisoformat(start)).days+1
            period="Q" if 75<=days<=106 else "FY" if 350<=days<=381 else None
            if not period:continue
            if end>source["filed_at"] or source["filed_at"]>as_of:
                issues.append("invalid_period_or_source_date");continue
        except (ValueError,KeyError):issues.append("invalid_period_or_source_date");continue
        dimensions={d["dimension"]:d.get_text(strip=True) for d in ctx.find_all("xbrldi:explicitmember")}
        dims=normalized_dimensions(dimensions)
        if dimensions and not dims:continue
        if concept in METRICS and dimensions:continue
        if concept in CONTEXT_CONCEPTS and len(dims)>1:continue
        if concept not in TOTAL_CONCEPTS and concept not in METRICS and not dims:continue
        amount=number(fact)
        if amount is None:continue
        if concept in CONTEXT_CONCEPTS and amount<0:
            issues.append("negative_revenue_withheld");continue
        if dims:
            axis,member=next(iter(dims.items()))
            name=readable_member(member); dimension=dimension_kind(axis)
            scope_id="auto:"+sid(ticker,axis,member)
        else:
            axis=member=None;dimension="company";name=METRICS.get(concept,"Total revenue")
            scope_id=f"{ticker}:total" if concept in TOTAL_CONCEPTS else f"{ticker}:{concept.split(':')[-1]}"
        tr=fact.find_parent("tr");table=fact.find_parent("table")
        quote=compact(tr.get_text(" ",strip=True) if tr else fact.get_text(" ",strip=True))[:1200]
        try:
            dec=fact.get("decimals","INF")
            rounding=0.0 if dec=="INF" else float(Decimal(10)**-int(dec))
            if rounding>1e10:raise ValueError("Unusable disclosure precision")
        except (ValueError,InvalidOperation):issues.append("invalid_rounding_precision");continue
        rows.append({"scope_id":scope_id,"name":name,"dimension":dimension,"revenue_amount":amount,
            "period_start":start,"period_end":end,"period_type":period,"currency":"USD","fiscal_year":None,
            "source_id":source["id"],"source_url":source["url"],"source_sha256":source["sha256"],
            "source_filed_date":source["filed_at"],"source_type":"official_sec_filing","source_quote":quote,
            "xbrl_concept":concept,"xbrl_context":fact["contextref"],"xbrl_axis":axis,"xbrl_member":member,
            "raw_dimensions":dimensions,"table_index":tables.get(id(table),-1),"rounding_unit":rounding,
            "method":"direct_reported_scope_xbrl","value_qualifier":"reported_at_filing_precision","lower_bound":None,
            "geography":"as_defined_by_reporting_scope","customer_scope":"as_defined_by_reporting_scope",
            "sales_scope":"reported_context_only","scope_note":"Machine-labeled official reporting scope; not an allocation to a named product.",
            "classification_basis":"explicit_xbrl_axis_rule","is_global_product_total":False,
            "forecast_eligible":False,"inherit_numeric_to_children":False})
    if "issuer_mismatch" in issues:
        # An issuer mismatch quarantines the document, rather than mixing two issuers.
        return [], sorted(set(issues))
    return rows,sorted(set(issues))


def select_facts(rows):
    by_key=defaultdict(list);conflicts=[];chosen=[]
    for r in rows:by_key[(r["scope_id"],r["period_start"],r["period_end"],r["currency"])].append(r)
    for key,group in sorted(by_key.items()):
        if group[0]["name"]=="Total revenue":
            priority=min(TOTAL_CONCEPTS.index(r["xbrl_concept"]) for r in group)
            group=[r for r in group if TOTAL_CONCEPTS.index(r["xbrl_concept"])==priority]
        if len({r["revenue_amount"] for r in group})>1:
            conflicts.append({"scope_id":key[0],"period_start":key[1],"period_end":key[2],
                "reason":"conflicting_same_scope_period_values_withheld","source_ids":sorted({r["source_id"] for r in group})})
            continue
        chosen.append(max(group,key=lambda r:(r["source_filed_date"],r["source_id"],r["table_index"])))
    return chosen,conflicts


def revenue_partitions(rows):
    """Only one-axis, same-table, same-concept reconciled partitions; never nest by name."""
    totals={(r["period_start"],r["period_end"],r["source_sha256"],r["currency"]):r
            for r in rows if r["dimension"]=="company"}
    groups=defaultdict(list);result=[];rejected=[]
    for r in rows:
        if r["xbrl_axis"] and r["dimension"]!="other_reporting_scope":
            groups[(r["period_start"],r["period_end"],r["source_sha256"],r["currency"],r["xbrl_axis"],r["table_index"],r["xbrl_concept"])].append(r)
    for key,children in groups.items():
        total=totals.get(key[:4])
        if not total or total["revenue_amount"]<=0 or len(children)<2:continue
        if total["xbrl_concept"] != key[6] or key[5] < 0:continue
        difference=sum(r["revenue_amount"] for r in children)-total["revenue_amount"]
        tolerance=(total["rounding_unit"]+sum(r["rounding_unit"] for r in children))/2
        if abs(difference)>max(1,tolerance) or any(r["revenue_amount"]>total["revenue_amount"]+max(1,tolerance) for r in children):
            rejected.append({"period_end":key[1],"axis":key[4],"reason":"partial_or_overlapping_not_a_complete_partition"});continue
        result.append({"id":sid(*key),"period_start":key[0],"period_end":key[1],"period_type":total["period_type"],
            "currency":key[3],"dimension":children[0]["dimension"],"axis":key[4],"source_id":total["source_id"],
            "basis":"same_filing_single_axis_same_table_reconciled","total_scope_id":total["scope_id"],
            "child_scope_ids":[r["scope_id"] for r in sorted(children,key=lambda r:-r["revenue_amount"])],
            "child_sum_difference":difference,"rounding_tolerance":tolerance,
            "inherit_numeric_to_offerings":False})
    return sorted(result,key=lambda r:(r["period_end"],r["dimension"],r["id"]),reverse=True),rejected


def product_name_eligible(name, company_name, blocked_names=()):
    normalized=product_text(name)
    if not 3<=len(name)<=100 or len(name.split())>9:return False
    if normalized in {product_text(n) for n in [company_name,*blocked_names]}:return False
    if GENERIC_BUSINESS.fullmatch(name) or GENERIC_NAME.fullmatch(normalized) or NON_PRODUCT_EXACT.fullmatch(normalized):return False
    if PAGE_OR_CATEGORY_PHRASES.search(name) or GENERIC_OR_BROKEN_NAME.search(name):return False
    if re.search(r"\b(?:segment|revenues?|operations|professionals|net sales|offerings|general review)\b",name,re.I):return False
    if re.match(r"^(?:The|Our|These|This|What|How|Prioritized|Professional|Managed)\s",name):return False
    words=name.casefold().split()
    if len(words)%2==0 and words[:len(words)//2]==words[len(words)//2:]:return False
    if name.endswith(" TM"):return False
    if len(name.split())>1 and not strong_model_tokens(name):
        if not any(w[0].isupper() for w in name.split()[1:]) and not re.search(r"[a-z][A-Z]|[A-Z]{2,}",name):return False
    if re.fullmatch(r"[a-z][A-Z][a-zA-Z0-9]+",name):return True
    return bool(strong_model_tokens(name) or distinctive_named_product(name,allow_titlecase_identity=True))


def evidence_sentences(soup):
    # Financial extraction finishes first; avoid parsing the same large filing twice.
    copy=soup
    for t in copy(["script","style","noscript","nav","header","footer","ix:header"]):t.decompose()
    texts=[];seen=set()
    for p in copy.find_all(["p","li","div"]):
        if p.find(["p","li","div"]):continue
        # Inline spans can split a brand inside a word (MongoD + B). Retain
        # authored whitespace instead of injecting spaces at every tag boundary.
        t=compact(p.get_text("",strip=False))
        if not 40<=len(t)<=6000:continue
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])",t):
            if 40<=len(sentence)<=900 and sentence not in seen:
                texts.append(sentence);seen.add(sentence)
    return texts


def owned_definition(name, sentence):
    if not exact_product_phrase(name,sentence) or RISK_CONTEXT.search(sentence) or NOT_OFFERING_DEFINITION.search(sentence):return False
    pattern=re.escape(name).replace(r"\ ",r"\s+")+r"(?![A-Za-z0-9])"
    definition=re.search(pattern+r"\s*[\u00ae\u2122]?\s+(?:is|are)\s+(?:the company['\u2019]s|our)\b(.{0,150})",sentence,re.I)
    if definition:
        head=definition[1].split(",")[0]
        if re.search(r"\b(?:company|agent|business unit|program|subsidiary)\b",head,re.I):return False
        type_match=OFFERING_TYPE.search(head)
        return bool(type_match and len(head[:type_match.start()].split())<=6)
    ownership=re.search(r"\bour\s+(?:(?:flagship|proprietary|new|advanced|existing|latest|integrated)\s+){0,3}"+pattern,sentence,re.I)
    if not ownership:return False
    following=sentence[ownership.end():ownership.end()+250]
    # Ownership must be attached to the name, followed by a product type/function.
    # A distant 'our' elsewhere in a paragraph cannot establish ownership.
    head=following.split(",")[0]
    type_match=OFFERING_TYPE.search(head)
    return bool(type_match and len(head[:type_match.start()].split())<=3 and
                (FUNCTION_VERB.search(following) or re.search(r"\b(?:with|for)\b",head[:100])))


def filing_offerings(candidates, sentences, source, company):
    result=[]
    candidates = list(candidates)
    known = {product_text(c["name"]) for c in candidates}
    # Narrow discovery pattern: the issuer explicitly defines a named offering.
    for sentence in sentences:
        match = re.match(r"^([A-Za-z][A-Za-z0-9 .+/-]{1,65}?)\s*[\u00ae\u2122]?\s+(?:is|are)\s+(?:the Company['\u2019]s|our)\b", sentence)
        if match and product_text(match[1]) not in known:
            name = match[1].strip()
            candidates.append({"id":"offering:"+sid(company["ticker"],product_text(name)),"name":name,"aliases":[]})
            known.add(product_text(name))
    for c in candidates:
        name=c["name"]
        if not product_name_eligible(name,company["company_name"],company.get("blocked_names",[])):continue
        matches=[s for s in sentences if owned_definition(name,s)]
        if not matches:continue
        quote=min(matches,key=lambda s:(len(s)>650,len(s)))
        result.append({"id":c["id"],"name":name,"aliases":c.get("aliases",[]),
            "kind":"model_or_sku" if strong_model_tokens(name) else "named_offering",
            "description":quote,"description_status":"verbatim_filing_context",
            "source_id":source["id"],"source_quote":quote,"source_url":source["url"],
            "evidence_status":"machine_first_party_context_checked","method":"exact_name_first_party_functional_sentence",
            "current_availability":"not_independently_verified","revenue_scope_ids":[],
            "numeric_inheritance":False,"components":[]})
    return result


def business_evidence(sentences,source):
    topics={"Revenue recognition":r"\b(?:we recognize revenue|revenue is recognized|recognize revenues)\b",
            "Subscriptions and usage":r"\b(?:our|we)\b.{0,100}\b(?:subscription|usage.based|consumption.based)\b",
            "Services and delivery":r"\b(?:we provide|our services|we offer)\b.{0,110}\b(?:consulting|professional services|managed services|implementation|maintenance)\b"}
    result=[]
    for topic,pattern in topics.items():
        matches=[s for s in sentences if re.search(pattern,s,re.I) and not re.search(r"\b(?:risk|may adversely|could adversely)\b",s,re.I)]
        if matches:
            quote=min(matches,key=len)
            result.append({"topic":topic,"text":quote,"source_id":source["id"],"source_filed_date":source.get("filed_at"),
                           "basis":"verbatim_company_policy_context_not_offering_allocation"})
    return result


def offering_relationships(offerings):
    result=[]
    for parent in offerings:
        quote=parent["source_quote"]
        for child in offerings:
            if parent["id"]==child["id"] or product_text(parent["name"]) in product_text(child["name"]):continue
            pattern=re.escape(parent["name"])+r".{0,120}\b(?:includes?|comprises?|consists of)\b.{0,180}"+re.escape(child["name"])
            if re.search(pattern,quote,re.I) and not RISK_CONTEXT.search(quote):
                result.append({"from":parent["id"],"to":child["id"],"relationship":"explicit_inclusion_sentence",
                    "source_id":parent["source_id"],"source_quote":quote,"numeric_inheritance":False,
                    "verification":"machine_rule_candidate_not_editorially_confirmed"})
    return result
