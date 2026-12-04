"""Build revenue-source and important-product context for Electronic Components."""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    import sys

    sys.path.append(str(Path(__file__).resolve().parent))

import build_semiconductor_revenue_product_map as revenue_helpers
from build_electronic_components_source_backed_full import (
    FULL_OUTPUT_PATH,
    LANE_EVIDENCE_TERMS,
    anchor_phrase,
    load_filing_text,
    select_primary_filing,
    short_snippet,
    stable_id,
)
from build_electronic_components_subsector_pipeline import (
    APP_PAYLOAD_PATH,
    ELECTRONIC_COMPONENTS_DIR,
    REVIEW_DIR,
    SEC_FILING_INVENTORY_PATH,
)
from icb_technology_taxonomy import BASE_DIR

OUTPUTS_DIR = ELECTRONIC_COMPONENTS_DIR / "outputs"
REVENUE_PRODUCT_MAP_JSON_PATH = OUTPUTS_DIR / "revenue_product_map.json"
REVENUE_PRODUCT_MAP_CSV_PATH = OUTPUTS_DIR / "revenue_product_map.csv"
REVENUE_PRODUCT_REVIEW_PATH = REVIEW_DIR / "revenue_product_map_review_queue.json"
REVENUE_MANUAL_OVERRIDES_JSON_PATH = REVIEW_DIR / "revenue_product_manual_overrides.json"

CSV_FIELDS = [
    "ticker",
    "company_name",
    "revenue_context_status",
    "source_count",
    "top_revenue_sources",
    "source_1_name",
    "source_1_revenue",
    "source_1_percent",
    "source_1_products",
    "source_1_product_descriptions",
    "source_2_name",
    "source_2_revenue",
    "source_2_percent",
    "source_2_products",
    "source_2_product_descriptions",
    "source_3_name",
    "source_3_revenue",
    "source_3_percent",
    "source_3_products",
    "source_3_product_descriptions",
    "review_priority",
    "review_reason",
]

ELECTRONIC_SOURCE_TABLE_PATTERN = re.compile(
    r"end market|end-market|end-markets|end product|product line|product category|product family|"
    r"market represented|% of revenue|percentage of total revenue|revenue by|revenues by|net sales by|"
    r"net revenue by|net system sales|disaggregated revenue|segment revenue|reportable segment|"
    r"sales by market|sales by segment|sales by product|revenue.*(?:products|services|markets|segments|equipment)|"
    r"revenues.*(?:connectors|interconnect|optical|display|manufacturing|components|equipment|solar|energy)",
    re.IGNORECASE,
)

ELECTRONIC_SOURCE_LABEL_HINT_PATTERN = re.compile(
    r"industrial|automotive|consumer|communications|data center|datacenter|enterprise|aerospace|defense|medical|"
    r"connectors|interconnect|cable|optical|display|photonics|laser|manufacturing|ems|pcb|components|"
    r"equipment|systems|products|services|power|energy|solar|sensor|sensing|wireless|rf|frequency|materials",
    re.IGNORECASE,
)

ELECTRONIC_BAD_SOURCE_LABEL_PATTERN = re.compile(
    r"consolidated|segment net|inter-segment|intersegment|elimination|eliminations|"
    r"^segment$|as a percent of segment|^affiliate$|sales on non-installment basis|non-installment|installment basis|"
    r"as a percent of|adjustments related|acquisitions and divestitures|divestitures|^external$|"
    r"^other$|other,?\s+net|other revenue|net transfers|corporate|unallocated|"
    r"marketable securities|maturities and sales|over-time|point-in-time|point in time|"
    r"available-for-sale securities|unrealized gain|gain on|loss on|bargain purchase|"
    r"\bfinancing\b|financing of|insurance premiums|interest income|interest expense|fair value|derivative|warrant|"
    r"sales and marketing|accrued|severance|charges|royalty expense|"
    r"customer|customers|supplier|suppliers|co\.,?\s*ltd|inc\.|corporation|company limited|"
    r"stockholder|shareholder",
    re.IGNORECASE,
)

ELECTRONIC_GEOGRAPHIC_LABELS = {
    "u.s.",
    "us",
    "usa",
    "united states",
    "mexico",
    "canada",
    "china",
    "greater china",
    "taiwan",
    "japan",
    "korea",
    "south korea",
    "malaysia",
    "vietnam",
    "brazil",
    "hungary",
    "thailand",
    "singapore",
    "europe",
    "emea",
    "asia",
    "asia pacific",
    "americas",
    "north america",
    "international",
    "other countries",
}

