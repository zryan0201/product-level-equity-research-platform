"""Extract short product explanations from scoped official evidence, without a model."""

from __future__ import annotations

import re
import json
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from official_product_structure import exact_product_phrase, product_text


VERSION = "official_description_extract_v1"
PRODUCT_TYPE = re.compile(
    r"\b(?:transistors?|sensors?|amplifiers?|converters?|codecs?|processors?|microcontrollers?|"
    r"controllers?|memories|memory|oscillators?|filters?|switches|switch|lasers?|spectrometers?|"
    r"modules?|antennas?|connectors?|transceivers?|receivers?|transmitters?|adapters?|"
    r"regulators?|drivers?|diodes?|rectifiers?|isolators?|integrated circuits?|chipsets?|"
    r"DSPs?|GPUs?|CPUs?|SoCs?|ICs?|MCUs?|FPGAs?|PHYs?|retimers?|multiplexers?|"
    r"routers?|servers?|inverters?|batteries|trackers?|software|platforms?|applications?|"
    r"tools?|services?|systems?|instruments?|encoders?|detectors?|counters?|testers?|"
    r"interfaces?|gateways|gateway|cables?|attenuators?|couplers?|timers?|meters?|power supplies|"
    r"MOSFETs?|HEMTs?|chargers?|implanters?|hubs?|lidar|solutions|SDK|modems?)\b", re.I)
PURPOSE = re.compile(
    r"\b(?:for|supports?|provides?|enables?|designed|used|measures?|measuring|converts?|"
    r"converting|integrates?|integrated|programmable|wireless|optical|digital|analog|audio|"
    r"voltage|current|power|frequency|precision|low.power|low.noise|high.speed|"
    r"Ethernet|GaN|silicon|RF|microwave|infrared|mass spectrometry|automation|"
    r"verification|simulation|monitoring|security|analytics|data processing|server|"
    r"ion|EUV|industrial|vehicle|tracking|3D printing|AC.DC|liquid.cooled)\b|"
    r"\b\d+(?:\.\d+)?\s*(?:V|A|W|mW|GHz|MHz|kHz|Gbps|Mbps|bits?|channels?|G|GT/s)\b", re.I)
BOILERPLATE = re.compile(
    r"cookie|privacy policy|all rights reserved|skip to|sign up|subscribe|"
    r"please contact|contact us|request a quote|buy now|page not found|access denied|"
    r"listed in .{0,100}official product catalog|javascript.{0,30}enable|"
    r"download (?:the |our )?(?:datasheet|data sheet|pdf)|^learn more|^related products|"
    r"owner.s manual|user manual|^selecting|^additional|^complete .*manual|\?$|"
    r"^block diagram|documentation$|^see .{0,100} in action|learn more here", re.I)
LIFECYCLES = r"engineering evaluation|not recommended for new designs|obsolete|discontinued|end of life|active|production|preview|pre.production"
SCOPED_TYPE = re.compile(r"transistor|MOSFET|HEMT|amplifier|converter|codec|microcontroller|"
                         r"processor|sensor|antenna|transceiver|regulator|LED controller|"
                         r"power management IC|spectrometer|diode|rectifier|optical module|"
                         r"memory controller|FPGA|retimer|digital signal processor", re.I)


def clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def display_typography(value: str) -> str:
    # Repair known double-decoded punctuation for display, retaining raw quotes.
    for broken, correct in [("\u00e2\u0080\u0094", "\u2014"), ("\u00e2\u0080\u0093", "\u2013"),
                            ("\u00e2\u0080\u0099", "\u2019"), ("\u00e2\u0080\u0098", "\u2018")]:
        value = value.replace(broken, correct)
    return value


def substantive_description(text: str, name: str = "") -> bool:
    body = text
    if name:
        body = re.sub(re.escape(name), "", body, flags=re.I)
    return bool(25 <= len(text) <= 900 and len(product_text(body).split()) >= 4
                and PRODUCT_TYPE.search(body) and PURPOSE.search(body) and not BOILERPLATE.search(text))


def brief(text: str) -> str:
    """Keep complete source sentences; never truncate a technical assertion mid-clause."""
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", clean_text(text))
    kept = []
    for sentence in sentences[:2]:
        if sentence.endswith(("...", "\u2026")) or BOILERPLATE.search(sentence):
            break
        if len(" ".join(kept + [sentence])) > 650:
            break
        kept.append(sentence)
    return " ".join(kept)


def same_official_host(url: str, owner_url: str) -> bool:
    target, owner = urlparse(url), urlparse(owner_url)
    host = (target.hostname or "").lower().removeprefix("www.")
    expected = (owner.hostname or "").lower().removeprefix("www.")
    return bool(target.scheme == "https" and not target.username and not target.password
                and target.port in {None, 443} and expected and host
                and (host == expected or host.endswith("." + expected)))


