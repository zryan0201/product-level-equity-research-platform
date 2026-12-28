// Search vocabulary, not a map of companies to competitors. A topic must also
// occur in an actual filing. Keep specific capabilities ahead of broad markets.
export const capabilities = [
  "network automation","service orchestration","service lifecycle management","network inventory",
  "optical networking","optical transport","coherent optics","optical interconnects","data center interconnect",
  "routing and switching","ethernet switching","data center networking","network management","network infrastructure",
  "accelerated computing","data center gpus","discrete gpus","graphics processing units","ai accelerators",
  "high performance computing","high bandwidth memory","flash memory","semiconductor equipment",
  "endpoint security","endpoint detection and response","cloud security","network security","identity protection",
  "identity management","privileged access","security operations","zero trust","threat intelligence",
  "ai agents","ai-powered agents","agentic ai","large language models","generative ai","machine learning",
  "data integration","data warehousing","data analytics","data management","business intelligence",
  "cloud infrastructure","cloud computing","cloud storage","database management","enterprise resource planning",
  "customer relationship management","marketing automation","digital marketing","creative software",
  "document management","digital media","video conferencing","project management","workflow automation",
  "payment processing","online brokerage","options trading","cryptocurrency trading","digital payments",
  "digital advertising","search advertising","e-commerce","cloud gaming","video streaming","mobile gaming",
  "brokerage services","investment advisory","wealth management","asset management","margin lending",
  "retail stores","membership warehouses","grocery delivery","pharmacy services","private label",
  "health insurance","life insurance","medical equipment","diagnostic testing","food service",
  "freight transportation","renewable energy","wind energy","natural gas","commercial banking",
  "autonomous driving","electric vehicles","energy storage","solar energy","medical devices","clinical trials",
];

export const normalizeText=(s:string)=>s.toLowerCase().replace(/[®™]/g,"").replace(/\s+/g," ").trim();

export function passages(text:string) {
  return text.replace(/([^\n.!?;:])\n(?=[a-z])/g,"$1 ").split(/\n|(?<!\b(?:Inc|Co|Ltd|Corp)\.)(?<=[.!?])\s+(?=[A-Z])/)
    .map(s=>s.trim()).filter(s=>s.length>32 && s.length<=1400);
}

export const provider = /\b(?:we (?:also |primarily )?(?:offer|provide|deliver|develop|market|enable|sell|introduced|launched)|we are (?:a|an) [^.]{0,55}provider|our [^.]{0,65}(?:platform|solutions?|portfolio|products?|technolog\w+|software|services?|offerings?|systems?|capabilities)|(?:platform|solution|software) (?:provides|enables|offers|delivers)|designed to enable customers|(?:offers|provides) (?:a |an )?[^.]{0,35}(?:service|platform|solution|tools?|security))\b/i;
export const weak = /\b(?:risk factors?|forward-looking|adoption of|growing demand for|adverse (?:impact|effect)|inability to|dependent on|dependencies|we believe|we expect|third-party ecosystem|independent .{0,30} vendors|compete with|competes with|may not|may adversely|could adversely|investments? in|rely on|reliant on|third-party providers?|purchases? from|as a customer|our suppliers|supplied by|our use of|we use|we depend|depend on|cost of|loss of|threats? to|we compete|competition from|competitors?|risks? associated|may compete|vendors? of)\b/i;
