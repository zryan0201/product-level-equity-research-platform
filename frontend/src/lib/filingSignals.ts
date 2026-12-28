import { capabilities, normalizeText, passages, provider, weak } from "./capabilities.ts";

export const filingTopic="Annual filing overlap";
export const filingLabels={use:"Business activities",features:"Delivery & channels",context:"Customer groups"};
type Field=keyof typeof filingLabels;
type Rule=[string,RegExp];
const dictionary:Record<Field,Rule[]>={
  use:[
    ...capabilities.map((term):Rule=>[term,new RegExp("\\b"+term.replace(/[- ]/g,"[ -]?")+"\\b","i")]),
    ["Brokerage",/\bbrokerage\b/i],["Trading",/\btrad(?:e|ing|es)\b/i],
    ["Investing",/\binvest(?:ing|ment services)\b/i],["Lending",/\b(?:lending|loans?)\b/i],
    ["Banking",/\bbanking\b/i],["Asset management",/\basset management\b/i],
    ["Custody",/\bcustody\b/i],["Insurance",/\binsurance (?:coverage|products|services|policies)\b/i],
    ["Payments",/\bpayments?\b/i],["Cards",/\b(?:debit|credit) cards?\b/i],
    ["Retail",/\bretail(?:ers?|ing)?\b(?! (?:customers?|investors?|clients?|traders?))/i],
    ["Merchandise",/\bmerchandise\b/i],["Grocery",/\bgrocer(?:y|ies)\b/i],["Pharmacy",/\bpharmac(?:y|ies)\b/i],
    ["Logistics",/\blogistics\b/i],["Transportation",/\btransportation\b/i],
    ["Manufacturing",/\bmanufactur(?:e|ing)\b/i],["Semiconductors",/\bsemiconductors?\b/i],
    ["Networking",/\bnetworking\b/i],["Cybersecurity",/\bcybersecurity\b/i],
    ["AI",/\b(?:AI|artificial intelligence)\b/i],["Analytics",/\banalytics\b/i],
    ["Advertising",/\badvertising\b/i],["Streaming",/\bstreaming\b/i],
    ["Healthcare",/\bhealth ?care\b/i],["Medicines",/\b(?:medicines?|pharmaceuticals?|therapies)\b/i],
    ["Energy",/\b(?:electricity|natural gas|renewable energy)\b/i],
    ["Food service",/\b(?:restaurants?|food service)\b/i],
  ],
  features:[
    ["Mobile",/\bmobile (?:apps?|platforms?|applications?|devices?)\b/i],
    ["Online",/\b(?:online|web[- ]based|websites?|e[- ]?commerce|internet)\b/i],
    ["Physical locations",/\b(?:stores|branches|warehouses?|restaurants?)\b/i],
    ["Subscription",/\bsubscriptions?\b/i],["Membership",/\bmemberships?\b/i],
    ["Distribution",/\b(?:distributors?|resellers?|dealers?)\b/i],
    ["Direct sales",/\b(?:direct (?:sales|distribution)|directly to)\b/i],
    ["Cloud",/\b(?:cloud|saas)\b/i],["On premises",/\bon[- ]premises?\b/i],
    ["Software",/\bsoftware\b/i],["Hardware",/\bhardware\b/i],["API",/\bAPIs?\b/i],
    ["Digital platform",/\b(?:digital|trading|investment|financial|technology|brokerage) platforms?\b/i],
    ["Delivery",/\b(?:deliveries|home delivery|shipping|pickup)\b/i],
  ],
  context:[
    ["Individuals",/\b(?:individuals?|consumers?|households?|retail (?:customers?|investors?|clients?))\b/i],
    ["Investors",/\b(?:investors?|traders?)\b/i],["Institutions",/\b(?:institutions?|institutional)\b/i],
    ["Enterprise",/\b(?:enterprises?|large (?:companies|organizations|businesses))\b/i],
    ["Small business",/\b(?:small businesses|small and medium|SMBs?)\b/i],
    ["Commercial",/\b(?:commercial (?:customers?|clients?|sector)|business customers?)\b/i],
    ["Government",/\b(?:governments?|public sector)\b/i],["Developers",/\bdevelopers?\b/i],
    ["Merchants",/\bmerchants?\b/i],["Members",/\bmembers\b/i],["Patients",/\bpatients?\b/i],
    ["Healthcare providers",/\b(?:healthcare providers?|hospitals?|physicians?)\b/i],
    ["Service providers",/\bservice providers?\b/i],
  ],
};

export function filingTags(field:Field,lines:string[]) {
  return dictionary[field].filter(([,rx])=>lines.some(line=>rx.test(line))).map(([tag])=>tag);
}

const business=/\b(?:we (?:also |primarily )?(?:operate|sell|manufacture|market|distribute|design|serve|develop|manage|build)|our (?:customers|clients|members|business|services|products|platforms?|stores|systems|brokerage)|(?:platform|business|service|products?) (?:allows?|enables?|offers?|provides?|includes?))\b/i;
const exclude=/\b(?:may|might|could|intend|plan to|will|no longer|not|never|discontinued|formerly|risks?|subject to|legal proceedings|litigation|regulations?|compliance with|third.party|supplier|expense|we purchase|dependence on|we rely)\b/i;

// Keep the user's scope literal in every excerpt, even if this withholds a score.
export function filingExcerpts(text:string,scope:string) {
  const term=normalizeText(scope);
  const exact=term ? new RegExp("(?:^|[^a-z0-9])"+term.replace(/[.*+?^${}()|[\]\\]/g,"\\$&")+"(?![a-z0-9])") : null;
  const seen=new Set<string>();
  const out:string[]=[];
  for(const line of passages(text)){
    if(line.length>650 || !text.includes(line) || (exact && !exact.test(normalizeText(line))) ||
        weak.test(line) || exclude.test(line) || !(provider.test(line) || business.test(line))) continue;
    const tags=(Object.keys(dictionary) as Field[]).flatMap(k=>filingTags(k,[line]));
    if(!tags.some(t=>!seen.has(t))) continue;
    tags.forEach(t=>seen.add(t));
    out.push(line);
    if(out.length===8) break;
  }
  return out;
}
