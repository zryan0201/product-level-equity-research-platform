"""Reviewed first-batch source/scope definitions; no financial values are seeded."""
from pathlib import Path
from build_offering_profile import write, ROOT


def source(id, url, title, anchor, path=None, filed=None):
    row = {"id": id, "url": url, "title": title, "anchor": anchor,
           "kind": "filing" if path else "official_documentation"}
    if path: row.update(local_path=path, filed_at=filed)
    return row


def component(id, name, description, source_id, kind="named_component"):
    return dict(id=id, name=name, description=description, source_id=source_id, kind=kind)


def offering(t, id, name, kind, desc, sid, components, contexts, audience, deployment, aliases=(), refs=()):
    return {"id": f"{t}:{id}", "name": name, "aliases": list(aliases), "offering_type": kind,
            "granularity": "named_service" if kind == "professional_service" else "named_product_or_platform",
            "description": desc, "source_id": sid, "audience": audience,
            "use_cases": [c["description"] for c in components[:2]], "components": components,
            "customer_scopes": contexts, "customer_scope_basis": "Reported-business context supported by the cited materials; association is not a revenue allocation or exclusive segment assignment.",
            "customer_scope_source_id": "annual", "deployment": deployment, "deployment_source_id": sid,
            "pricing": "Representative realized pricing and offering-level contract allocations are not established by these sources.",
            "revenue_reference_scope_ids": list(refs),
            "revenue_context_scope_ids": [], "revenue_link_note": "Named-scope evidence remains at its reported family/period. It is never distributed to components."}


def comparison(anchor, component_name, peer_company, peer_ticker, peer_product, overlap, difference, ids):
    return dict(anchor_id=anchor, anchor_component=component_name, peer_company=peer_company, peer_ticker=peer_ticker,
                peer_product=peer_product, relationship="partial_functional_overlap", overlap=overlap, difference=difference,
                source_ids=ids, basis="Analyst inference from both vendors' official capability descriptions, not proof of customer substitution.",
                substitutability="Not validated", similarity_score=None)


def scope(t, key, name, dimension, dims):
    return {"id":f"{t}:{key}", "name":name, "dimension":dimension, "dimensions":dims}


def base(t, name, code, label, cik, concept):
    return {"schema_version":1,"ticker":t,"company_name":name,"subsector_code":code,"subsector_label":label,
            "reviewed_at":"2026-09-28","review_method":"source_backed_editorial_selection_with_automated_contract_checks",
            "catalog_scope":"Selected important offerings, not an exhaustive company catalog.",
            "serving_policy":{"catalog_mode":"augment","legacy_peer_policy":"retain_labeled"},
            "revenue_tree_label":"Reported revenue hierarchy", "reporting_context_label":"Reporting context",
            "geography_definition":"Reporting scopes follow the cited filing; they are not platform or SKU revenue.",
            "filing_extraction":{"mode":"explicit_scopes","cik":cik,"concept":concept,"scopes":[]},
            "sources":[],"offerings":[],"relationships":[],"ecosystem_relationships":[],"comparables":[],"changes":[],
            "commercial_models":[],"limitations":[
                "Selected named offerings and components are reviewed; this is not exhaustive catalog coverage.",
                "Company, segment, market and service-type revenue are separate scopes, not interchangeable product revenue.",
                "Existing named revenue is preserved at its original precision, date and scope; there are no component allocations or forecasts.",
                "Financial evidence is limited to the configured cached filings, not a claim of latest-filing discovery.",
                "Current documentation does not establish that a feature existed in every historical financial period.",
                "Function-level comparisons are uncalibrated analyst inferences. Existing candidates remain separately labeled."]}


