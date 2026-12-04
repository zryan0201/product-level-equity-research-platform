import { calculateSensitivity, scenarioBlockReason, type RevenueAnchor } from "./research";

export interface ScenarioPeriod { start: string; end: string }
export interface SavedScenario {
  id: string; ticker: string; name: string; note: string; createdAt: string; updatedAt: string;
  anchor: RevenueAnchor; offering: {id:string; name:string} | null;
  target: ScenarioPeriod; activity: number; price: number;
}
export const SCENARIO_LIMIT = 12;
export const scenarioStorageKey = (ticker:string) => `product-intel:revenue-scenarios:v1:${ticker}`;
export const todayUTC = () => new Date().toISOString().slice(0,10);
const day = 86400000;

function dateValue(value:string):number {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return NaN;
  const n=Date.parse(`${value}T00:00:00Z`);
  return Number.isFinite(n) && new Date(n).toISOString().slice(0,10)===value ? n : NaN;
}
function shiftMonths(value:string,months:number,preserveMonthEnd=false) {
  const d=new Date(dateValue(value));
  const end=new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+months+1,0));
  const isMonthEnd=d.getUTCDate()===new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+1,0)).getUTCDate();
  const date=preserveMonthEnd && isMonthEnd ? end.getUTCDate() : Math.min(d.getUTCDate(),end.getUTCDate());
  return new Date(Date.UTC(end.getUTCFullYear(),end.getUTCMonth(),date)).toISOString().slice(0,10);
}

export function futureBaselineReason(anchor:RevenueAnchor | undefined, asOf=todayUTC()):string | null {
  const reason=scenarioBlockReason(anchor);
  if(reason || !anchor) return reason;
  const r=anchor.observation, days=(dateValue(r.period_end)-dateValue(r.period_start))/day+1;
  if(!Number.isFinite(days) || !Number.isFinite(dateValue(asOf))) return "The baseline dates are invalid.";
  if(r.period_end>asOf) return "The baseline reporting period has not ended.";
  if(r.source_filed_date && (!Number.isFinite(dateValue(r.source_filed_date)) || r.source_filed_date>asOf))
    return "The disclosure date is invalid or in the future.";
  if(r.period_type==="Q" ? days<75 || days>105 : days<350 || days>380)
    return "A full quarter or full year is required; partial and year-to-date periods are not annualized.";
  return null;
}

// These are explicit assumed windows, never issuer-confirmed fiscal calendars.
export function futurePeriods(anchor:RevenueAnchor | undefined, asOf=todayUTC()):ScenarioPeriod[] {
  if(!anchor || futureBaselineReason(anchor,asOf)) return [];
  const step=anchor.observation.period_type==="Q" ? 3 : 12, out:ScenarioPeriod[]=[];
  for(let i=1;i<=80 && out.length<4;i++) {
    const period={start:shiftMonths(anchor.observation.period_start,i*step),end:shiftMonths(anchor.observation.period_end,i*step,true)};
    if(period.end>asOf && period.start>anchor.observation.period_end) out.push(period);
  }
  return out;
}

export function calculateProjection(anchor:RevenueAnchor | undefined, target:ScenarioPeriod | null,
  activity:number, price:number, acknowledged:boolean, asOf=todayUTC()) {
  if(!anchor || !target || futureBaselineReason(anchor,asOf) ||
    !futurePeriods(anchor,asOf).some(p=>p.start===target.start && p.end===target.end)) return null;
  const base=calculateSensitivity(anchor,activity,price,acknowledged);
  if(!base) return null;
  const {periodStart,periodEnd,...values}=base;
  return {...values,classification:"user_assumption_revenue_scenario",target,baselinePeriod:{start:periodStart,end:periodEnd},
    asOf,calendarStatus:"assumed_not_company_confirmed",isModelForecast:false,
    changeBasis:"cumulative_change_from_selected_baseline_not_annualized",
    limitations:["Conditional on user assumptions; no fitted model, forecast accuracy or probability is claimed.",
      "Same revenue scope and currency. No allocation to products, no competitor attribution and no automatic annualization.",
      "Future dates are assumed from the baseline calendar, not issuer-confirmed fiscal dates. No day-count scaling is applied.",
      "Mix, currency and recognition timing are assumed unchanged. Rounded baseline precision is retained."]};
}

