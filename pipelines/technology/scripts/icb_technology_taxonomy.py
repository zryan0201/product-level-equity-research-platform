"""ICB v5.0 Technology taxonomy helpers and pipeline scaffold builders."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parents[1]
TAXONOMY_PATH = BASE_DIR / "data" / "taxonomy" / "icb_technology_v5_2026.json"
TECHNOLOGY_OUTPUT_DIR = BASE_DIR / "data" / "processed" / "technology"
SUBSECTOR_OUTPUT_DIR = TECHNOLOGY_OUTPUT_DIR / "subsectors"
SUBSECTOR_REGISTRY_PATH = TECHNOLOGY_OUTPUT_DIR / "subsector_pipeline_registry.json"
MASTER_SCAFFOLD_PATH = TECHNOLOGY_OUTPUT_DIR / "technology_master_pipeline_scaffold.json"
TECHNOLOGY_WORKSPACE_DIR = BASE_DIR / "technology"
TECHNOLOGY_WORKSPACE_MASTER_DIR = TECHNOLOGY_WORKSPACE_DIR / "master"
TECHNOLOGY_WORKSPACE_SECTORS_DIR = TECHNOLOGY_WORKSPACE_DIR / "sectors"
TECHNOLOGY_WORKSPACE_REGISTRY_PATH = TECHNOLOGY_WORKSPACE_DIR / "registry.json"
TECHNOLOGY_WORKSPACE_README_PATH = TECHNOLOGY_WORKSPACE_DIR / "README.md"

EXPECTED_LEVELS = ["Industry", "Supersector", "Sector", "Subsector"]
SHARED_OUTPUT_CONTRACT = [
    "taxonomy_record",
    "company_universe",
    "source_inventory",
    "company_profiles",
    "segments",
    "products",
    "product_tags",
    "comparison_records",
    "ranked_companies",
    "review_queue",
    "evidence_index",
]
PIPELINE_STAGES = [
    {
        "stage_id": "taxonomy_scope",
        "description": "Resolve the ICB node, inclusion rules, exclusions, and neighboring subsectors before extracting companies.",
    },
    {
        "stage_id": "company_universe",
        "description": "Build an eligible public-company universe for the subsector using official classification, filings, and curated review seeds.",
    },
    {
        "stage_id": "source_discovery",
        "description": "Collect official company, SEC, investor, product, and documentation sources.",
    },
    {
        "stage_id": "company_extraction",
        "description": "Extract company profile, operating segments, products, product families, deployment contexts, and use cases.",
    },
    {
        "stage_id": "subsector_comparison",
        "description": "Compare products within the subsector first, then flag adjacent-sector comparisons separately.",
    },
    {
        "stage_id": "review_packaging",
        "description": "Publish confidence scores, analyst notes, review queues, and source evidence.",
    },
]


def load_taxonomy(path: Path = TAXONOMY_PATH) -> dict[str, Any]:
    """Load the machine-readable ICB Technology taxonomy."""
    with path.open("r", encoding="utf-8") as handle:
        taxonomy = json.load(handle)
    validate_taxonomy(taxonomy)
    return taxonomy


def validate_taxonomy(taxonomy: dict[str, Any]) -> None:
    """Validate the shallow taxonomy contract used by the mapping pipeline."""
    missing = [
        key
        for key in (
            "standard_name",
            "standard_version",
            "publication_date",
            "scope",
            "levels",
            "nodes",
        )
        if key not in taxonomy
    ]
    if missing:
        raise ValueError(f"Taxonomy is missing required keys: {', '.join(missing)}")

    if taxonomy["levels"] != EXPECTED_LEVELS:
        raise ValueError(
            "Taxonomy levels must be exactly: " + ", ".join(EXPECTED_LEVELS)
        )

    nodes = taxonomy["nodes"]
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("Taxonomy nodes must be a non-empty list.")

    required_node_keys = {"code", "label", "level_name", "parent_code", "definition"}
    node_by_code = {}
    for node in nodes:
        missing_node_keys = sorted(required_node_keys - set(node))
        if missing_node_keys:
            raise ValueError(
                f"Taxonomy node is missing required keys: {', '.join(missing_node_keys)}"
            )
        code = clean_text(node["code"])
        if code in node_by_code:
            raise ValueError(f"Duplicate taxonomy code: {code}")
        node_by_code[code] = node

    for node in nodes:
        code = clean_text(node["code"])
        parent_code = clean_text(node["parent_code"])
        level_name = clean_text(node["level_name"])
        definition = clean_text(node["definition"])

        if level_name not in EXPECTED_LEVELS:
            raise ValueError(f"{code} has unsupported level_name: {level_name}")
        if level_name != "Industry" and parent_code not in node_by_code:
            raise ValueError(f"{code} references missing parent_code: {parent_code}")
        if level_name == "Subsector" and not definition:
            raise ValueError(f"{code} is a subsector and must have a definition.")


def build_subsector_pipeline_registry(taxonomy: dict[str, Any]) -> dict[str, Any]:
    """Build one registry entry per ICB Technology subsector."""
    subsectors = get_subsector_nodes(taxonomy)
    return {
        "standard_name": taxonomy["standard_name"],
        "standard_full_name": taxonomy.get("standard_full_name", ""),
        "standard_version": taxonomy["standard_version"],
        "publication_date": taxonomy["publication_date"],
        "industry_code": taxonomy["scope"]["industry_code"],
        "industry_label": taxonomy["scope"]["industry_label"],
        "source_title": taxonomy.get("source_title", ""),
        "taxonomy_source_path": str(TAXONOMY_PATH.relative_to(BASE_DIR)),
        "strategy": "Use one shared core pipeline with one config/profile per ICB subsector, then merge each subsector output into the Technology master pipeline.",
        "strict_scope_note": taxonomy["scope"].get("scope_note", ""),
        "shared_output_contract": SHARED_OUTPUT_CONTRACT,
        "subsector_pipeline_count": len(subsectors),
        "subsector_pipelines": [
            build_registry_entry(node, taxonomy)
            for node in subsectors
        ],
    }


def build_registry_entry(node: dict[str, Any], taxonomy: dict[str, Any]) -> dict[str, Any]:
    """Build a compact registry row for one subsector pipeline."""
    code = node["code"]
    pipeline_id = pipeline_id_for_node(node)
    return {
        "pipeline_id": pipeline_id,
        "subsector_code": code,
        "subsector_label": node["label"],
        "sector_code": node["parent_code"],
        "sector_label": node_label(taxonomy, node["parent_code"]),
        "status": "scaffolded",
        "profile_config_id": profile_config_id_for_node(node),
        "subsector_output_path": str(
            (SUBSECTOR_OUTPUT_DIR / f"{code}_{slugify(node['label'])}_pipeline_scaffold.json").relative_to(BASE_DIR)
        ),
        "primary_boundary_rule": "Retain same-subsector comparisons as primary matches; flag cross-subsector or out-of-industry matches as adjacent review candidates.",
        "definition": node["definition"],
    }


def build_subsector_pipeline_scaffold(
    node: dict[str, Any],
    taxonomy: dict[str, Any],
) -> dict[str, Any]:
    """Build the detailed scaffold for one subsector-specific pipeline."""
    hierarchy = build_hierarchy(node, taxonomy)
    return {
        "pipeline_id": pipeline_id_for_node(node),
        "status": "scaffolded",
        "taxonomy_record": {
            "standard_name": taxonomy["standard_name"],
            "standard_version": taxonomy["standard_version"],
            "publication_date": taxonomy["publication_date"],
            "industry": hierarchy["Industry"],
            "supersector": hierarchy["Supersector"],
            "sector": hierarchy["Sector"],
            "subsector": hierarchy["Subsector"],
            "definition": node["definition"],
        },
        "scope_rules": build_scope_rules(node),
        "pipeline_stages": PIPELINE_STAGES,
        "data_contract": {
            "required_outputs": SHARED_OUTPUT_CONTRACT,
            "comparison_grain": "product_to_product",
            "taxonomy_grain": "icb_subsector",
            "evidence_policy": "Every company, product, and comparison claim should retain source IDs and analyst-review notes when confidence is below high.",
        },
        "seed_inputs": {
            "company_seed_registry_path": f"data/processed/technology/subsectors/{node['code']}_company_seed_registry.json",
            "manual_review_queue_path": f"data/processed/technology/subsectors/{node['code']}_manual_review_queue.json",
        },
        "expected_outputs": {
            "subsector_pipeline_output": f"data/processed/technology/subsectors/{node['code']}_{slugify(node['label'])}_pipeline.json",
            "subsector_app_payload": f"data/processed/technology/subsectors/{node['code']}_{slugify(node['label'])}_app_payload.json",
        },
        "integration_notes": [
            "Use the same company/segment/product/comparison schema across all Technology subsectors.",
            "Merge this output into the Technology master pipeline only after schema validation and review-queue generation.",
        ],
    }


def build_technology_master_scaffold(taxonomy: dict[str, Any]) -> dict[str, Any]:
    """Build the top-level Technology mapping scaffold."""
    registry = build_subsector_pipeline_registry(taxonomy)
    return {
        "pipeline_id": "icb_10_technology_master_pipeline",
        "status": "scaffolded",
        "standard_name": taxonomy["standard_name"],
        "standard_full_name": taxonomy.get("standard_full_name", ""),
        "standard_version": taxonomy["standard_version"],
        "publication_date": taxonomy["publication_date"],
        "industry_code": taxonomy["scope"]["industry_code"],
        "industry_label": taxonomy["scope"]["industry_label"],
        "taxonomy_source_path": str(TAXONOMY_PATH.relative_to(BASE_DIR)),
        "strict_scope_note": taxonomy["scope"].get("scope_note", ""),
        "merge_strategy": [
            "Run each subsector pipeline independently.",
            "Validate each output against the shared output contract.",
            "Deduplicate companies that appear in multiple review queues.",
            "Keep primary matches within the same ICB subsector and label cross-subsector matches as adjacent.",
            "Publish one Technology-level taxonomy tree, company universe, comparison graph, review queue, and evidence index.",
        ],
        "subsector_pipeline_registry_path": str(SUBSECTOR_REGISTRY_PATH.relative_to(BASE_DIR)),
        "subsector_pipeline_count": registry["subsector_pipeline_count"],
        "subsector_pipelines": registry["subsector_pipelines"],
        "master_output_contract": {
            "taxonomy_tree": "ICB Technology hierarchy from Industry through Subsector.",
            "subsector_summaries": "Coverage, company count, product count, comparison count, and review count per subsector.",
            "technology_company_universe": "Deduplicated Technology industry company universe.",
            "comparison_graph": "All retained product-to-product comparisons, keyed by subsector and confidence.",
            "review_queue": "All low-confidence, cross-subsector, and out-of-scope items requiring analyst review.",
            "evidence_index": "Source index shared across subsector payloads.",
        },
    }


def write_all_scaffolds() -> dict[str, Any]:
    """Validate taxonomy and write registry plus scaffold outputs."""
    taxonomy = load_taxonomy()
    registry = build_subsector_pipeline_registry(taxonomy)
    master = build_technology_master_scaffold(taxonomy)

    write_json(SUBSECTOR_REGISTRY_PATH, registry)
    write_json(MASTER_SCAFFOLD_PATH, master)

    subsector_paths = []
    for node in get_subsector_nodes(taxonomy):
        output_path = SUBSECTOR_OUTPUT_DIR / f"{node['code']}_{slugify(node['label'])}_pipeline_scaffold.json"
        write_json(output_path, build_subsector_pipeline_scaffold(node, taxonomy))
        subsector_paths.append(str(output_path.relative_to(BASE_DIR)))

    workspace_outputs = write_technology_workspace(taxonomy)

    return {
        "taxonomy_path": str(TAXONOMY_PATH.relative_to(BASE_DIR)),
        "registry_path": str(SUBSECTOR_REGISTRY_PATH.relative_to(BASE_DIR)),
        "master_scaffold_path": str(MASTER_SCAFFOLD_PATH.relative_to(BASE_DIR)),
        "subsector_scaffold_paths": subsector_paths,
        "workspace_root": str(TECHNOLOGY_WORKSPACE_DIR.relative_to(BASE_DIR)),
        "workspace_registry_path": workspace_outputs["workspace_registry_path"],
        "sector_count": workspace_outputs["sector_count"],
    }


def write_technology_workspace(taxonomy: dict[str, Any]) -> dict[str, Any]:
    """Write the human-readable sector/subsector workspace layout."""
    sector_nodes = get_sector_nodes(taxonomy)
    subsector_nodes = get_subsector_nodes(taxonomy)
    subsectors_by_sector = group_subsectors_by_sector(subsector_nodes)

    write_text(TECHNOLOGY_WORKSPACE_README_PATH, build_workspace_readme(taxonomy, sector_nodes))

    master_config = build_workspace_master_config(taxonomy, sector_nodes, subsectors_by_sector)
    write_json(TECHNOLOGY_WORKSPACE_MASTER_DIR / "master_config.json", master_config)
    write_text(
        TECHNOLOGY_WORKSPACE_MASTER_DIR / "README.md",
        build_master_readme(taxonomy, sector_nodes),
    )

    registry = {
        "workspace": "technology",
        "standard_name": taxonomy["standard_name"],
        "standard_version": taxonomy["standard_version"],
        "publication_date": taxonomy["publication_date"],
        "industry_code": taxonomy["scope"]["industry_code"],
        "industry_label": taxonomy["scope"]["industry_label"],
        "master_config_path": str((TECHNOLOGY_WORKSPACE_MASTER_DIR / "master_config.json").relative_to(BASE_DIR)),
        "sector_count": len(sector_nodes),
        "subsector_count": len(subsector_nodes),
        "sectors": [],
    }

    for sector in sector_nodes:
        sector_dir = sector_workspace_dir(sector)
        sector_subsectors = subsectors_by_sector.get(sector["code"], [])
        sector_config = build_sector_config(taxonomy, sector, sector_subsectors)
        write_json(sector_dir / "sector_config.json", sector_config)
        write_text(sector_dir / "README.md", build_sector_readme(taxonomy, sector, sector_subsectors))

        registry_sector = {
            "sector_code": sector["code"],
            "sector_label": sector["label"],
            "sector_dir": str(sector_dir.relative_to(BASE_DIR)),
            "sector_config_path": str((sector_dir / "sector_config.json").relative_to(BASE_DIR)),
            "subsector_count": len(sector_subsectors),
            "subsectors": [],
        }

        for subsector in sector_subsectors:
            subsector_dir = subsector_workspace_dir(sector, subsector)
            pipeline_config = build_workspace_subsector_config(taxonomy, sector, subsector)
            write_json(subsector_dir / "pipeline_config.json", pipeline_config)
            write_text(
                subsector_dir / "README.md",
                build_subsector_readme(taxonomy, sector, subsector),
            )
            for leaf_dir_name in ("inputs", "outputs", "review"):
                write_text(subsector_dir / leaf_dir_name / ".gitkeep", "")

            registry_sector["subsectors"].append(
                {
                    "subsector_code": subsector["code"],
                    "subsector_label": subsector["label"],
                    "subsector_dir": str(subsector_dir.relative_to(BASE_DIR)),
                    "pipeline_config_path": str((subsector_dir / "pipeline_config.json").relative_to(BASE_DIR)),
                    "status": "scaffolded",
                }
            )

        registry["sectors"].append(registry_sector)

    write_json(TECHNOLOGY_WORKSPACE_REGISTRY_PATH, registry)
    return {
        "workspace_registry_path": str(TECHNOLOGY_WORKSPACE_REGISTRY_PATH.relative_to(BASE_DIR)),
        "sector_count": len(sector_nodes),
        "subsector_count": len(subsector_nodes),
    }


def get_sector_nodes(taxonomy: dict[str, Any]) -> list[dict[str, Any]]:
    """Return Technology sector nodes sorted by ICB code."""
    return sorted(
        [
            node
            for node in taxonomy["nodes"]
            if node["level_name"] == "Sector"
        ],
        key=lambda node: node["code"],
    )


def group_subsectors_by_sector(subsector_nodes: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Group subsectors by parent sector code."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for subsector in subsector_nodes:
        grouped.setdefault(subsector["parent_code"], []).append(subsector)
    for items in grouped.values():
        items.sort(key=lambda node: node["code"])
    return grouped


def build_workspace_master_config(
    taxonomy: dict[str, Any],
    sector_nodes: list[dict[str, Any]],
    subsectors_by_sector: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Build the master config that joins independent sector/subsector pipelines."""
    return {
        "pipeline_id": "technology_master",
        "standard_name": taxonomy["standard_name"],
        "standard_version": taxonomy["standard_version"],
        "publication_date": taxonomy["publication_date"],
        "industry": {
            "code": taxonomy["scope"]["industry_code"],
            "label": taxonomy["scope"]["industry_label"],
        },
        "taxonomy_source_path": str(TAXONOMY_PATH.relative_to(BASE_DIR)),
        "registry_path": str(TECHNOLOGY_WORKSPACE_REGISTRY_PATH.relative_to(BASE_DIR)),
        "sector_count": len(sector_nodes),
        "subsector_count": sum(len(items) for items in subsectors_by_sector.values()),
        "merge_contract": {
            "independent_unit": "subsector",
            "join_unit": "sector",
            "master_unit": "industry",
            "primary_match_rule": "Keep primary comparisons inside one ICB subsector; mark cross-subsector results as adjacent review candidates.",
            "shared_outputs": SHARED_OUTPUT_CONTRACT,
        },
        "sectors": [
            {
                "sector_code": sector["code"],
                "sector_label": sector["label"],
                "sector_config_path": str((sector_workspace_dir(sector) / "sector_config.json").relative_to(BASE_DIR)),
                "subsector_count": len(subsectors_by_sector.get(sector["code"], [])),
            }
            for sector in sector_nodes
        ],
    }