TEXT_SOURCE_RULES = {
    "JBL": [
        {
            "source_name": "Regulated Industries",
            "aliases": ["Regulated Industries segment"],
            "products": [
                "Automotive and transportation manufacturing services",
                "Healthcare and packaging manufacturing services",
                "Renewables and energy infrastructure manufacturing services",
            ],
            "description": "Jabil describes this segment as serving regulated markets through design, manufacturing, and supply-chain services.",
        },
        {
            "source_name": "Intelligent Infrastructure",
            "aliases": ["Intelligent Infrastructure segment"],
            "products": [
                "AI infrastructure manufacturing services",
                "Cloud and data center infrastructure manufacturing services",
                "Networking and communications manufacturing services",
            ],
            "description": "Jabil describes this segment as focused on the modern digital ecosystem, including AI, cloud, data center, networking, and communications infrastructure.",
        },
        {
            "source_name": "Connected Living and Digital Commerce",
            "aliases": ["Connected Living and Digital Commerce segment"],
            "products": [
                "Connected-device manufacturing services",
                "Digital commerce and automation manufacturing services",
            ],
            "description": "Jabil describes this segment as focused on digitalization, automation, and connected living programs.",
        },
    ],
    "FLEX": [
        {
            "source_name": "Flex Agility Solutions",
            "aliases": ["Flex Agility Solutions", "FAS"],
            "products": [
                "Communications, enterprise, and cloud manufacturing services",
                "Lifestyle device manufacturing services",
                "Consumer device manufacturing services",
            ],
            "description": "Flex describes FAS as covering communications, enterprise and cloud, lifestyle, and consumer-device end markets.",
        },
        {
            "source_name": "Flex Reliability Solutions",
            "aliases": ["Flex Reliability Solutions", "FRS"],
            "products": [
                "Industrial manufacturing services",
                "Automotive manufacturing services",
                "Health solutions manufacturing services",
            ],
            "description": "Flex describes FRS as covering industrial, automotive, and health-solutions end markets.",
        },
    ],
    "FSLR": [
        {
            "source_name": "Solar modules",
            "aliases": ["Series 6 modules", "Series 7 modules", "thin film photovoltaic modules"],
            "products": [
                "Series 6 thin-film solar modules",
                "Series 7 thin-film solar modules",
                "Cadmium telluride photovoltaic modules",
            ],
            "description": "First Solar filing text centers its product disclosures on thin-film photovoltaic module production and module recycling services.",
        }
    ],
    "NXT": [
        {
            "source_name": "Solar tracker systems",
            "aliases": ["solar tracker", "NX Horizon", "TrueCapture"],
            "products": [
                "NX Horizon solar tracker systems",
                "Terrain-following tracker systems",
                "TrueCapture tracker-control software",
            ],
            "description": "Nextracker describes solar tracker hardware, assemblies, methods, and software as the core of its product portfolio.",
        }
    ],
    "ENPH": [
        {
            "source_name": "Microinverter systems",
            "aliases": ["microinverter", "IQ8"],
            "products": ["IQ microinverters", "microinverter units"],
            "description": "Enphase filing text repeatedly describes microinverters as a core solar energy system product family.",
        },
        {
            "source_name": "Energy storage systems",
            "aliases": ["IQ Battery", "battery storage", "storage"],
            "products": ["IQ Battery systems", "residential energy storage hardware"],
            "description": "Enphase filing text references battery and storage products within its home energy systems.",
        },
        {
            "source_name": "Energy management and communications accessories",
            "aliases": ["IQ Gateway", "IQ Energy Router", "communication accessories"],
            "products": ["IQ Gateway devices", "IQ Energy Router products", "energy monitoring services"],
            "description": "Enphase filing text describes gateway, router, monitoring, and communications accessories bundled with cloud services.",
        },
    ],
    "VSH": [
        {
            "source_name": "Semiconductor components",
            "aliases": ["MOSFETs, diodes, and optoelectronic components", "semiconductor components"],
            "products": ["MOSFETs", "diodes", "optoelectronic components"],
            "description": "Vishay describes semiconductor components used for power control, conversion, management, switching, routing, amplification, and isolation.",
        },
        {
            "source_name": "Passive components",
            "aliases": ["passive components", "resistors, inductors, and capacitors"],
            "products": ["resistors", "inductors", "capacitors"],
            "description": "Vishay describes passive components as including resistors, inductors, and capacitors.",
        },
    ],
    "SYNA": [
        {
            "source_name": "Core IoT Applications",
            "aliases": ["Core IoT Applications Markets"],
            "products": ["wireless connectivity solutions", "AI-enabled IoT processors", "multimedia interface products"],
            "description": "Synaptics describes Core IoT offerings across wireless connectivity, edge AI, multimedia, and embedded applications.",
        },
        {
            "source_name": "Enterprise and Automotive Applications",
            "aliases": ["Enterprise and Automotive Applications Markets", "Enterprise and Automotive Applic"],
            "products": ["PC touchpad solutions", "biometric fingerprint products", "automotive interface products"],
            "description": "Synaptics describes enterprise and automotive applications including touchpads, fingerprint products, and automotive interfaces.",
        },
        {
            "source_name": "Mobile Applications",
            "aliases": ["Mobile Applications Markets"],
            "products": ["mobile touch solutions", "OLED display touch controllers"],
            "description": "Synaptics describes mobile application products around touch solutions for smartphones, tablets, and OLED displays.",
        },
    ],
    "KN": [
        {
            "source_name": "Precision Devices",
            "aliases": ["Precision Devices", "PD Segment"],
            "products": ["capacitor products", "RF solutions"],
            "description": "Knowles describes Precision Devices as custom design and delivery of high-performance capacitors and RF solutions.",
        },
        {
            "source_name": "MedTech and Specialty Audio",
            "aliases": ["MedTech & Specialty Audio", "MSA"],
            "products": ["medtech components", "specialty audio components", "acoustic modules"],
            "description": "Knowles describes this segment as serving medtech and specialty audio applications with acoustic and component solutions.",
        },
    ],
    "ROG": [
        {
            "source_name": "Advanced Electronics Solutions",
            "aliases": ["Advanced Electronics Solutions", "AES operating segment"],
            "products": ["circuit materials", "ceramic substrate materials", "busbars", "cooling solutions"],
            "description": "Rogers describes AES as engineered materials and components for EV/HEV, automotive, aerospace, defense, renewable energy, and wireless infrastructure.",
        },
        {
            "source_name": "Elastomeric Material Solutions",
            "aliases": ["Elastomeric Material Solutions", "EMS operating segment"],
            "products": ["elastomeric materials", "high-reliability material components"],
            "description": "Rogers describes EMS as high-performance elastomeric materials and specialty components.",
        },
    ],
    "OUST": [
        {
            "source_name": "OS digital lidar sensors",
            "aliases": ["OS sensors", "digital lidar"],
            "products": ["OS lidar sensors", "digital SPAD-based lidar sensors"],
            "description": "Ouster describes OS sensors as compact, high-performance digital lidar products for industrial, robotics, smart infrastructure, and automotive customers.",
        },
        {
            "source_name": "DF solid-state lidar sensors",
            "aliases": ["DF sensors", "Digital Flash"],
            "products": ["DF solid-state lidar sensors", "Chronos-powered lidar sensors"],
            "description": "Ouster describes DF lidar as a solid-state lidar family using CMOS system-on-chip technology.",
        },
    ],
    "DQ": [
        {
            "source_name": "Polysilicon",
            "aliases": ["polysilicon", "solar-grade polysilicon"],
            "products": ["high-purity polysilicon", "solar-grade polysilicon"],
            "description": "Daqo filing text describes production costs and cash costs around polysilicon production.",
        }
    ],
    "ALMU": [
        {
            "source_name": "Compound semiconductor photonic devices",
            "aliases": ["compound semiconductor materials", "photodetectors", "photodetector arrays"],
            "products": ["photodetectors", "photodetector arrays", "compound semiconductor-on-silicon devices"],
            "description": "Aeluma describes compound semiconductor materials on large-diameter substrates for sensing, communication, and computing applications.",
        }
    ],
    "NUAI": [
        {
            "source_name": "On-site power generation and storage",
            "aliases": ["natural gas generation", "battery storage", "dispatchable power"],
            "products": ["on-site generation infrastructure", "battery storage integration", "data center power infrastructure"],
            "description": "New Era filing text describes on-site natural gas generation and contemplated battery storage for dispatchable data center power.",
        }
    ],
    "CLFD": [
        {
            "source_name": "Community Broadband",
            "aliases": ["Community Broadband customers"],
            "products": ["fiber protection solutions", "fiber management solutions", "fiber delivery solutions"],
            "description": "Clearfield describes fiber-fed broadband deployment products for community broadband customers.",
        },
        {
            "source_name": "Multiple System Operators",
            "aliases": ["Multiple System Operators", "MSOs"],
            "products": ["fiber connectivity products", "broadband deployment products"],
            "description": "Clearfield identifies cable multiple-system operators as a customer group for its broadband fiber platform.",
        },
        {
            "source_name": "National Carriers",
            "aliases": ["National Carriers"],
            "products": ["fiber management products", "fiber delivery products"],
            "description": "Clearfield identifies national wireline and wireless carriers as a customer group for its fiber platform.",
        },
    ],
    "BDC": [
        {
            "source_name": "Smart Infrastructure Solutions",
            "aliases": ["Smart Infrastructure Solutions"],
            "products": [
                "Smart Buildings wired and wireless infrastructure products",
                "fiber technology products",
                "Broadband Solutions connectivity products",
            ],
            "description": "Belden describes Smart Infrastructure Solutions as a reportable segment covering smart buildings and broadband connectivity products.",
        },
        {
            "source_name": "Automation Solutions",
            "aliases": ["Automation Solutions"],
            "products": [
                "industrial network infrastructure products",
                "secure remote access products",
                "IT/OT convergence and edge data products",
            ],
            "description": "Belden describes Automation Solutions as digitization infrastructure for robust networks, secure remote access, IT/OT convergence, and edge data analytics.",
        },
    ],
    "TYGO": [
        {
            "source_name": "TS4 Flex MLPE and optimizer products",
            "aliases": ["Tigo TS4 Flex MLPE", "MLPEs have been our primary product"],
            "products": ["TS4 Flex module-level power electronics", "solar optimizers"],
            "description": "Tigo describes TS4 Flex MLPE products as its primary product family and as module-level solar optimization devices.",
        },
        {
            "source_name": "GO ESS residential energy products",
            "aliases": ["Tigo GO ESS residential product portfolio", "battery energy storage systems"],
            "products": ["Tigo GO ESS inverters", "battery energy storage systems", "energy management hardware"],
            "description": "Tigo describes GO ESS residential products as inverters, battery storage systems, and related energy management hardware.",
        },
    ],
    "MEI": [
        {
            "source_name": "Automotive",
            "aliases": ["Automotive segment"],
            "products": ["integrated consoles", "switches", "transmission lead-frames", "LED lighting and sensors"],
            "description": "Methode describes the Automotive segment as supplying electronic and electro-mechanical devices to automobile OEMs and suppliers.",
        },
        {
            "source_name": "Industrial",
            "aliases": ["Industrial segment"],
            "products": ["lighting solutions", "radio remote controls", "laminated busbars", "power-product assemblies"],
            "description": "Methode describes Industrial products including lighting, controls, busbars, power assemblies, and high-voltage cable systems.",
        },
        {
            "source_name": "Interface",
            "aliases": ["Interface segment"],
            "products": ["copper transceivers", "distribution point units", "touch panels"],
            "description": "Methode describes Interface products for high-speed copper communication, broadband, data center, and appliance markets.",
        },
    ],
    "MPTI": [
        {
            "source_name": "Electronic Components",
            "aliases": ["single reporting segment: Electronic Components", "Electronic Components segment"],
            "products": ["filters", "oscillators", "crystal resonators", "integrated microwave assemblies"],
            "description": "M-tron describes its Electronic Components segment as precision frequency-control and spectrum-control solutions.",
        }
    ],
    "OPTX": [
        {
            "source_name": "Optics and optical systems",
            "aliases": ["optics assembly", "electro-optics assembly", "optical systems"],
            "products": ["optics assemblies", "electro-optics assemblies", "optical coating services"],
            "description": "Syntec Optics describes optical components, optical systems, optics assembly, electro-optics assembly, design, and coating.",
        }
    ],
    "RELL": [
        {
            "source_name": "Power and Microwave Technologies",
            "aliases": ["Power and Microwave Technologies", "PMT"],
            "products": ["power grid products", "microwave tubes", "RF and microwave components"],
            "description": "Richardson describes PMT as engineered solutions around power grid, microwave tube, RF, wireless, and power technologies.",
        },
        {
            "source_name": "Green Energy Solutions",
            "aliases": ["Green Energy Solutions"],
            "products": ["wind power products", "solar power products", "hydrogen power products", "EV power management products"],
            "description": "Richardson describes green energy products for wind, solar, hydrogen, EV, and other power management applications.",
        },
        {
            "source_name": "Canvys",
            "aliases": ["Canvys"],
            "products": ["custom display solutions", "touch screens", "all-in-one computers"],
            "description": "Richardson describes Canvys as customized display solutions for enterprise, financial, healthcare, industrial, and medical OEM markets.",
        },
    ],
    "SVRE": [
        {
            "source_name": "DDPS",
            "aliases": ["DDPS", "aftermarket product", "OEM product"],
            "products": ["driver distraction prevention systems", "aftermarket DDPS products", "OEM DDPS products"],
            "description": "SaverOne describes DDPS as a product line for preventing certain uses of cell phones while driving.",
        },
        {
            "source_name": "ADAS sensor",
            "aliases": ["ADAS segment", "detection of VRUs"],
            "products": ["VRU detection sensors", "advanced driver-assistance warning sensors"],
            "description": "SaverOne describes an ADAS sensor offering for vulnerable road user detection and vehicle collision warnings.",
        },
    ],
    "CPSH": [
        {
            "source_name": "Advanced material solutions",
            "aliases": ["advanced material solutions", "metal matrix composites"],
            "products": ["metal matrix composites", "high-density electronics components"],
            "description": "CPS describes advanced material solutions, primarily metal matrix composites, for high-density electronics and specialty components.",
        },
        {
            "source_name": "Hybrid circuit housings and packages",
            "aliases": ["housings and packages for hybrid circuits"],
            "products": ["hybrid circuit housings", "hybrid circuit packages"],
            "description": "CPS describes assembling housings and packages for hybrid circuits.",
        },
    ],
    "IPWR": [
        {
            "source_name": "B-TRAN power switch technology",
            "aliases": ["B-TRAN", "B-TRAN-based products"],
            "products": ["B-TRAN power switches", "solid-state circuit protection products", "static transfer switch components"],
            "description": "Ideal Power describes B-TRAN-based power semiconductor products for data centers, circuit protection, EV charging, renewables, storage, UPS, and industrial power markets.",
        }
    ],
    "WBX": [
        {
            "source_name": "AC charging products",
            "aliases": ["alternating current", "Pulsar Plus", "Pulsar Max", "Pulsar Pro"],
            "products": ["Level 2 AC chargers", "Pulsar home and business chargers"],
            "description": "Wallbox describes Level 2 AC chargers for home and business applications.",
        },
        {
            "source_name": "DC fast charging products",
            "aliases": ["direct current", "Supernova"],
            "products": ["Supernova DC fast chargers", "public EV fast chargers"],
            "description": "Wallbox describes Supernova direct-current fast chargers for public applications.",
        },
        {
            "source_name": "Bidirectional and energy management products",
            "aliases": ["Quasar", "bi-directional DC charger"],
            "products": ["Quasar bidirectional chargers", "energy management software"],
            "description": "Wallbox describes Quasar bidirectional charging and proprietary energy-management capabilities.",
        },
    ],
    "REFR": [
        {
            "source_name": "SPD-Smart light-control technology",
            "aliases": ["SPD-Smart", "light-control technology"],
            "products": ["SPD-Smart chemical emulsion", "light-control film", "light-control panels", "electronics for SPD products"],
            "description": "Research Frontiers describes developing and licensing SPD-Smart light-control technology and related film, panel, and electronics applications.",
        }
    ],
    "KTCC": [
        {
            "source_name": "Electronic manufacturing services",
            "aliases": ["electronic manufacturing services", "full product assembly"],
            "products": ["printed circuit board assembly", "sheet metal fabrication", "complex assembly", "full product assembly"],
            "description": "Key Tronic describes electronic manufacturing services including PCB assembly, fabrication, molding, complex assembly, and product assembly.",
        }
    ],
    "ELSE": [
        {
            "source_name": "Speed monitoring systems",
            "aliases": ["Speed Monitoring Systems"],
            "products": ["shaft speed monitoring systems", "slow-down and stoppage detection systems"],
            "description": "Electro-Sensors describes speed monitoring systems that compare RPM or speed against customer-defined rates.",
        },
        {
            "source_name": "Production monitoring systems",
            "aliases": ["production monitoring"],
            "products": ["production monitoring controls", "motion monitoring interfaces"],
            "description": "Electro-Sensors describes production and motion monitoring products used with customer equipment.",
        },
        {
            "source_name": "Hazard monitoring systems",
            "aliases": ["HazardPRO", "Wireless HazardPRO"],
            "products": ["HazardPRO monitoring systems", "wireless hazard monitoring systems"],
            "description": "Electro-Sensors describes hazard monitoring products including HazardPRO and wireless hazard monitoring systems.",
        },
    ],
    "ARBB": [
        {
            "source_name": "IoT systems, devices and engineering solutions",
            "aliases": ["IoT systems, devices and engineering solutions", "IoT systems and devices"],
            "products": ["IoT systems", "IoT devices", "engineering solutions"],
            "description": "ARB IOT describes revenue mainly from IoT systems, devices, and engineering solutions.",
        },
        {
            "source_name": "System development solutions",
            "aliases": ["system development solutions"],
            "products": ["IoT smart building development solutions", "IoT smart agriculture development solutions"],
            "description": "ARB IOT describes system development solutions from IoT smart building, engineering, agriculture, and system development work.",
        },
    ],
    "SMTK": [
        {
            "source_name": "Semiconductor materials",
            "aliases": ["Semiconductor materials"],
            "products": ["organic semiconductor materials", "thin-film transistor materials"],
            "description": "SmartKem describes operating as one segment: Semiconductor materials.",
        }
    ],
    "WTO": [
        {
            "source_name": "Mobile phone products",
            "aliases": ["mobile phone market", "mobile phone"],
            "products": ["mobile phones", "mobile phone software and hardware products"],
            "description": "UTime filing text references mobile phone products and third-party software providers in the mobile phone market.",
        },
        {
            "source_name": "Health and wellness products",
            "aliases": ["healthcare products", "health and wellness"],
            "products": ["healthcare devices", "health and wellness products"],
            "description": "UTime filing text references healthcare, health, and wellness products as part of its business evolution.",
        },
    ],
    "FCUV": [
        {
            "source_name": "LED and IoT Installation Services",
            "aliases": ["LED and IoT Installation Services", "AVX and Smart AVX"],
            "products": ["LED installation systems", "audio/video systems", "lighting control and automation systems"],
            "description": "Focus Universal describes LED and IoT installation services through AVX and Smart AVX.",
        },
        {
            "source_name": "IoT instrumentation and sensor products",
            "aliases": ["Ubiquitor", "Universal Smart Instrumentation Platform", "digital sensor products"],
            "products": ["Ubiquitor device", "Universal Smart Instrumentation Platform", "horticultural sensors"],
            "description": "Focus Universal describes universal instrumentation, sensor, and IoT products including Ubiquitor and digital sensors.",
        },
    ],
    "MCHP": [
        {
            "source_name": "Semiconductor products",
            "aliases": ["semiconductor products segment"],
            "products": ["microcontrollers", "analog and interface devices", "timing devices", "wired and wireless connectivity devices"],
            "description": "Microchip describes semiconductor products including mixed-signal microcontrollers, development tools, analog, interface, timing, connectivity, and memory products.",
        },
        {
            "source_name": "Technology licensing",
            "aliases": ["technology licensing"],
            "products": ["technology licensing arrangements", "semiconductor IP licensing"],
            "description": "Microchip describes technology licensing as its other operating segment.",
        },
    ],
    "ERIC": [
        {
            "source_name": "Networks",
            "aliases": ["segments: Networks", "Networks, Cloud Software and Services"],
            "products": ["mobile network equipment", "programmable radio networks", "energy-efficient network systems"],
            "description": "Ericsson describes Networks as part of its mobile connectivity portfolio for communications service providers.",
        },
        {
            "source_name": "Cloud Software and Services",
            "aliases": ["Cloud Software and Services"],
            "products": ["cloud network software", "telecom software and services"],
            "description": "Ericsson describes Cloud Software and Services as part of its connectivity portfolio.",
        },
        {
            "source_name": "Enterprise",
            "aliases": ["Enterprise (which includes Global Communications Platform", "private 5G networks"],
            "products": ["global communications platform", "wireless WAN products", "private 5G network products"],
            "description": "Ericsson describes Enterprise as including global communications platform, wireless wide-area networks, and private 5G networks.",
        },
    ],
    "MTSI": [
        {
            "source_name": "Industrial and Defense",
            "aliases": ["Industrial and Defense", "I&D"],
            "products": ["RF and microwave products", "compound semiconductor products"],
            "description": "MACOM describes differentiated semiconductor products and solutions for industrial and defense customers.",
        },
        {
            "source_name": "Data Center",
            "aliases": ["Data Center"],
            "products": ["data center semiconductor products", "high-speed analog and mixed-signal products"],
            "description": "MACOM describes semiconductor products and solutions for data center customers.",
        },
        {
            "source_name": "Telecommunications",
            "aliases": ["Telecommunications", "Telecom"],
            "products": ["telecom RF products", "microwave and millimeterwave products"],
            "description": "MACOM describes semiconductor products and solutions for telecommunications customers.",
        },
    ],
    "FTV": [
        {
            "source_name": "Intelligent Operating Solutions",
            "aliases": ["Intelligent Operating Solutions"],
            "products": ["advanced instrumentation", "workflow software", "connected worker safety products"],
            "description": "Fortive describes Intelligent Operating Solutions as advanced instrumentation, software, and services for mission-critical workflows.",
        },
        {
            "source_name": "Advanced Healthcare Solutions",
            "aliases": ["Advanced Healthcare Solutions"],
            "products": ["healthcare instrumentation", "healthcare workflow products"],
            "description": "Fortive describes Advanced Healthcare Solutions as one of its two strategic segments.",
        },
    ],
    "SWKS": [
        {
            "source_name": "Analog and mixed-signal semiconductor products",
            "aliases": ["analog and mixed-signal semiconductor", "product portfolio"],
            "products": ["radio-frequency front-end products", "filters", "advanced integrated modules", "passive devices"],
            "description": "Skyworks describes analog and mixed-signal products, filters, passive devices, and advanced integrated RF modules for OEM customers.",
        }
    ],
    "LIDR": [
        {
            "source_name": "Vehicle autonomy and ADAS lidar",
            "aliases": ["vehicle autonomy", "advanced driver-assistance systems", "ADAS"],
            "products": ["4Sight lidar systems", "adaptive lidar sensing products"],
            "description": "AEye describes lidar systems for vehicle autonomy and advanced driver-assistance applications.",
        },
        {
            "source_name": "Robotic vision and non-automotive lidar",
            "aliases": ["robotic vision", "Non-Automotive applications"],
            "products": ["robotic vision lidar", "industrial lidar sensing products"],
            "description": "AEye describes physical AI sensing for robotic vision and non-automotive applications.",
        },
    ],
    "OCC": [
        {
            "source_name": "Enterprise connectivity products",
            "aliases": ["enterprise connectivity products"],
            "products": ["fiber optic cables", "copper connectivity products", "data center cabling products"],
            "description": "Optical Cable describes enterprise connectivity products for data communications, enterprise, and data center use.",
        },
        {
            "source_name": "Harsh environment and specialty connectivity products",
            "aliases": ["Harsh Environment and Specialty Connectivity Products"],
            "products": ["harsh-environment fiber optic cables", "specialty connectivity products"],
            "description": "Optical Cable describes harsh-environment and specialty connectivity products.",
        },
        {
            "source_name": "Residential and passive optical LAN products",
            "aliases": ["Residential Products", "Passive Optical LAN"],
            "products": ["residential datacom cabling products", "passive optical LAN enclosures and modules"],
            "description": "Optical Cable describes residential datacom cabling and connectivity products for passive optical LAN installations.",
        },
    ],
}