export function baselineSignature(anchor:RevenueAnchor):string {
  return JSON.stringify([anchor.id,anchor.scopeId,anchor.name,anchor.granularity,anchor.relation,anchor.observation]);
}
export function comparisonKey(s:SavedScenario):string {
  return JSON.stringify([s.ticker,baselineSignature(s.anchor),s.target.start,s.target.end]);
}
export function matchingBaseline(s:SavedScenario,anchors:RevenueAnchor[]) {
  return anchors.find(a=>baselineSignature(a)===baselineSignature(s.anchor));
}
export function savedProjection(s:SavedScenario,anchors:RevenueAnchor[]) {
  const anchor=matchingBaseline(s,anchors);
  return anchor ? calculateProjection(anchor,s.target,s.activity,s.price,true,s.updatedAt.slice(0,10)) : null;
}

export function parseScenarioBook(raw:string | null,ticker:string):SavedScenario[] {
  if(raw===null) return [];
  const b=JSON.parse(raw);
  if(b?.schemaVersion!==1 || b.ticker!==ticker || !Array.isArray(b.scenarios) || b.scenarios.length>SCENARIO_LIMIT)
    throw new Error("Unsupported scenario book. Existing data was not overwritten.");
  const ids=new Set<string>();
  for(const s of b.scenarios) {
    if(!s || s.ticker!==ticker || typeof s.id!=="string" || !s.id || s.id.length>100 || ids.has(s.id)
      || typeof s.name!=="string" || !s.name.trim() || s.name.length>60 || typeof s.note!=="string" || s.note.length>600
      || typeof s.createdAt!=="string" || typeof s.updatedAt!=="string" || !Number.isFinite(Date.parse(s.createdAt)) || !Number.isFinite(Date.parse(s.updatedAt))
      || s.createdAt>s.updatedAt || !s.anchor?.observation || typeof s.anchor.id!=="string"
      || typeof s.anchor.name!=="string" || typeof s.anchor.scopeId!=="string" || typeof s.anchor.granularity!=="string"
      || !["named_reference","reporting_context"].includes(s.anchor.relation)
      || s.offering!==null && (typeof s.offering?.id!=="string" || typeof s.offering?.name!=="string")
      || !calculateProjection(s.anchor,s.target,s.activity,s.price,true,s.updatedAt.slice(0,10)))
      throw new Error("Saved scenario validation failed. Existing data was not overwritten.");
    ids.add(s.id);
  }
  return b.scenarios;
}

export function updateScenarioBook(storage:Pick<Storage,"getItem"|"setItem">,ticker:string,
  action:{save:SavedScenario}|{remove:string}):SavedScenario[] {
  const key=scenarioStorageKey(ticker), current=parseScenarioBook(storage.getItem(key),ticker);
  const next="save" in action ? [...current.filter(s=>s.id!==action.save.id),action.save] : current.filter(s=>s.id!==action.remove);
  if(next.length>SCENARIO_LIMIT) throw new Error(`The limit is ${SCENARIO_LIMIT} saved scenarios per company.`);
  const raw=JSON.stringify({schemaVersion:1,ticker,scenarios:next});
  parseScenarioBook(raw,ticker);
  storage.setItem(key,raw);
  return next;
}

export function scenarioExport(ticker:string, scenarios:SavedScenario[], anchors:RevenueAnchor[]) {
  return {schemaVersion:1,ticker,exportedAt:new Date().toISOString(),
    policy:{userAssumptions:true,isModelForecast:false,productAllocation:false,competitorAttribution:false,
      independentProbabilities:false,storage:"this_browser_only_not_cloud_synced"},
    scenarios:scenarios.map(s=>({...s,result:savedProjection(s,anchors),
      baselineStatus:matchingBaseline(s,anchors) ? "matches_current_evidence" : "unavailable_or_changed_do_not_compare"}))};
}