def seed():
    n=base("NVDA","NVIDIA Corporation","10102010","Semiconductors","1045810","us-gaap:Revenues")
    n["sources"]=[
        source("annual","https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm","NVIDIA FY2026 10-K","Compute & Networking","data/raw/sec/filings/NVDA/10-K_2026-02-25_000104581026000021.htm","2026-02-25"),
        source("quarter","https://www.sec.gov/Archives/edgar/data/1045810/000104581026000075/nvda-20260726.htm","NVIDIA quarter ended July 26 2026","Data Center","technology/outputs/continuous_intelligence_v2_shadow/raw/processed_sec_filings/NVDA/src_sec_e3258c4fdf0ab1f36f51.html","2026-08-26"),
        source("blackwell","https://www.nvidia.com/en-us/data-center/technologies/blackwell-architecture/","NVIDIA Blackwell architecture","Blackwell"),
        source("gb200","https://www.nvidia.com/en-us/data-center/gb200-nvl72/","NVIDIA GB200 NVL72","GB200 Grace Blackwell Superchip"),
        source("enterprise","https://www.nvidia.com/en-us/data-center/products/ai-enterprise/","NVIDIA AI Enterprise","NVIDIA NIM"),
        source("geforce","https://www.nvidia.com/en-us/geforce/graphics-cards/50-series/","GeForce RTX 50 Series","GeForce RTX 5090"),
        source("amd","https://instinct.docs.amd.com/projects/system-acceptance/en/latest/gpus/mi350x.html","AMD Instinct MI350X documentation","MI350X"),
        source("support","https://nvidianews.nvidia.com/news/nvidia-blackwell-platform-arrives-to-power-a-new-era-of-computing","Blackwell platform announcement","NVIDIA AI Enterprise")]
    axis="us-gaap:StatementBusinessSegmentsAxis"; market="srt:ProductOrServiceAxis"
    n["filing_extraction"]["scopes"]=[scope("NVDA","total","Total revenue","company",[{}])]
    for key,name,member in [("compute_networking","Compute & Networking","nvda:ComputeAndNetworkingSegmentMember"),("graphics","Graphics","nvda:GraphicsSegmentMember")]:
        n["filing_extraction"]["scopes"].append(scope("NVDA",key,name,"segment",[{axis:member,"srt:ConsolidationItemsAxis":"us-gaap:OperatingSegmentsMember"},{axis:member}]))
    for key,name,member in [("data_center","Data Center","DataCenter"),("compute","Compute","Compute"),("networking","Networking","Networking"),("gaming","Gaming","Gaming"),("visualization","Professional Visualization","ProfessionalVisualization"),("automotive","Automotive","Automotive"),("oem","OEM and Other","OEMAndOther"),("edge","Edge Computing","EdgeComputing"),("hyperscale","Hyperscale","Hyperscale"),("ai_clouds","AI Clouds, Industrial & Enterprise","AICloudsIndustrialEnterprise")]:
        n["filing_extraction"]["scopes"].append(scope("NVDA",key,name,"product_service_category",[{market:f"nvda:{member}Member"}]))
    n["revenue_tree_config"]={"root":"NVDA:total","children":{"NVDA:total":["NVDA:compute_networking","NVDA:graphics"]}}
    n["offerings"]=[
        offering("NVDA","blackwell_platform","NVIDIA Blackwell","hardware_architecture_family","GPU architecture and accelerated-computing platform used in data-center AI systems.","blackwell",[
            component("gb200","GB200 NVL72","Rack-scale system joining Grace CPUs and Blackwell GPUs for AI training and inference.","gb200","named_system"),
            component("superchip","GB200 Grace Blackwell Superchip","Compute building block linking a Grace CPU with two Blackwell GPUs.","gb200","named_hardware_component"),
            component("nvlink","NVLink","GPU interconnect used to exchange data within the system.","gb200","interconnect_technology")],
            ["Compute & Networking","Data Center"],"Data-center operators, cloud providers and AI infrastructure teams.","Deployed in accelerated servers and rack-scale systems.",
            ["Blackwell Architecture","NVIDIA Blackwell Platform"],["NVDA:blackwell"]),
        offering("NVDA","ai_enterprise","NVIDIA AI Enterprise","enterprise_software_suite","Software and support for developing and operating production AI workloads.","enterprise",[
            component("nim","NVIDIA NIM","Packaged model-inference microservices for deploying AI workloads.","enterprise","named_software_service"),
            component("nemo","NVIDIA NeMo","Microservices and tools for customizing and operating enterprise AI models.","enterprise","named_tool_suite"),
            component("blueprints","NVIDIA Blueprints","Reference workflows combining models, libraries and deployment examples.","enterprise","reference_workflow_family")],
            ["Compute & Networking","Data Center"],"Enterprise AI developers and operations teams.","Available for production deployment across supported cloud and on-premises infrastructure."),
        offering("NVDA","rtx50","GeForce RTX 50 Series","hardware_product_family","Consumer GPU family for gaming, content creation and local AI workloads.","geforce",[
            component("rtx5090","GeForce RTX 5090","Named graphics-card model in the RTX 50 product family.","geforce","specific_model"),
            component("rtx5080","GeForce RTX 5080","Named graphics-card model in the RTX 50 product family.","geforce","specific_model"),
            component("rtx5070","GeForce RTX 5070","Named graphics-card model in the RTX 50 product family.","geforce","specific_model")],
            ["Graphics","Gaming"],"PC gamers, creators and local AI users.","Discrete PC graphics cards; model specifications and channel prices differ.")]
    for o,ids in zip(n["offerings"],[["NVDA:compute_networking","NVDA:data_center","NVDA:compute"],["NVDA:compute_networking","NVDA:data_center"],["NVDA:graphics","NVDA:gaming"]]):o["revenue_context_scope_ids"]=ids
    n["relationships"]=[{"from":"NVDA:ai_enterprise","to":"NVDA:blackwell_platform","type":"supports","description":"The Blackwell platform announcement identifies AI Enterprise software support; this is not a revenue allocation.","source_id":"support"}]
    n["comparables"]=[comparison("NVDA:blackwell_platform","GB200 Grace Blackwell Superchip","AMD","AMD","Instinct MI350X","Accelerated AI and high-performance computing workloads.","The NVIDIA reference is a CPU/GPU building block; MI350X is a GPU accelerator. Different system boundaries and software stacks prevent a drop-in equivalence claim.",["gb200","amd"])]
    n["commercial_models"]=[{"id":"hardware","name":"Hardware sales","offering_type":"hardware","monetization":"Sales of GPUs, systems and networking products.","recognition":"Company revenue policy is not a per-model shipment or realized-price schedule.","source_id":"annual"},
        {"id":"software","name":"Enterprise software and support","offering_type":"software_service","monetization":"Commercial production software and support arrangements.","recognition":"No standalone AI Enterprise revenue split is established by this selection.","source_id":"enterprise"}]

    m=base("MSFT","Microsoft Corporation","10101015","Software","789019","us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax")
    m["sources"]=[
        source("annual","https://www.sec.gov/Archives/edgar/data/789019/000095017025100235/msft-20250630.htm","Microsoft FY2025 10-K","Productivity and Business Processes","data/raw/sec/filings/MSFT/10-K_2025-07-30_000095017025100235.htm","2025-07-30"),
        source("quarter","https://www.sec.gov/Archives/edgar/data/789019/000119312526191507/","Microsoft quarter ended March 31 2026","Intelligent Cloud","data/raw/sec/filings/MSFT/10-Q_2026-04-29_000119312526191507.htm","2026-04-29"),
        source("azure","https://azure.microsoft.com/en-us/products/","Azure product catalog","Azure Kubernetes Service"),
        source("copilot","https://learn.microsoft.com/en-us/microsoft-365/copilot/microsoft-365-copilot-overview","Microsoft Copilot overview","Microsoft 365 Copilot"),
        source("foundry","https://learn.microsoft.com/en-us/azure/foundry/what-is-foundry","Microsoft Foundry overview","Foundry Agent Service"),
        source("power","https://learn.microsoft.com/en-us/power-platform/","Microsoft Power Platform","Power Automate"),
        source("studio","https://learn.microsoft.com/en-us/microsoft-copilot-studio/fundamentals-what-is-copilot-studio","Microsoft Copilot Studio","Copilot Studio"),
        source("bedrock","https://aws.amazon.com/bedrock/agents/","Amazon Bedrock Agents","Amazon Bedrock Agents")]
    m["filing_extraction"]["scopes"]=[scope("MSFT","total","Total revenue","company",[{}])]
    for key,name,member in [("productivity","Productivity and Business Processes","ProductivityAndBusinessProcesses"),("cloud","Intelligent Cloud","IntelligentCloud"),("personal","More Personal Computing","MorePersonalComputing")]:
        m["filing_extraction"]["scopes"].append(scope("MSFT",key,name,"segment",[{axis:f"msft:{member}Member"}]))
    for key,name,member in [("m365_commercial","Microsoft 365 Commercial products and cloud services","MicrosoftThreeSixFiveCommercialProductsAndCloudServices"),("m365_consumer","Microsoft 365 Consumer products and cloud services","MicrosoftThreeSixFiveConsumerProductsAndCloudServices"),("linkedin","LinkedIn","LinkedInCorporation"),("dynamics","Dynamics products and cloud services","DynamicsProductsAndCloudServices"),("server","Server products and cloud services","ServerProductsAndCloudServices")]:
        m["filing_extraction"]["scopes"].append(scope("MSFT",key,name,"product_service_category",[{market:f"msft:{member}Member"}]))
    m["revenue_tree_config"]={"root":"MSFT:total","children":{"MSFT:total":["MSFT:productivity","MSFT:cloud","MSFT:personal"],"MSFT:productivity":["MSFT:m365_commercial","MSFT:m365_consumer","MSFT:linkedin","MSFT:dynamics"]}}
    m["offerings"]=[
        offering("MSFT","azure_platform","Microsoft Azure","cloud_service_family","Cloud service portfolio covering compute, storage, data and AI workloads.","azure",[
            component("vm","Azure Virtual Machines","Virtual compute instances for application workloads.","azure","named_cloud_service"),
            component("aks","Azure Kubernetes Service","Managed Kubernetes service for containerized workloads.","azure","named_cloud_service"),
            component("functions","Azure Functions","Event-driven execution for application functions.","azure","named_cloud_service")],
            ["Intelligent Cloud","Server products and cloud services"],"Developers, IT teams and enterprise cloud customers.","Cloud services; deployment and billing depend on the selected service.",["Azure"],["MSFT:azure"]),
        offering("MSFT","m365_copilot","Microsoft 365 Copilot","software_service","AI assistance integrated into Microsoft productivity applications and organizational workflows.","copilot",[
            component("word","Copilot in Word","Assists drafting, rewriting and summarizing documents.","copilot","application_capability"),
            component("excel","Copilot in Excel","Assists spreadsheet analysis, formulas and visuals.","copilot","application_capability"),
            component("teams","Copilot in Teams","Assists meeting summaries and action capture.","copilot","application_capability")],
            ["Productivity and Business Processes","Microsoft 365 Commercial products and cloud services"],"Microsoft 365 users in licensed organizational environments.","Capabilities and data grounding vary by license and tenant configuration."),
        offering("MSFT","foundry","Microsoft Foundry","ai_development_platform","Environment for building, deploying and governing AI applications and agents.","foundry",[
            component("agents","Foundry Agent Service","Managed tools for developing and operating AI agents.","foundry","named_cloud_service"),
            component("models","Foundry Models","Model access and deployment capabilities within Foundry.","foundry","named_service_family")],
            ["Intelligent Cloud"],"AI application developers and platform teams.","Azure-based AI platform; individual capabilities have their own availability and billing terms.",["Azure AI Foundry"]),
        offering("MSFT","power_platform","Microsoft Power Platform","software_suite","Low-code applications, automation, analytics and agent-building tools.","power",[
            component("apps","Power Apps","Low-code business application development.","power","named_software_product"),
            component("automate","Power Automate","Workflow and process automation.","power","named_software_product"),
            component("studio","Microsoft Copilot Studio","Tools for authoring and extending conversational agents.","studio","named_software_product")],
            ["Productivity and Business Processes"],"Business application builders, automation teams and enterprise developers.","Cloud-based business tools with service-specific licensing.")]
    for o,ids in zip(m["offerings"],[["MSFT:cloud","MSFT:server"],["MSFT:productivity","MSFT:m365_commercial"],["MSFT:cloud"],["MSFT:productivity"]]):o["revenue_context_scope_ids"]=ids
    m["relationships"]=[{"from":"MSFT:foundry","to":"MSFT:azure_platform","type":"within_cloud_portfolio","description":"Foundry is included in Azure's AI product portfolio.","source_id":"azure"},
        {"from":"MSFT:power_platform","to":"MSFT:m365_copilot","type":"agent_extension_tools","description":"Copilot Studio can extend Microsoft 365 Copilot; this does not imply identical licensing or revenue.","source_id":"studio"}]
    m["comparables"]=[comparison("MSFT:foundry","Foundry Agent Service","Amazon Web Services","AMZN","Amazon Bedrock Agents","Creating managed agents connected to enterprise tools and knowledge.","The services belong to different cloud ecosystems; provider integrations, model access and operating controls differ.",["foundry","bedrock"])]
    m["commercial_models"]=[{"id":"cloud","name":"Cloud consumption and subscriptions","offering_type":"cloud_service","monetization":"Cloud services include consumption-based and subscription arrangements.","recognition":"Revenue recognition follows the relevant service and performance obligation, not total contract value at signing.","source_id":"annual"},
        {"id":"licenses","name":"Software licensing and subscriptions","offering_type":"software","monetization":"Commercial and consumer software licenses and subscriptions.","recognition":"Microsoft 365 category revenue is not a Copilot-only revenue disclosure.","source_id":"annual"}]
    m["changes"]=[{"type":"name_alias","offering_id":"MSFT:foundry","description":"Use Microsoft Foundry as the current documentation name; Azure AI Foundry remains a search alias. No historical rename date is asserted.","source_id":"foundry","effective_date":None}]

    a=base("ACN","Accenture plc","10101010","Computer Services","1467373","us-gaap:Revenues")
    a["sources"]=[
        source("annual","https://www.sec.gov/Archives/edgar/data/1467373/000146737325000217/","Accenture FY2025 10-K","SynOps","data/raw/sec/filings/ACN/10-K_2025-10-10_000146737325000217.htm","2025-10-10"),
        source("refinery","https://newsroom.accenture.com/news/2025/accenture-expands-ai-refinery-and-launches-new-industry-agent-solutions-to-accelerate-agentic-ai-adoption","AI Refinery and agent solutions announcement","AI agent builder"),
        source("synops","https://newsroom.accenture.com/news/2019/accenture-launches-synops-a-human-machine-operating-engine-designed-to-help-enterprises-achieve-sustainable-competitive-advantage","SynOps launch; continued mention verified in FY2025 filing","SynOps"),
        source("engineering","https://www.accenture.com/en/services/digital-engineering-manufacturing/engineering-services","Accenture engineering services","Manufacturing engineering"),
        source("ibm","https://www.ibm.com/consulting/advantage","IBM Consulting Advantage","Consulting Advantage"),
        source("nvidia","https://www.nvidia.com/en-us/data-center/products/ai-enterprise/","NVIDIA AI Enterprise","NVIDIA NIM")]
    a["filing_extraction"]["scopes"]=[scope("ACN","total","Total revenue","company",[{}])]
    for key,name,member in [("consulting","Consulting","ConsultingRevenue"),("managed","Managed Services","ManagedServicesRevenue")]:
        a["filing_extraction"]["scopes"].append(scope("ACN",key,name,"service_type",[{market:f"acn:{member}Member"}]))
    for key,name,member in [("americas","Americas","AmericasSegment"),("emea","EMEA","EMEASegment"),("asia_pacific","Asia Pacific","AsiaPacificSegment")]:
        a["filing_extraction"]["scopes"].append(scope("ACN",key,name,"segment",[{axis:f"acn:{member}Member"}]))
    a["revenue_tree_config"]={"root":"ACN:total","children":{"ACN:total":["ACN:consulting","ACN:managed"]}}
    a["offerings"]=[
        offering("ACN","ai_refinery","Accenture AI Refinery","ai_delivery_platform","Platform for building and adapting enterprise AI agents and industry workflows.","refinery",[
            component("agent_builder","AI agent builder","Builds and customizes agent teams without requiring application code.","refinery","named_tool"),
            component("industry_agents","Industry agent solutions","Preconfigured workflow solutions including underwriting and order-to-cash use cases.","refinery","solution_family")],
            ["Consulting","Managed Services"],"Enterprise transformation teams and business users.","Vendor describes deployment across public and private clouds; it is built on NVIDIA AI Enterprise."),
        offering("ACN","synops","SynOps","operations_delivery_platform","Operating approach and platform combining people, analytics and automation for business-process delivery.","synops",[
            component("analytics","Insights and intelligence","Analytics and AI capabilities supporting operational decisions.","synops","capability_not_sku"),
            component("talent","Human and machine delivery","Service professionals work with automation assets in business operations.","synops","service_capability")],
            ["Managed Services"],"Enterprise operations and business-process teams.","Delivered in managed operations engagements. Foundational capabilities are documented in the launch; availability of each historical asset is not independently revalidated."),
        offering("ACN","engineering_services","Accenture Engineering Services","professional_service","Engineering support across product design, manufacturing, systems, software and testing.","engineering",[
            component("design","Design and engineering","Engineering work for developing physical products and systems.","engineering","service_capability"),
            component("manufacturing","Manufacturing engineering","Support for shopfloor engineering, layout and production preparation.","engineering","service_capability"),
            component("software","Software engineering","Embedded software development and test automation.","engineering","service_capability")],
            ["Consulting","Managed Services"],"Engineering, manufacturing and industrial product organizations.","Professional project and delivery services, not a boxed software SKU.")]
    for o,ids in zip(a["offerings"],[["ACN:consulting","ACN:managed"],["ACN:managed"],["ACN:consulting","ACN:managed"]]):
        o["revenue_context_scope_ids"]=ids
        o["customer_scope_basis"]="Analyst-level delivery context, not an official assignment of this offering to either service-type revenue. Contracts can combine delivery activities."
    a["comparables"]=[comparison("ACN:ai_refinery","AI agent builder","IBM","IBM","IBM Consulting Advantage","AI-assisted tools supporting enterprise consulting and transformation delivery.","Accenture's agent builder and IBM's consulting delivery platform have different boundaries; no whole-service interchangeability or price parity is asserted.",["refinery","ibm"])]
    a["ecosystem_relationships"]=[{"anchor_id":"ACN:ai_refinery","peer_ticker":"NVDA","peer_company":"NVIDIA","peer_product":"NVIDIA AI Enterprise","relationship":"built_on_partner_technology","description":"Accenture explicitly states AI Refinery is built on NVIDIA AI Enterprise. This is a technology dependency, not a competitor match.","source_ids":["refinery","nvidia"]}]
    a["commercial_models"]=[{"id":"consulting","name":"Consulting","offering_type":"professional_service","monetization":"Project-based consulting and implementation engagements.","recognition":"Contract consideration and performance obligations govern recognition; named platform revenue is not separately assigned here.","source_id":"annual"},
        {"id":"managed","name":"Managed Services","offering_type":"managed_service","monetization":"Ongoing technology and business-process delivery engagements.","recognition":"Managed Services is a disclosed service-type revenue category, not SynOps-only revenue.","source_id":"annual"}]
    a["changes"]=[{"type":"historical_evidence_limit","offering_id":"ACN:synops","description":"SynOps is named in FY2025 reporting, while component descriptions rely on its 2019 launch. Historical component counts and performance claims are not carried forward.","source_id":"annual","effective_date":None}]
    for config in [n,m,a]:
        write(ROOT/"technology/inputs/offering_profiles"/(config["ticker"]+".json"),config)


if __name__ == "__main__":seed()
