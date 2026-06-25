"""Classify product names: specific product vs branded line vs generic category.

The pipeline's `granularity` tiers over-credit generic strings (e.g. CIEN's
'optical modules' was tagged named_product_or_platform). This module assigns a
corrected `name_class`:

    specific_product    model/SKU-like: GB200, L40S, 6500, WaveLogic 6 Extreme
    named_product_line  branded product/platform: GeForce, CUDA, Blue Planet
    product_category    generic category: optical modules, CRM software, lasers
    needs_review        ambiguous; keep pipeline granularity, queue for review
"""

import re

# Generic category nouns (head words). A name whose tokens are all generic
# vocabulary is a category, regardless of capitalization (CRM software, IT services).
GENERIC_NOUNS = {
    "service", "services", "software", "hardware", "equipment", "system", "systems",
    "platform", "platforms", "solution", "solutions", "component", "components",
    "device", "devices", "module", "modules", "product", "products", "tool", "tools",
    "sensor", "sensors", "material", "materials", "application", "applications",
    "chip", "chips", "semiconductor", "semiconductors", "instrument", "instruments",
    "switch", "switches", "router", "routers", "machine", "machines", "analytics",
    "infrastructure", "technology", "technologies", "network", "networks",
    "networking", "storage", "memory", "display", "displays", "panel", "panels",
    "battery", "batteries", "camera", "cameras", "laser", "lasers", "fuse", "fuses",
    "inverter", "inverters", "connector", "connectors", "cable", "cables",
    "antenna", "antennas", "board", "boards", "server", "servers", "terminal",
    "terminals", "workstation", "workstations", "computer", "computers", "laptop",
    "laptops", "tablet", "tablets", "phone", "phones", "handset", "handsets",
    "accessory", "accessories", "peripheral", "peripherals", "controller",
    "controllers", "processor", "processors", "microcontroller", "microcontrollers",
    "amplifier", "amplifiers", "transceiver", "transceivers", "oscillator",
    "oscillators", "capacitor", "capacitors", "resistor", "resistors", "relay",
    "relays", "circuit", "circuits", "wafer", "wafers", "substrate", "substrates",
    "packaging", "foundry", "fabrication", "assembly", "testing", "test",
    "integration", "consulting", "outsourcing", "hosting", "licensing", "support",
    "maintenance", "deployment", "training", "implementation", "development",
    "design", "engineering", "manufacturing", "distribution", "logistics",
    "security", "cybersecurity", "firewall", "firewalls", "middleware", "firmware",
    "database", "databases", "api", "apis", "sdk", "ide", "os", "gpu", "gpus",
    "cpu", "cpus", "soc", "socs", "fpga", "fpgas", "asic", "asics", "dram", "nand",
    "ssd", "ssds", "hdd", "hdds", "ram", "lidar", "radar", "rfid", "gps", "drone",
    "drones", "robot", "robots", "robotics", "automation", "simulation",
    "virtualization", "containers", "kubernetes", "billing", "payments", "payroll",
    "crm", "erp", "hcm", "itsm", "plm", "scm", "bi", "ai", "ml", "iot", "ev",
    "oled", "lcd", "led", "leds", "hmi", "devops", "saas", "paas", "iaas",
    "suite", "suites", "stack", "portal", "portals", "marketplace", "marketplaces",
    "exchange", "exchanges", "gateway", "gateways", "appliance", "appliances",
    "optics", "photonics", "glass", "ceramics", "coatings", "adhesives", "chemicals",
    "gases", "metals", "alloys", "filters", "lenses", "mirrors", "prisms",
    "interconnect", "interconnects", "backplane", "backplanes", "enclosure",
    "enclosures", "rack", "racks", "chassis", "cooling", "power", "energy",
    "charging", "charger", "chargers", "inspection", "metrology", "lithography",
    "etch", "deposition", "annealing", "dicing", "bonding", "molding",
    "inference", "training", "compute", "computing", "acceleration", "accelerated",
    "accelerator", "accelerators", "architecture", "architectures", "reference",
    "science", "ready", "full", "all", "centralized", "manager", "managers",
    "graphics", "gaming", "visualization", "rendering", "streaming", "monitoring",
    "observability", "orchestration", "provisioning", "collaboration", "messaging",
}

# Modifiers that never make a name specific by themselves.
GENERIC_MODIFIERS = {
    "enterprise", "cloud", "digital", "smart", "advanced", "industrial", "embedded",
    "professional", "managed", "custom", "specialty", "precision", "high",
    "performance", "next", "generation", "integrated", "unified", "modular",
    "scalable", "secure", "wireless", "wired", "optical", "electronic", "electrical",
    "mechanical", "thermal", "passive", "active", "analog", "mixed", "signal",
    "broadband", "coherent", "vertical", "horizontal", "business", "consumer",
    "commercial", "automotive", "aerospace", "defense", "medical", "telecom",
    "mobile", "edge", "data", "center", "web", "internet", "online", "virtual",
    "augmented", "reality", "machine", "learning", "artificial", "intelligence",
    "general", "purpose", "multi", "single", "dual", "core", "based", "and", "or",
    "of", "for", "the", "with", "process", "workflow", "packet", "circuit",
    "satellite", "communications", "communication", "access", "subsea", "submarine",
    "video", "audio", "image", "imaging", "voice", "speech", "text", "content",
    "global", "local", "remote", "field", "programmable", "configurable", "agent",
    "agentic", "workplace", "office", "home", "personal", "wearable", "portable",
}