def build_sector_config(
    taxonomy: dict[str, Any],
    sector: dict[str, Any],
    subsectors: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build one sector-level config that owns several subsector pipelines."""
    return {
        "sector_code": sector["code"],
        "sector_label": sector["label"],
        "standard_name": taxonomy["standard_name"],
        "standard_version": taxonomy["standard_version"],
        "industry": {
            "code": taxonomy["scope"]["industry_code"],
            "label": taxonomy["scope"]["industry_label"],
        },
        "subsector_count": len(subsectors),
        "integration_role": "Join validated subsector outputs for this sector before publishing to the Technology master pipeline.",
        "shared_output_contract": SHARED_OUTPUT_CONTRACT,
        "subsectors": [
            {
                "subsector_code": subsector["code"],
                "subsector_label": subsector["label"],
                "pipeline_config_path": str(
                    (subsector_workspace_dir(sector, subsector) / "pipeline_config.json").relative_to(BASE_DIR)
                ),
                "definition": subsector["definition"],
            }
            for subsector in subsectors
        ],
    }


def build_workspace_subsector_config(
    taxonomy: dict[str, Any],
    sector: dict[str, Any],
    subsector: dict[str, Any],
) -> dict[str, Any]:
    """Build one independent subsector pipeline config in the workspace layout."""
    return {
        "pipeline_id": pipeline_id_for_node(subsector),
        "status": "scaffolded",
        "standard_name": taxonomy["standard_name"],
        "standard_version": taxonomy["standard_version"],
        "publication_date": taxonomy["publication_date"],
        "industry": {
            "code": taxonomy["scope"]["industry_code"],
            "label": taxonomy["scope"]["industry_label"],
        },
        "sector": {
            "code": sector["code"],
            "label": sector["label"],
        },
        "subsector": {
            "code": subsector["code"],
            "label": subsector["label"],
            "definition": subsector["definition"],
        },
        "scope_rules": build_scope_rules(subsector),
        "paths": {
            "inputs_dir": str((subsector_workspace_dir(sector, subsector) / "inputs").relative_to(BASE_DIR)),
            "outputs_dir": str((subsector_workspace_dir(sector, subsector) / "outputs").relative_to(BASE_DIR)),
            "review_dir": str((subsector_workspace_dir(sector, subsector) / "review").relative_to(BASE_DIR)),
            "processed_scaffold_path": str(
                (
                    SUBSECTOR_OUTPUT_DIR
                    / f"{subsector['code']}_{slugify(subsector['label'])}_pipeline_scaffold.json"
                ).relative_to(BASE_DIR)
            ),
        },
        "pipeline_stages": PIPELINE_STAGES,
        "output_contract": SHARED_OUTPUT_CONTRACT,
    }


def build_workspace_readme(
    taxonomy: dict[str, Any],
    sector_nodes: list[dict[str, Any]],
) -> str:
    """Build the Technology workspace README."""
    lines = [
        "# Technology Workspace",
        "",
        "This workspace organizes the ICB v5.0 Technology mapping by sector and subsector.",
        "",
        "The design goal is: each subsector can run independently, each sector can join its own subsectors, and the master layer can merge the whole Technology industry.",
        "",
        "## Standard",
        "",
        f"- Standard: {taxonomy.get('standard_full_name', taxonomy['standard_name'])}",
        f"- Version: {taxonomy['standard_version']}",
        f"- Publication date: {taxonomy['publication_date']}",
        f"- Industry: `{taxonomy['scope']['industry_code']} {taxonomy['scope']['industry_label']}`",
        f"- Taxonomy file: `data/taxonomy/icb_technology_v5_2026.json`",
        "",
        "## Structure",
        "",
        "- `master/`: Technology-level merge config",
        "- `sectors/`: one folder per ICB sector",
        "- `sectors/<sector>/subsectors/<subsector>/`: independent subsector pipeline workspace",
        "- `registry.json`: generated index for the full workspace",
        "",
        "## Sectors",
        "",
    ]
    for sector in sector_nodes:
        lines.append(f"- `{sector['code']}` {sector['label']}")
    lines.extend(
        [
            "",
            "Regenerate this workspace with:",
            "",
            "```bash",
            "python3 ciena_mvp_project/scripts/build_technology_mapping_scaffold.py",
            "```",
            "",
        ]
    )
    return "\n".join(lines)


def build_master_readme(taxonomy: dict[str, Any], sector_nodes: list[dict[str, Any]]) -> str:
    """Build the master workspace README."""
    sector_list = "\n".join(f"- `{sector['code']}` {sector['label']}" for sector in sector_nodes)
    return "\n".join(
        [
            "# Technology Master",
            "",
            f"This layer merges validated subsector outputs into `{taxonomy['scope']['code'] if 'code' in taxonomy['scope'] else taxonomy['scope']['industry_code']} {taxonomy['scope']['industry_label']}`.",
            "",
            "It should not own subsector-specific extraction rules. Those live in each subsector workspace.",
            "",
            "## Sector Inputs",
            "",
            sector_list,
            "",
        ]
    )


def build_sector_readme(
    taxonomy: dict[str, Any],
    sector: dict[str, Any],
    subsectors: list[dict[str, Any]],
) -> str:
    """Build a sector README."""
    lines = [
        f"# {sector['code']} {sector['label']}",
        "",
        f"Parent industry: `{taxonomy['scope']['industry_code']} {taxonomy['scope']['industry_label']}`",
        "",
        "This sector joins its subsector pipelines, but each subsector remains an independent workspace.",
        "",
        "## Subsectors",
        "",
    ]
    for subsector in subsectors:
        lines.append(f"- `{subsector['code']}` {subsector['label']}")
    lines.append("")
    return "\n".join(lines)


def build_subsector_readme(
    taxonomy: dict[str, Any],
    sector: dict[str, Any],
    subsector: dict[str, Any],
) -> str:
    """Build a subsector README."""
    return "\n".join(
        [
            f"# {subsector['code']} {subsector['label']}",
            "",
            f"Industry: `{taxonomy['scope']['industry_code']} {taxonomy['scope']['industry_label']}`",
            f"Sector: `{sector['code']} {sector['label']}`",
            "",
            "## Definition",
            "",
            subsector["definition"],
            "",
            "## Local Folders",
            "",
            "- `inputs/`: seed companies, manual source lists, and review notes used by this subsector",
            "- `outputs/`: generated subsector pipeline payloads",
            "- `review/`: analyst review queues and decisions",
            "",
            "The subsector should be runnable and reviewable on its own, then merged through its sector and the Technology master layer.",
            "",
        ]
    )


def get_subsector_nodes(taxonomy: dict[str, Any]) -> list[dict[str, Any]]:
    """Return subsector nodes sorted by ICB code."""
    return sorted(
        [
            node
            for node in taxonomy["nodes"]
            if node["level_name"] == "Subsector"
        ],
        key=lambda node: node["code"],
    )


def sector_workspace_dir(sector: dict[str, Any]) -> Path:
    """Return the workspace directory for one sector."""
    return TECHNOLOGY_WORKSPACE_SECTORS_DIR / f"{sector['code']}_{slugify(sector['label'])}"


def subsector_workspace_dir(sector: dict[str, Any], subsector: dict[str, Any]) -> Path:
    """Return the workspace directory for one subsector."""
    return sector_workspace_dir(sector) / "subsectors" / f"{subsector['code']}_{slugify(subsector['label'])}"


def build_hierarchy(node: dict[str, Any], taxonomy: dict[str, Any]) -> dict[str, dict[str, str]]:
    """Return parent hierarchy entries for one node."""
    node_by_code = {item["code"]: item for item in taxonomy["nodes"]}
    hierarchy = {}
    current = node
    while current:
        hierarchy[current["level_name"]] = {
            "code": current["code"],
            "label": current["label"],
        }
        parent_code = current["parent_code"]
        current = node_by_code.get(parent_code)
    return hierarchy


def build_scope_rules(node: dict[str, Any]) -> dict[str, Any]:
    """Create initial include/exclude notes from the standard definition."""
    definition = node["definition"]
    include_text, exclude_text = split_definition(definition)
    return {
        "include_from_definition": include_text,
        "exclude_from_definition": exclude_text,
        "strict_primary_scope": "Company's primary business should align to this ICB subsector definition before it is treated as an in-subsector comparable.",
        "adjacent_scope_policy": "Companies or products that match only a partial phrase in the definition should be retained in the review queue as adjacent candidates.",
    }


def split_definition(definition: str) -> tuple[str, str]:
    """Split definition text into inclusion and exclusion portions when possible."""
    marker = " Excludes "
    if marker not in definition:
        return definition, ""
    include_text, exclude_text = definition.split(marker, 1)
    return include_text.strip(), ("Excludes " + exclude_text).strip()


def node_label(taxonomy: dict[str, Any], code: str) -> str:
    """Resolve a taxonomy node label by code."""
    for node in taxonomy["nodes"]:
        if node["code"] == code:
            return node["label"]
    return ""


def pipeline_id_for_node(node: dict[str, Any]) -> str:
    """Return a stable pipeline id for one subsector node."""
    return f"icb_{node['code']}_{slugify(node['label'])}_pipeline"


def profile_config_id_for_node(node: dict[str, Any]) -> str:
    """Return a stable profile/config id for one subsector node."""
    return f"icb_{node['code']}_{slugify(node['label'])}_profile"


def slugify(value: str) -> str:
    """Convert a label to a stable ASCII id fragment."""
    cleaned = []
    previous_was_separator = False
    for char in value.lower():
        if char.isalnum():
            cleaned.append(char)
            previous_was_separator = False
        elif not previous_was_separator:
            cleaned.append("_")
            previous_was_separator = True
    return "".join(cleaned).strip("_")


def clean_text(value: Any) -> str:
    """Normalize scalar text for validation."""
    return " ".join(str(value or "").split()).strip()


def write_json(path: Path, data: dict[str, Any]) -> None:
    """Write stable JSON output."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def write_text(path: Path, content: str) -> None:
    """Write generated text output."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        handle.write(content)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Validate the taxonomy without writing scaffold outputs.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    taxonomy = load_taxonomy()
    if args.check:
        print("Taxonomy validated.")
        print("Subsector count:", len(get_subsector_nodes(taxonomy)))
        return

    outputs = write_all_scaffolds()
    print("Technology mapping scaffold written.")
    print("Taxonomy:", outputs["taxonomy_path"])
    print("Registry:", outputs["registry_path"])
    print("Master scaffold:", outputs["master_scaffold_path"])
    print("Subsector scaffold count:", len(outputs["subsector_scaffold_paths"]))
    print("Workspace root:", outputs["workspace_root"])
    print("Workspace registry:", outputs["workspace_registry_path"])
    print("Sector count:", outputs["sector_count"])


if __name__ == "__main__":
    main()