def conflicting_model(text: str, name: str) -> bool:
    """Conservatively stop a heading scope when another model code appears."""
    remainder = re.sub(re.escape(name), "", text, flags=re.I)
    return bool(re.search(r"\b(?=[A-Za-z0-9-]*[A-Za-z]{2})(?=[A-Za-z0-9-]*\d{2})[A-Za-z][A-Za-z0-9-]{4,}\b", remainder))


def parse_official_html(html: str | bytes, name: str, source_url: str, other_product_names: tuple[str, ...] = ()) -> dict:
    if isinstance(html, bytes):
        try:
            html = html.decode("utf-8")
        except UnicodeDecodeError:
            pass
    soup = BeautifulSoup(html, "html.parser")
    headings = [clean_text(tag.get_text(" ", strip=True)) for tag in soup.find_all("h1")]
    title = clean_text(soup.title.get_text(" ", strip=True)) if soup.title else ""
    page_identity = any(exact_product_phrase(name, value) for value in [*headings, title])
    extensions = [other for other in other_product_names if product_text(other) != product_text(name)
                  and exact_product_phrase(name, other) and len(product_text(other)) > len(product_text(name))]
    if any(exact_product_phrase(other, value) for other in extensions for value in [*headings, title]):
        page_identity = False
    meta = [clean_text(tag.get("content", "")) for tag in soup.find_all("meta")
            if str(tag.get("name") or tag.get("property") or "").lower() in {"description", "og:description"}]
    structured = []
    for script in soup.find_all("script"):
        if script.get("type") != "application/ld+json" and script.get("id") != "__NEXT_DATA__":
            continue
        try:
            data = json.loads(script.string or script.get_text())
        except (ValueError, TypeError):
            continue
        if script.get("id") == "__NEXT_DATA__" and isinstance(data, dict):
            props = data.get("props")
            page_props = props.get("pageProps") if isinstance(props, dict) else None
            node = page_props.get("contentResponse") if isinstance(page_props, dict) else None
            if not isinstance(node, dict):
                continue
            item = node.get("content", {}) if isinstance(node, dict) else {}
            if node.get("entity_type") == "product" and isinstance(item, dict) and product_text(item.get("label", "")) == product_text(name):
                value = clean_text(BeautifulSoup(str(item.get("description") or ""), "html.parser").get_text(" ", strip=True))
                structured.append((item["label"], value))
        elif isinstance(data, (dict, list)):
            nodes = data if isinstance(data, list) else data.get("@graph", [data])
            for item in nodes if isinstance(nodes, list) else []:
                if (isinstance(item, dict) and item.get("@type") == "Product"
                        and product_text(str(item.get("name", ""))) == product_text(name)):
                    structured.append((str(item["name"]), clean_text(BeautifulSoup(str(item.get("description", "")), "html.parser").get_text(" ", strip=True))))
    pdfs = []
    if page_identity:
        for link in soup.find_all("a", href=True):
            url = urljoin(source_url, link["href"])
            label = clean_text(link.get_text(" ", strip=True))
            if same_official_host(url, source_url) and ".pdf" in urlparse(url).path.lower():
                if exact_product_phrase(name, label) or exact_product_phrase(name, urlparse(url).path.replace("/", " ")):
                    pdfs.append({"url": url, "link_label": label, "parent_source_url": source_url})
    for tag in soup(["script", "style", "noscript", "svg", "nav", "header", "footer", "aside", "form"]):
        tag.decompose()
    for tag in soup.select(".related-products, .relatedProducts, #related-products, [role='navigation']"):
        tag.decompose()
    body = clean_text(soup.get_text(" ", strip=True))
    candidates = []

    def add(text: str, method: str, score: int, identity_context: str = "") -> None:
        quote = brief(text)
        if not quote or not substantive_description(quote, name):
            return
        if not exact_product_phrase(name, quote) and not identity_context:
            return
        if re.search(r"(?:compatible with|works with|alternative to|replaces|replaced by)\s+" + re.escape(name), quote, re.I):
            return
        if any(exact_product_phrase(other, quote) for other in extensions):
            return
        description = quote if exact_product_phrase(name, quote) else f"{name}: {quote}"
        if len(description) > 700:
            return
        candidates.append({"functional_description": display_typography(description), "description_method": method,
                           "description_evidence_quote": quote, "description_identity_context": identity_context,
                           "description_evidence_fragments": [quote, identity_context] if identity_context else [quote],
                           "description_rule_score": score})

    # Meta text must name this model; a site-wide marketing description is not evidence.
    for identity, value in structured:
        add(value, "official_structured_product_description", 110, identity)
    for value in meta:
        if page_identity and exact_product_phrase(name, value):
            add(value, "official_model_meta_description", 70, "")
    if page_identity:
        for tag in soup.find_all(["p", "h1", "h2", "h3"]):
            value = clean_text(tag.get_text(" ", strip=True))
            prefix = re.split(re.escape(name), value, maxsplit=1, flags=re.I)[0]
            if exact_product_phrase(name, value) and len(prefix) < 90 and not conflicting_model(prefix, name):
                add(value, "official_model_named_paragraph", 100)
        exact_heading = next((value for value in headings if exact_product_phrase(name, value)), "")
        if exact_heading:
            # A model-specific title binds a short adjacent type/feature heading to the product.
            h1 = next((tag for tag in soup.find_all("h1") if exact_product_phrase(name, tag.get_text(" ", strip=True))), None)
            if h1:
                for tag in list(h1.find_all_next(["p", "h1", "h2", "h3", "h4"]))[:10]:
                    value = clean_text(tag.get_text(" ", strip=True))
                    if tag.name == "h1" or conflicting_model(value, name):
                        break
                    if tag.name in {"h2", "h3", "h4"} and re.search(r"related|recommended products|accessories|resources", value, re.I):
                        break
                    if (tag.name in {"h2", "h3", "h4"} and not exact_product_phrase(name, value)
                            and len(value) < 160 and SCOPED_TYPE.search(value)):
                        add(value, "official_model_scoped_feature_text", 60, exact_heading)

    # Description columns on a catalog page must belong to the exact model row.
    for table in soup.find_all("table"):
        header = next((row for row in table.find_all("tr") if row.find("th")), None)
        if header is None:
            continue
        labels = [product_text(cell.get_text(" ", strip=True)) for cell in header.find_all(["th", "td"], recursive=False)]
        model_cols = [i for i, label in enumerate(labels) if label in {"part number", "product", "model", "device", "product name"}]
        desc_cols = [i for i, label in enumerate(labels) if label in {"description", "product description", "function", "features"}]
        for row in table.find_all("tr"):
            cells = row.find_all("td", recursive=False)
            if not cells or any(cell.get("colspan") not in {None, "1"} for cell in cells):
                continue
            values = [clean_text(cell.get_text(" ", strip=True)) for cell in cells]
            if not any(i < len(values) and product_text(values[i]) == product_text(name) for i in model_cols):
                continue
            for i in desc_cols:
                if i < len(values):
                    add(values[i], "official_exact_model_description_column", 95, name)
    lifecycle = "unknown"
    lifecycle_quote = ""
    if page_identity:
        match = re.search(rf"\b(?:product )?status\s*:?\s*({LIFECYCLES})\b", body, re.I)
        if match:
            lifecycle_quote = match.group(0)
            lifecycle = product_text(match.group(1)).replace(" ", "_")
    evidence_text = clean_text(" ".join([body, *meta, *(part for pair in structured for part in pair)]))
    candidates = [row for row in candidates if all(product_text(part) in product_text(evidence_text)
                  for part in row["description_evidence_fragments"])]
    candidates.sort(key=lambda row: (-row["description_rule_score"], -int(bool(PURPOSE.search(row["description_evidence_quote"]))), len(row["functional_description"])))
    return {"best": candidates[0] if candidates else {}, "text": evidence_text,
            "page_identity_match": page_identity, "pdf_links": pdfs,
            "lifecycle_status": lifecycle, "lifecycle_evidence_quote": lifecycle_quote}