GENERIC_VOCAB = GENERIC_NOUNS | GENERIC_MODIFIERS

# Model/SKU patterns: letters+digits mixed (GB200, L40S, PSE-6s, 6500, A16Z-style)
MODEL_TOKEN_RE = re.compile(r"^[A-Za-z]*\d+[A-Za-z0-9\-]*$|^[A-Za-z]+\-?\d+[A-Za-z]*$")
# Mixed-case inside a word: GeForce, BioNeMo, BlueField, WaveLogic
CAMEL_RE = re.compile(r"[a-z][A-Z]")
ACRONYM_RE = re.compile(r"^[A-Z]{2,6}s?$")

TOKEN_SPLIT_RE = re.compile(r"[\s/,&+()]+")


def _tokens(name: str) -> list[str]:
    return [t for t in TOKEN_SPLIT_RE.split(name) if t]


def classify_name(name: str, company_name: str = "") -> str:
    """Return name_class for a product entity name."""
    name = name.strip()
    if not name:
        return "needs_review"
    toks = _tokens(name)

    # extraction artifacts: leaked description text into the name field
    if " The " in name or len(toks) > 6:
        return "needs_review"

    company_brands = {t.lower() for t in _tokens(company_name)} - GENERIC_VOCAB

    has_model = any(MODEL_TOKEN_RE.match(t) and not t.lower() in GENERIC_VOCAB
                    for t in toks)
    has_camel = any(CAMEL_RE.search(t) for t in toks)

    distinctive = []
    for t in toks:
        tl = t.lower().strip(".-")
        if tl in GENERIC_VOCAB or tl in company_brands:
            continue
        # hyphenated compounds of generic vocab ('GPU-accelerated') aren't brands
        sub = [s for s in tl.split("-") if s]
        if sub and all(s in GENERIC_VOCAB or s in company_brands for s in sub):
            continue
        if ACRONYM_RE.match(t):           # unknown acronym: weak signal
            distinctive.append(("acronym", t))
        elif MODEL_TOKEN_RE.match(t):
            distinctive.append(("model", t))
        elif t[0].isupper() or CAMEL_RE.search(t):
            distinctive.append(("brand", t))
        else:
            distinctive.append(("plain", t))

    if has_model:
        return "specific_product"
    if has_camel:
        return "named_product_line"

    kinds = {k for k, _ in distinctive}
    if not distinctive:
        # every token is generic vocab or the company's own brand name
        return "product_category"
    if kinds <= {"acronym"}:
        # unknown acronym + generic nouns, e.g. 'MES software' -> category
        return "product_category"
    if "brand" in kinds:
        return "named_product_line"
    if name == name.lower():
        # all-lowercase with an unrecognized plain word: very likely a category
        return "product_category"
    return "needs_review"


def classify_db(db_path, audit_csv=None):
    """Add/refresh products.name_class in an existing product_intel.db."""
    import csv
    import sqlite3

    con = sqlite3.connect(db_path)
    cols = [r[1] for r in con.execute("PRAGMA table_info(products)")]
    if "name_class" not in cols:
        con.execute("ALTER TABLE products ADD COLUMN name_class TEXT")

    rows = con.execute(
        """SELECT p.id, p.name, c.name FROM products p
           JOIN companies c ON c.ticker = p.ticker""").fetchall()
    updates = [(classify_name(n, cn), pid) for pid, n, cn in rows]
    con.executemany("UPDATE products SET name_class=? WHERE id=?", updates)
    con.commit()

    dist = con.execute(
        """SELECT name_class, is_entity, COUNT(*) FROM products
           GROUP BY 1,2 ORDER BY 3 DESC""").fetchall()

    if audit_csv:
        suspects = con.execute(
            """SELECT p.ticker, p.name, p.granularity, p.name_class
               FROM products p
               WHERE p.is_entity=1
                 AND ((p.granularity IN ('named_product_or_platform','model_or_sku')
                       AND p.name_class='product_category')
                      OR p.name_class='needs_review')
               ORDER BY p.ticker, p.name""").fetchall()
        with open(audit_csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["ticker", "name", "pipeline_granularity", "corrected_name_class"])
            w.writerows(suspects)
    con.close()
    return dist


if __name__ == "__main__":
    from pathlib import Path
    base = Path(__file__).resolve().parent.parent
    dist = classify_db(base / "product_intel.db",
                       base / "reports" / "product_name_class_audit.csv")
    for row in dist:
        print(row)