def build_revenue_product_map() -> dict[str, Any]:
    """Build a company-level map of top revenue sources and important products."""
    if revenue_helpers.pd is None:
        raise RuntimeError("pandas is required to parse filing HTML tables for revenue/product mapping.")

    configure_revenue_helper_patterns()
    full = load_json(FULL_OUTPUT_PATH)
    sec_inventory = load_json(SEC_FILING_INVENTORY_PATH)
    sec_records = {
        record["ticker"].upper(): record
        for record in sec_inventory.get("companies", [])
        if record.get("ticker")
    }
    products_by_company = {
        product["company_id"]: product
        for product in full.get("products", [])
    }
    manual_overrides = load_manual_overrides()

    company_records = []
    review_items = []
    for profile in full.get("company_profiles", []):
        product = products_by_company[profile["company_id"]]
        ticker = profile["ticker"].upper()
        sec_record = sec_records.get(ticker)
        filing = select_primary_filing(sec_record)
        filing_text = load_filing_text(filing) if filing else ""
        company_record = build_company_record_from_filing(profile, product, filing, filing_text)
        company_record = apply_manual_override(company_record, manual_overrides.get(ticker))
        company_records.append(company_record)
        if company_record["review_priority"] != "none":
            review_items.append(build_review_item(company_record))

    payload = {
        "map_id": "electronic_components_revenue_product_map_v1",
        "status": "generated_for_review",
        "source_policy": (
            "Parse cached official filing HTML tables for revenue, net-sales, product, segment, or end-market disclosures. "
            "If no usable table exists, look for conservative ticker-level business-line/product phrases in cached official filing text. "
            "If neither layer finds source-backed context, keep a low-confidence product-lane fallback instead of inventing revenue. "
            "If review/revenue_product_manual_overrides.json exists, analyst-filled revenue/product sources override the machine-generated record for that ticker."
        ),
        "company_count": len(company_records),
        "source_count": sum(len(record["top_revenue_sources"]) for record in company_records),
        "status_counts": count_values(company_records, "revenue_context_status"),
        "companies_with_numeric_revenue_sources": sum(
            1
            for record in company_records
            if any(source.get("revenue") is not None for source in record["top_revenue_sources"])
        ),
        "companies_with_percentage_revenue_sources": sum(
            1
            for record in company_records
            if any(source.get("revenue_percent") is not None for source in record["top_revenue_sources"])
        ),
        "companies_with_heuristic_fallback": sum(
            1 for record in company_records if record["revenue_context_status"] == "heuristic_lane_fallback"
        ),
        "companies_with_source_backed_text_extraction": sum(
            1 for record in company_records if record["revenue_context_status"] == "source_backed_text_extraction"
        ),
        "companies_with_manual_overrides": sum(
            1 for record in company_records if record.get("manual_override_status") == "applied"
        ),
        "manual_override_decision_counts": count_values(
            [
                record
                for record in company_records
                if record.get("manual_override_status") == "applied"
            ],
            "manual_decision",
        ),
        "company_records": company_records,
    }

    write_json(REVENUE_PRODUCT_MAP_JSON_PATH, payload)
    write_csv(REVENUE_PRODUCT_MAP_CSV_PATH, [csv_row(record) for record in company_records], CSV_FIELDS)
    write_json(REVENUE_PRODUCT_REVIEW_PATH, {"review_count": len(review_items), "items": review_items})
    write_augmented_app_payload(payload, review_items)
    return payload