def parse_official_pdf(path, name: str) -> dict:
    import fitz

    candidates = []
    page_texts = []
    with fitz.open(path) as document:
        for page_number in range(min(3, len(document))):
            page = document[page_number]
            text = page.get_text("text", sort=True)
            blocks = page.get_text("blocks", sort=True)
            # Reading line-by-line across a two-column PDF interleaves unrelated facts.
            # Preserve the same geometric text blocks used for paragraph extraction.
            page_texts.extend(block[4] for block in blocks if len(block) >= 5 and isinstance(block[4], str))
            if page_number == 0 and not exact_product_phrase(name, text[:2000]):
                return {"best": {}, "text": text, "page_identity_match": False}
            for block in blocks:
                if len(block) < 5 or not isinstance(block[4], str):
                    continue
                paragraph = brief(block[4])
                if (paragraph and paragraph[0].isupper() and paragraph.endswith((".", "!"))
                        and exact_product_phrase(name, paragraph) and substantive_description(paragraph, name)):
                    candidates.append({"functional_description": display_typography(paragraph),
                                       "description_method": "official_model_pdf_paragraph",
                                       "description_evidence_quote": paragraph,
                                       "description_identity_context": name,
                                       "description_evidence_fragments": [paragraph, name],
                                       "description_rule_score": 90, "source_page": page_number + 1})
    return {"best": candidates[0] if candidates else {}, "text": clean_text(" ".join(page_texts)),
            "page_identity_match": True}
