"""Build revenue-source and important-product context for Production Technology Equipment."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import build_electronic_components_revenue_product_map as shared_revenue
from build_production_technology_equipment_source_backed_full import (
    FULL_OUTPUT_PATH,
    LANE_EVIDENCE_TERMS,
)
from build_production_technology_equipment_subsector_pipeline import (
    APP_PAYLOAD_PATH,
    OUTPUTS_DIR,
    PRODUCTION_TECHNOLOGY_EQUIPMENT_DIR,
    REVIEW_DIR,
    SEC_FILING_INVENTORY_PATH,
)
from icb_technology_taxonomy import BASE_DIR

REVENUE_PRODUCT_MAP_JSON_PATH = OUTPUTS_DIR / "revenue_product_map.json"
REVENUE_PRODUCT_MAP_CSV_PATH = OUTPUTS_DIR / "revenue_product_map.csv"
REVENUE_PRODUCT_REVIEW_PATH = REVIEW_DIR / "revenue_product_map_review_queue.json"
REVENUE_MANUAL_OVERRIDES_JSON_PATH = REVIEW_DIR / "revenue_product_manual_overrides.json"

PRODUCTION_SOURCE_TABLE_PATTERN = re.compile(
    r"end market|end-market|product line|product category|product family|"
    r"% of revenue|percentage of total revenue|revenue by|revenues by|net sales by|"
    r"disaggregated revenue|segment revenue|reportable segment|sales by segment|"
    r"sales by product|revenue.*(?:products|services|markets|segments|equipment|systems)|"
    r"revenues.*(?:semiconductor|wafer|process|test|measurement|metrology|inspection|"
    r"instrument|photonics|laser|automation|additive|3d|robotics)",
    re.IGNORECASE,
)

PRODUCTION_SOURCE_LABEL_HINT_PATTERN = re.compile(
    r"semiconductor|wafer|process|lithography|deposition|etch|metrology|inspection|test|"
    r"measurement|instrument|analytics|photonics|laser|optical|automation|machine vision|"
    r"additive|3d|printer|robotics|positioning|sensing|control|software|systems|equipment",
    re.IGNORECASE,
)

PRODUCTION_GEOGRAPHIC_LABELS = {
    "united states",
    "usa",
    "americas",
    "europe",
    "emea",
    "asia",
    "asia pacific",
    "china",
    "japan",
    "korea",
    "taiwan",
    "israel",
    "international",
}

TEXT_SOURCE_RULES = {
    "ASML": [
        {
            "source_name": "Lithography systems",
            "aliases": ["EUV", "DUV", "lithography systems"],
            "products": ["EUV lithography systems", "DUV lithography systems", "computational lithography"],
            "description": "ASML sells lithography and related systems used by semiconductor manufacturers to pattern wafers.",
        }
    ],
    "LRCX": [
        {
            "source_name": "Wafer fabrication equipment",
            "aliases": ["deposition", "etch", "clean", "wafer fabrication equipment"],
            "products": ["deposition systems", "etch systems", "wafer clean systems"],
            "description": "Lam Research provides wafer fabrication equipment used in deposition, etch, and cleaning process steps.",
        }
    ],
    "AMAT": [
        {
            "source_name": "Semiconductor systems",
            "aliases": ["Semiconductor Systems", "Applied Global Services", "display"],
            "products": ["semiconductor process tools", "wafer fabrication systems", "process control systems"],
            "description": "Applied Materials supplies semiconductor manufacturing systems and related process-control and service offerings.",
        }
    ],
    "KLAC": [
        {
            "source_name": "Process control systems",
            "aliases": ["process control", "inspection", "metrology"],
            "products": ["inspection systems", "metrology systems", "process-control software"],
            "description": "KLA provides process-control, inspection, and metrology equipment for semiconductor manufacturing.",
        }
    ],
    "TER": [
        {
            "source_name": "Semiconductor test",
            "aliases": ["Semiconductor Test", "System Test", "Robotics"],
            "products": ["semiconductor automated test equipment", "system test equipment", "collaborative robotics products"],
            "description": "Teradyne sells automated test equipment and adjacent automation products used in electronics and semiconductor workflows.",
        }
    ],
    "MKSI": [
        {
            "source_name": "Vacuum, photonics and process solutions",
            "aliases": ["Vacuum Solutions", "Photonics Solutions", "Materials Solutions"],
            "products": ["vacuum subsystems", "laser and photonics subsystems", "process control instruments"],
            "description": "MKS supplies subsystems and instruments used in semiconductor, electronics, and photonics manufacturing.",
        }
    ],
    "ACMR": [
        {
            "source_name": "Wet processing equipment",
            "aliases": ["wet processing", "wafer cleaning", "electrochemical plating", "ECP"],
            "products": ["wafer cleaning tools", "wet etch tools", "electrochemical plating tools"],
            "description": "ACM Research supplies wafer-cleaning, wet etch, and plating tools for semiconductor manufacturing.",
        }
    ],
    "KEYS": [
        {
            "source_name": "Communications solutions",
            "aliases": ["Communications Solutions Group", "CSG", "network test"],
            "products": ["network test equipment", "signal analyzers", "PathWave software"],
            "description": "Keysight provides electronic design, emulation, and test equipment for communications and electronics customers.",
        },
        {
            "source_name": "Electronic industrial solutions",
            "aliases": ["Electronic Industrial Solutions Group", "EISG"],
            "products": ["oscilloscopes", "electronic test instruments", "design validation software"],
            "description": "Keysight sells test and measurement instruments and software for electronics, industrial, and semiconductor validation workflows.",
        },
    ],
    "TDY": [
        {
            "source_name": "Digital Imaging",
            "aliases": ["Digital Imaging"],
            "products": ["industrial imaging sensors", "machine vision cameras", "imaging systems"],
            "description": "Teledyne Digital Imaging products support machine vision, inspection, aerospace, scientific, and industrial applications.",
        },
        {
            "source_name": "Instrumentation",
            "aliases": ["Instrumentation"],
            "products": ["test and measurement instruments", "environmental instruments", "monitoring systems"],
            "description": "Teledyne instrumentation products provide measurement, monitoring, and analytical capabilities for technical applications.",
        },
    ],
    "FTV": [
        {
            "source_name": "Intelligent Operating Solutions",
            "aliases": ["Intelligent Operating Solutions"],
            "products": ["field instrumentation", "sensing products", "automation workflow systems"],
            "description": "Fortive sells instrumentation, sensing, and workflow products used in technical operations and production environments.",
        },
        {
            "source_name": "Precision Technologies",
            "aliases": ["Precision Technologies"],
            "products": ["Tektronix oscilloscopes", "test instruments", "sensing and measurement products"],
            "description": "Fortive Precision Technologies includes electronic test, measurement, and precision technology products.",
        },
    ],
    "TRMB": [
        {
            "source_name": "Positioning and geospatial systems",
            "aliases": ["positioning", "geospatial", "field systems"],
            "products": ["GNSS positioning systems", "geospatial measurement systems", "field mapping software"],
            "description": "Trimble provides positioning, geospatial, and field technology used in technical construction, mapping, and industrial workflows.",
        }
    ],
    "CGNX": [
        {
            "source_name": "Machine vision products",
            "aliases": ["machine vision", "barcode readers", "vision systems"],
            "products": ["In-Sight vision systems", "DataMan barcode readers", "machine vision software"],
            "description": "Cognex machine vision products automate visual inspection, identification, and measurement in factories.",
        }
    ],
    "NOVT": [
        {
            "source_name": "Precision medicine and manufacturing technologies",
            "aliases": ["photonics", "vision", "precision motion"],
            "products": ["laser beam delivery systems", "machine vision components", "precision motion systems"],
            "description": "Novanta provides photonics, vision, and precision motion technologies used in advanced OEM equipment.",
        }
    ],
    "ITRI": [
        {
            "source_name": "Smart networks and metering",
            "aliases": ["smart metering", "networked solutions"],
            "products": ["smart meters", "communications modules", "utility data management systems"],
            "description": "Itron provides smart metering, network, and data systems for utility measurement and monitoring.",
        }
    ],
    "VPG": [
        {
            "source_name": "Precision sensors and measurement systems",
            "aliases": ["sensors", "weighing solutions", "measurement systems"],
            "products": ["foil resistors", "load cells", "weighing and control systems"],
            "description": "Vishay Precision Group supplies precision sensors, resistive foil products, and measurement systems.",
        }
    ],
    "SSYS": [
        {
            "source_name": "3D printing systems",
            "aliases": ["FDM", "PolyJet", "SAF", "3D printing"],
            "products": ["FDM 3D printers", "PolyJet 3D printers", "SAF additive manufacturing systems"],
            "description": "Stratasys sells polymer 3D printing systems, materials, software, and services for additive manufacturing.",
        }
    ],
    "DDD": [
        {
            "source_name": "3D printing and materials",
            "aliases": ["3D printers", "additive manufacturing", "materials"],
            "products": ["stereolithography printers", "selective laser sintering systems", "3D printing materials"],
            "description": "3D Systems provides additive manufacturing systems, materials, software, and services.",
        }
    ],
    "NNDM": [
        {
            "source_name": "Additive electronics and 3D printing systems",
            "aliases": ["DragonFly", "additive electronics", "3D printing"],
            "products": ["DragonFly additive electronics systems", "3D printing systems", "printed electronics software"],
            "description": "Nano Dimension provides additive manufacturing systems for electronics and advanced manufacturing applications.",
        }
    ],
    "MTLS": [
        {
            "source_name": "3D printing software and services",
            "aliases": ["Materialise Software", "Medical", "Manufacturing"],
            "products": ["Magics software", "3D printing services", "medical additive manufacturing solutions"],
            "description": "Materialise provides additive manufacturing software and 3D printing services across industrial and medical markets.",
        }
    ],
    "SOTK": [
        {
            "source_name": "Ultrasonic coating systems",
            "aliases": ["ultrasonic coating", "coating systems", "semiconductor"],
            "products": ["ultrasonic coating systems", "spray coating nozzles", "semiconductor coating equipment"],
            "description": "Sono-Tek sells ultrasonic coating systems used in electronics, semiconductor, medical, and industrial production.",
        }
    ],
    "BLND": [
        {
            "source_name": "Digital lending software",
            "aliases": ["software platform", "Blend Platform"],
            "products": ["digital lending platform", "mortgage workflow software"],
            "description": "Blend is a software platform business and should be reviewed before being treated as Production Technology Equipment.",
        }
    ],
    "WYY": [
        {
            "source_name": "Managed mobility and cybersecurity services",
            "aliases": ["managed services", "cybersecurity", "mobility management"],
            "products": ["managed mobility services", "identity management services", "cybersecurity services"],
            "description": "WidePoint is primarily a managed mobility and cybersecurity services company, not production equipment.",
        }
    ],
}


def build_revenue_product_map() -> dict[str, Any]:
    """Build a company-level map of top revenue sources and important products."""
    configure_shared_revenue()
    payload = shared_revenue.build_revenue_product_map()
    payload["map_id"] = "production_technology_equipment_revenue_product_map_v1"
    payload["source_policy"] = payload.get("source_policy", "").replace(
        "Electronic Components",
        "Production Technology Equipment",
    )
    shared_revenue.write_json(REVENUE_PRODUCT_MAP_JSON_PATH, payload)
    return payload


def configure_shared_revenue() -> None:
    """Point shared revenue extraction at Production Technology Equipment files."""
    shared_revenue.FULL_OUTPUT_PATH = FULL_OUTPUT_PATH
    shared_revenue.SEC_FILING_INVENTORY_PATH = SEC_FILING_INVENTORY_PATH
    shared_revenue.APP_PAYLOAD_PATH = APP_PAYLOAD_PATH
    shared_revenue.ELECTRONIC_COMPONENTS_DIR = PRODUCTION_TECHNOLOGY_EQUIPMENT_DIR
    shared_revenue.REVIEW_DIR = REVIEW_DIR
    shared_revenue.OUTPUTS_DIR = OUTPUTS_DIR
    shared_revenue.REVENUE_PRODUCT_MAP_JSON_PATH = REVENUE_PRODUCT_MAP_JSON_PATH
    shared_revenue.REVENUE_PRODUCT_MAP_CSV_PATH = REVENUE_PRODUCT_MAP_CSV_PATH
    shared_revenue.REVENUE_PRODUCT_REVIEW_PATH = REVENUE_PRODUCT_REVIEW_PATH
    shared_revenue.REVENUE_MANUAL_OVERRIDES_JSON_PATH = REVENUE_MANUAL_OVERRIDES_JSON_PATH
    shared_revenue.LANE_EVIDENCE_TERMS = LANE_EVIDENCE_TERMS
    shared_revenue.ELECTRONIC_SOURCE_TABLE_PATTERN = PRODUCTION_SOURCE_TABLE_PATTERN
    shared_revenue.ELECTRONIC_SOURCE_LABEL_HINT_PATTERN = PRODUCTION_SOURCE_LABEL_HINT_PATTERN
    shared_revenue.ELECTRONIC_GEOGRAPHIC_LABELS = PRODUCTION_GEOGRAPHIC_LABELS
    shared_revenue.TEXT_SOURCE_RULES = TEXT_SOURCE_RULES


def parse_args() -> argparse.Namespace:
    """Parse CLI args."""
    parser = argparse.ArgumentParser(description=__doc__)
    return parser.parse_args()


def main() -> None:
    parse_args()
    payload = build_revenue_product_map()
    print("Production Technology Equipment revenue/product map written.")
    print("Company count:", payload["company_count"])
    print("Revenue source count:", payload["source_count"])
    print("Status counts:", payload["status_counts"])
    print("Output:", str(REVENUE_PRODUCT_MAP_JSON_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