def configure_revenue_helper_patterns() -> None:
    """Tune the generic table parser for Electronic Components terminology."""
    revenue_helpers.SOURCE_TABLE_PATTERN = ELECTRONIC_SOURCE_TABLE_PATTERN
    revenue_helpers.SOURCE_LABEL_HINT_PATTERN = ELECTRONIC_SOURCE_LABEL_HINT_PATTERN
    revenue_helpers.GEOGRAPHIC_LABELS = revenue_helpers.GEOGRAPHIC_LABELS | ELECTRONIC_GEOGRAPHIC_LABELS


def load_manual_overrides() -> dict[str, dict[str, Any]]:
    """Load analyst-filled revenue/product overrides when available."""
    if not REVENUE_MANUAL_OVERRIDES_JSON_PATH.exists():
        return {}
    payload = load_json(REVENUE_MANUAL_OVERRIDES_JSON_PATH)
    return {
        record["ticker"].upper(): record
        for record in payload.get("records", [])
        if record.get("ticker")
    }


def apply_manual_override(
    company_record: dict[str, Any],
    override: dict[str, Any] | None,
) -> dict[str, Any]:
    """Apply one manual override to an auto-generated company record."""
    if not override:
        company_record["manual_override_status"] = "not_applicable"
        return company_record

    decision = override.get("manual_decision", "")
    manual_sources = override.get("top_revenue_sources", [])
    record = dict(company_record)
    record["auto_revenue_context_status"] = company_record.get("revenue_context_status", "")
    record["auto_top_revenue_sources"] = company_record.get("top_revenue_sources", [])
    record["manual_override_status"] = "applied"
    record["manual_decision"] = decision
    record["manual_override_source_file"] = override.get("source_file", "")
    record["manual_override_source_sheet"] = override.get("source_sheet", "")
    record["manual_reviewer"] = override.get("reviewer", "")
    record["manual_reviewed_at"] = override.get("reviewed_at", "")
    record["manual_notes"] = override.get("notes", "")
    record["manual_source_urls"] = override.get("source_urls", "")
    record["manual_verification_status"] = override.get("verification_status", "")
    record["manual_confidence"] = override.get("manual_confidence", "")
    record["manual_qa_action"] = override.get("qa_action", "")
    record["manual_second_pass_check"] = override.get("second_pass_check", "")

    if manual_sources:
        record["top_revenue_sources"] = [
            normalize_manual_source_for_map(
                source,
                rank=index + 1,
                product_lane=record.get("product_lane", ""),
                product_lane_label=record.get("product_lane_label", ""),
            )
            for index, source in enumerate(manual_sources[:3])
        ]

    if decision in {"replace", "revise"}:
        record["revenue_context_status"] = "manual_override_replace"
        record["review_priority"] = "none"
        record["review_reason"] = ""
    elif decision in {"keep_current", "keep"}:
        record["revenue_context_status"] = "manual_review_keep_current"
        record["review_priority"] = "none"
        record["review_reason"] = ""
    elif decision == "needs_more_research":
        if override.get("clear_current_sources"):
            record["top_revenue_sources"] = []
        record["revenue_context_status"] = "manual_needs_more_research"
        record["review_priority"] = "medium"
        if override.get("clear_current_sources"):
            record["review_reason"] = (
                "Manual review marked this item as needing more research and removed an unreliable machine-extracted source."
            )
        else:
            record["review_reason"] = "Manual review marked this revenue/product mapping as needing more research."
    elif decision == "reject":
        record["top_revenue_sources"] = []
        record["revenue_context_status"] = "manual_review_reject"
        record["review_priority"] = "none"
        record["review_reason"] = ""
    else:
        record["revenue_context_status"] = "manual_override_unrecognized_decision"
        record["review_priority"] = "medium"
        record["review_reason"] = f"Manual override has unrecognized decision: {decision}."
    return record


def normalize_manual_source_for_map(
    source: dict[str, Any],
    *,
    rank: int,
    product_lane: str,
    product_lane_label: str,
) -> dict[str, Any]:
    """Normalize an override source for the revenue/product map."""
    normalized = dict(source)
    normalized["rank"] = rank
    normalized["extraction_method"] = source.get("extraction_method", "manual_revenue_product_override")
    normalized["confidence"] = source.get("confidence", "manual_reviewed")
    normalized["revenue_known"] = source.get("revenue") is not None or source.get("revenue_percent") is not None
    normalized["important_products"] = source.get("important_products", [])
    normalized["important_product_records"] = [
        align_product_record_to_company_lane(
            record,
            product_lane=product_lane,
            product_lane_label=product_lane_label,
        )
        for record in source.get("important_product_records", [])
    ]
    normalized["evidence"] = source.get("evidence", [])
    normalized["review_note"] = source.get("review_note", "Manual revenue/product override from analyst-filled workbook.")
    return normalized


def align_product_record_to_company_lane(
    product_record: dict[str, Any],
    *,
    product_lane: str,
    product_lane_label: str,
) -> dict[str, Any]:
    """Keep older manual product records aligned with the current company lane."""
    aligned = dict(product_record)
    if product_lane:
        aligned["product_lane"] = product_lane
    if product_lane_label:
        aligned["product_lane_label"] = product_lane_label
    return aligned


def build_company_record_from_filing(
    profile: dict[str, Any],
    product: dict[str, Any],
    filing: dict[str, Any] | None,
    filing_text: str,
) -> dict[str, Any]:
    """Build one company record by parsing filing tables and falling back to lane context."""
    candidates = filter_electronic_candidates(
        revenue_helpers.extract_revenue_candidates(profile, filing),
        profile,
    )
    if candidates:
        sources = [
            candidate_to_source_record(candidate, profile, product, filing, filing_text, rank=index + 1)
            for index, candidate in enumerate(candidates[:3])
        ]
        status = "source_backed_table_extraction"
        review_priority = "medium" if len(sources) < 2 else "none"
        review_reason = "" if len(sources) >= 2 else "Only one usable revenue-source row was extracted from filing tables."
    elif text_sources := build_text_source_records(profile, product, filing, filing_text):
        sources = text_sources
        status = "source_backed_text_extraction"
        review_priority = "medium" if len(sources) < 2 else "low"
        review_reason = (
            "Source-backed business-line/product text was found in the filing, but no source-level revenue amount was extracted."
        )
    else:
        sources = [fallback_source_record(profile, product, filing, filing_text)]
        status = "heuristic_lane_fallback"
        review_priority = "medium"
        review_reason = "No usable revenue-source table was extracted; source uses product-lane fallback and needs later revenue parsing."

    return {
        "company_id": profile["company_id"],
        "ticker": profile["ticker"].upper(),
        "company_name": profile["company_name"],
        "comparison_scope": profile["comparison_scope"],
        "product_lane": product["product_lane"],
        "product_lane_label": product["product_lane_label"],
        "revenue_context_status": status,
        "annual_filing_source_id": filing.get("source_id", "") if filing else "",
        "annual_filing_form_type": filing.get("form_type", "") if filing else "",
        "annual_filing_date": filing.get("filing_date", "") if filing else "",
        "top_revenue_sources": sources,
        "review_priority": review_priority,
        "review_reason": review_reason,
    }


def filter_electronic_candidates(
    candidates: list[dict[str, Any]],
    profile: dict[str, Any],
) -> list[dict[str, Any]]:
    """Remove rows that are clearly geography, customer concentration, or financial consolidation noise."""
    filtered = []
    seen = set()
    for candidate in candidates:
        label = clean_source_label(candidate.get("source_name", ""))
        normalized = normalize_label(label)
        if not normalized:
            continue
        if normalized == normalize_label(profile["company_name"]):
            continue
        if normalized in ELECTRONIC_GEOGRAPHIC_LABELS:
            continue
        if ELECTRONIC_BAD_SOURCE_LABEL_PATTERN.search(normalized):
            continue
        if re.search(r"\b(?:total|net)\b", normalized) and not re.search(r"net sales|net revenue", normalized):
            continue
        compact = re.sub(r"\s+segment$", "", normalized).strip()
        if compact in seen:
            continue
        seen.add(compact)
        cleaned_candidate = dict(candidate)
        cleaned_candidate["source_name"] = label
        filtered.append(cleaned_candidate)
    return filtered


def clean_source_label(value: str) -> str:
    """Clean source labels that are valid rows but carry table scaffolding words."""
    label = normalize_text(str(value or ""))
    label = re.sub(r"^reportable\s+segment\s*[-:]\s*", "", label, flags=re.IGNORECASE)
    label = re.sub(r"\s+segment$", "", label, flags=re.IGNORECASE)
    return label.strip()


def build_text_source_records(
    profile: dict[str, Any],
    product: dict[str, Any],
    filing: dict[str, Any] | None,
    filing_text: str,
) -> list[dict[str, Any]]:
    """Extract conservative source-backed product/revenue context from filing prose."""
    if not filing or not filing_text:
        return []
    ticker = profile["ticker"].upper()
    rules = TEXT_SOURCE_RULES.get(ticker, [])
    sources = []
    seen = set()
    for rule in rules:
        match = text_rule_match(rule, filing_text)
        if not match:
            continue
        source_name = rule["source_name"]
        normalized = normalize_label(source_name)
        if normalized in seen:
            continue
        seen.add(normalized)
        sources.append(
            text_rule_to_source_record(
                rule,
                match,
                profile,
                product,
                filing,
                filing_text,
                rank=len(sources) + 1,
            )
        )
        if len(sources) == 3:
            break
    return sources


def text_rule_match(rule: dict[str, Any], filing_text: str) -> dict[str, Any] | None:
    """Return the first matched source phrase for a text extraction rule."""
    aliases = unique_values([rule["source_name"], *rule.get("aliases", [])])
    for alias in aliases:
        index = phrase_find(filing_text, alias)
        if index != -1:
            return {"matched_term": alias, "index": index}
    return None


def text_rule_to_source_record(
    rule: dict[str, Any],
    match: dict[str, Any],
    profile: dict[str, Any],
    product: dict[str, Any],
    filing: dict[str, Any],
    filing_text: str,
    *,
    rank: int,
) -> dict[str, Any]:
    """Convert a matched text rule into a normalized source record."""
    evidence = text_source_evidence(rule, match, filing, filing_text)
    product_records = [
        text_product_record(profile, product, rule, product_name, evidence)
        for product_name in rule.get("products", [])
    ]
    if not product_records:
        product_records = [text_product_record(profile, product, rule, rule["source_name"], evidence)]
    return {
        "rank": rank,
        "source_name": rule["source_name"],
        "revenue": None,
        "revenue_currency": "",
        "revenue_unit": "",
        "revenue_percent": None,
        "revenue_known": False,
        "revenue_display": "",
        "extraction_method": "source_backed_text_segment_extraction",
        "confidence": "medium",
        "important_products": [record["product_name"] for record in product_records],
        "important_product_records": product_records,
        "evidence": [evidence] if evidence else [],
        "review_note": (
            "Business-line or product context was found in official filing text. "
            "Revenue amount was not extracted from a structured table."
        ),
    }


def text_product_record(
    profile: dict[str, Any],
    product: dict[str, Any],
    rule: dict[str, Any],
    product_name: str,
    evidence: dict[str, Any],
) -> dict[str, Any]:
    """Build one product record from a source-backed text rule."""
    context = " ".join(
        [
            rule.get("description", ""),
            product_name,
            evidence.get("snippet", ""),
        ]
    )
    return {
        "product_id": stable_id(profile["ticker"], rule["source_name"], product_name, product["product_lane"]),
        "product_name": product_name,
        "product_description": (
            f"{product_name} is captured under {rule['source_name']} for {profile['company_name']}. "
            f"{rule.get('description', '').strip()} "
            f"The pipeline maps the product context to {product['product_lane_label']}."
        ).strip(),
        "product_lane": product["product_lane"],
        "product_lane_label": product["product_lane_label"],
        "matched_terms": matched_product_terms(product, context),
        "evidence": [evidence] if evidence else [],
    }


def text_source_evidence(
    rule: dict[str, Any],
    match: dict[str, Any],
    filing: dict[str, Any],
    filing_text: str,
) -> dict[str, Any]:
    """Build evidence for a filing-prose source extraction."""
    index = match["index"]
    return {
        "source_id": filing["source_id"],
        "local_text_path": filing["local_text_path"],
        "evidence_role": "revenue_source_text_segment",
        "matched_term": match["matched_term"],
        "matched_anchor": anchor_phrase(filing_text, index),
        "match_level": "source_backed_text_segment_extraction",
        "snippet": short_snippet(filing_text, index),
        "rule_source_name": rule["source_name"],
    }


def candidate_to_source_record(
    candidate: dict[str, Any],
    profile: dict[str, Any],
    product: dict[str, Any],
    filing: dict[str, Any] | None,
    filing_text: str,
    *,
    rank: int,
) -> dict[str, Any]:
    """Convert an extracted table candidate into a normalized revenue-source record."""
    evidence = candidate_evidence(candidate, filing, filing_text)
    product_record = derived_product_record(profile, product, candidate, evidence)
    confidence = "high" if candidate.get("revenue") is not None or candidate.get("revenue_percent") is not None else "medium"
    return {
        "rank": rank,
        "source_name": candidate["source_name"],
        "revenue": candidate.get("revenue"),
        "revenue_currency": candidate.get("revenue_currency", ""),
        "revenue_unit": candidate.get("revenue_unit", ""),
        "revenue_percent": candidate.get("revenue_percent"),
        "revenue_known": candidate.get("revenue") is not None or candidate.get("revenue_percent") is not None,
        "revenue_display": revenue_display(candidate),
        "extraction_method": candidate.get("extraction_method", ""),
        "confidence": confidence,
        "important_products": [product_record["product_name"]],
        "important_product_records": [product_record],
        "evidence": [evidence] if evidence else [],
        "review_note": (
            "Revenue source was extracted from a filing table. Product mapping is derived from source row context "
            "and the existing Electronic Components product lane."
        ),
    }


def fallback_source_record(
    profile: dict[str, Any],
    product: dict[str, Any],
    filing: dict[str, Any] | None,
    filing_text: str,
) -> dict[str, Any]:
    """Build a conservative fallback when no revenue table is usable."""
    evidence = fallback_evidence(product, filing, filing_text)
    source_name = product["product_lane_label"]
    candidate = {
        "source_name": source_name,
        "description": product.get("description", ""),
        "row_text": evidence.get("snippet", ""),
    }
    product_record = derived_product_record(profile, product, candidate, evidence)
    return {
        "rank": 1,
        "source_name": source_name,
        "revenue": None,
        "revenue_currency": "",
        "revenue_unit": "",
        "revenue_percent": None,
        "revenue_known": False,
        "revenue_display": "",
        "extraction_method": "heuristic_lane_fallback",
        "confidence": "low",
        "important_products": [product_record["product_name"]],
        "important_product_records": [product_record],
        "evidence": [evidence] if evidence else [],
        "review_note": "No source-level revenue table was extracted; this is a product-lane fallback for search continuity.",
    }


def derived_product_record(
    profile: dict[str, Any],
    product: dict[str, Any],
    candidate: dict[str, Any],
    evidence: dict[str, Any],
) -> dict[str, Any]:
    """Build one important-product record under a revenue source."""
    source_name = candidate["source_name"]
    product_name = f"{source_name} {product['product_family']} offerings"
    description_parts = [
        f"{source_name} is mapped as a revenue source or business line for {profile['company_name']}.",
        f"The pipeline maps it to {product['product_lane_label']}.",
    ]
    if candidate.get("description"):
        description_parts.append(f"Source context: {candidate['description']}.")
    elif evidence.get("snippet"):
        description_parts.append(f"Evidence context: {trim_words(evidence['snippet'], 28)}")
    return {
        "product_id": stable_id(profile["ticker"], source_name, product["product_lane"]),
        "product_name": product_name,
        "product_description": " ".join(description_parts),
        "product_lane": product["product_lane"],
        "product_lane_label": product["product_lane_label"],
        "matched_terms": matched_product_terms(product, candidate.get("row_text", "") + " " + candidate.get("description", "")),
        "evidence": [evidence] if evidence else [],
    }


def candidate_evidence(
    candidate: dict[str, Any],
    filing: dict[str, Any] | None,
    filing_text: str,
) -> dict[str, Any]:
    """Build evidence for an extracted table row."""
    if not filing:
        return {}
    source_name = candidate["source_name"]
    index = case_insensitive_find(filing_text, source_name)
    if index == -1:
        description = candidate.get("description", "")
        index = case_insensitive_find(filing_text, description[:60]) if description else -1
    if index == -1:
        index = 0
    return {
        "source_id": filing["source_id"],
        "local_text_path": filing["local_text_path"],
        "evidence_role": "revenue_source_table_row",
        "matched_term": source_name,
        "matched_anchor": anchor_phrase(filing_text, index) if filing_text else source_name,
        "match_level": candidate.get("extraction_method", "html_revenue_table_row"),
        "snippet": candidate.get("row_text", "")[:600] or short_snippet(filing_text, index),
    }


def fallback_evidence(
    product: dict[str, Any],
    filing: dict[str, Any] | None,
    filing_text: str,
) -> dict[str, Any]:
    """Use existing product evidence as fallback evidence."""
    if product.get("evidence"):
        evidence = dict(product["evidence"][0])
        evidence["evidence_role"] = "revenue_source_lane_fallback"
        return evidence
    if not filing:
        return {}
    index = 0
    return {
        "source_id": filing["source_id"],
        "local_text_path": filing["local_text_path"],
        "evidence_role": "revenue_source_lane_fallback",
        "matched_term": product["product_lane_label"],
        "matched_anchor": anchor_phrase(filing_text, index) if filing_text else "",
        "match_level": "heuristic_lane_fallback",
        "snippet": short_snippet(filing_text, index) if filing_text else "",
    }


def matched_product_terms(product: dict[str, Any], context: str) -> list[str]:
    """Return matched product terms from source row context and lane metadata."""
    terms = []
    context_lower = context.lower()
    for term in LANE_EVIDENCE_TERMS.get(product["product_lane"], []):
        if term.lower() in context_lower:
            terms.append(term)
    terms.extend(product.get("technology_tags", [])[:4])
    return unique_values(terms)[:8]


def revenue_display(source: dict[str, Any]) -> str:
    """Render revenue or revenue percent compactly."""
    revenue = source.get("revenue")
    if revenue is not None:
        currency = source.get("revenue_currency", "")
        unit = source.get("revenue_unit", "")
        value = f"{revenue:,.0f}" if isinstance(revenue, (int, float)) else str(revenue)
        return " ".join(part for part in [currency, value, unit] if part).strip()
    percent = source.get("revenue_percent")
    if percent is not None:
        return f"{percent:g}% of revenue"
    return ""


def csv_row(record: dict[str, Any]) -> dict[str, str]:
    """Flatten one company record for CSV review."""
    sources = record["top_revenue_sources"]
    row = {
        "ticker": record["ticker"],
        "company_name": record["company_name"],
        "revenue_context_status": record["revenue_context_status"],
        "source_count": str(len(sources)),
        "top_revenue_sources": " ; ".join(source_summary(source) for source in sources),
        "review_priority": record["review_priority"],
        "review_reason": record["review_reason"],
    }
    for index in range(3):
        source = sources[index] if index < len(sources) else {}
        prefix = f"source_{index + 1}"
        row[f"{prefix}_name"] = source.get("source_name", "")
        row[f"{prefix}_revenue"] = source.get("revenue_display", "")
        row[f"{prefix}_percent"] = source.get("revenue_percent_display", "") or str(source.get("revenue_percent", "") or "")
        row[f"{prefix}_products"] = " | ".join(source.get("important_products", []))
        row[f"{prefix}_product_descriptions"] = " | ".join(
            product_record.get("product_description", "")
            for product_record in source.get("important_product_records", [])
        )
    return row


def source_summary(source: dict[str, Any]) -> str:
    """Compact source summary for CSV."""
    display = source.get("revenue_display", "")
    suffix = f" ({display})" if display else ""
    return f"#{source['rank']} {source['source_name']}{suffix}"


def build_review_item(record: dict[str, Any]) -> dict[str, Any]:
    """Build review item for low-confidence revenue/product mappings."""
    return {
        "review_id": stable_id("review_revenue_product_map", record["ticker"]),
        "review_type": "revenue_product_map_review",
        "priority": record["review_priority"],
        "ticker": record["ticker"],
        "company_name": record["company_name"],
        "revenue_context_status": record["revenue_context_status"],
        "reason": record["review_reason"],
    }


def write_augmented_app_payload(payload: dict[str, Any], review_items: list[dict[str, Any]]) -> None:
    """Add revenue/product map summary to the app payload."""
    if not APP_PAYLOAD_PATH.exists():
        return
    app_payload = load_json(APP_PAYLOAD_PATH)
    app_payload["revenue_product_map"] = {
        "map_id": payload["map_id"],
        "summary": {
            "company_count": payload["company_count"],
            "source_count": payload["source_count"],
            "status_counts": payload["status_counts"],
            "companies_with_numeric_revenue_sources": payload["companies_with_numeric_revenue_sources"],
            "companies_with_percentage_revenue_sources": payload["companies_with_percentage_revenue_sources"],
            "companies_with_heuristic_fallback": payload["companies_with_heuristic_fallback"],
            "companies_with_source_backed_text_extraction": payload.get("companies_with_source_backed_text_extraction", 0),
            "companies_with_manual_overrides": payload.get("companies_with_manual_overrides", 0),
            "manual_override_decision_counts": payload.get("manual_override_decision_counts", {}),
            "review_count": len(review_items),
        },
        "outputs": {
            "revenue_product_map": str(REVENUE_PRODUCT_MAP_JSON_PATH.relative_to(BASE_DIR)),
            "revenue_product_map_csv": str(REVENUE_PRODUCT_MAP_CSV_PATH.relative_to(BASE_DIR)),
            "review_queue": str(REVENUE_PRODUCT_REVIEW_PATH.relative_to(BASE_DIR)),
        },
    }
    write_json(APP_PAYLOAD_PATH, app_payload)


def case_insensitive_find(text: str, term: str) -> int:
    """Find term case-insensitively."""
    if not term:
        return -1
    return text.lower().find(term.lower())


def phrase_find(text: str, phrase: str) -> int:
    """Find a source phrase while avoiding accidental substring matches for short aliases."""
    clean = str(phrase or "").strip()
    if not clean:
        return -1
    if len(clean) <= 4 or clean.isupper():
        match = re.search(r"(?<![A-Za-z0-9])" + re.escape(clean) + r"(?![A-Za-z0-9])", text, re.IGNORECASE)
        return match.start() if match else -1
    return case_insensitive_find(text, clean)


def trim_words(text: str, max_words: int) -> str:
    """Trim text to a readable fragment."""
    words = normalize_text(text).split()
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words]) + "..."


def normalize_text(value: str) -> str:
    """Normalize whitespace."""
    return re.sub(r"\s+", " ", value or "").strip()


def normalize_label(value: str) -> str:
    """Normalize labels for filtering and dedupe."""
    return re.sub(r"\s+", " ", str(value or "").lower()).strip(" -*:")


def unique_values(values: list[str]) -> list[str]:
    """Return unique non-empty strings in first-seen order."""
    output = []
    seen = set()
    for value in values:
        clean = str(value or "").strip()
        if clean and clean not in seen:
            seen.add(clean)
            output.append(clean)
    return output


def count_values(records: list[dict[str, Any]], field: str) -> dict[str, int]:
    """Count field values."""
    counts: dict[str, int] = {}
    for record in records:
        value = record.get(field, "")
        counts[value] = counts.get(value, 0) + 1
    return dict(sorted(counts.items()))


def load_json(path: Path) -> dict[str, Any]:
    """Load JSON."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write JSON with stable formatting."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def write_csv(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    """Write CSV rows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    return parser.parse_args()


def main() -> None:
    parse_args()
    payload = build_revenue_product_map()
    print("Electronic Components revenue/product map written.")
    print("Company count:", payload["company_count"])
    print("Revenue source count:", payload["source_count"])
    print("Status counts:", payload["status_counts"])
    print("Heuristic fallback companies:", payload["companies_with_heuristic_fallback"])
    print("Output:", str(REVENUE_PRODUCT_MAP_JSON_PATH.relative_to(BASE_DIR)))


if __name__ == "__main__":
    main()
