import { Workflow } from "lucide-react";
import { Link } from "react-router-dom";

// Company searches must not silently inherit the first product in a catalog.
export function agentPath(ticker:string, offeringId?:string) {
  const scope:Record<string,string> = offeringId ? {offering:offeringId} : {scope:"company"};
  return `/research/${encodeURIComponent(ticker)}?${new URLSearchParams(scope)}`;
}

export function CompanyAgentLink({ticker, catalogMatch, compact=false}:{
  ticker:string; catalogMatch?:string; compact?:boolean;
}) {
  const label = `Research agent for ${ticker}`;
  return <Link className="company-agent-link" to={agentPath(ticker)}
    state={{openAgent:true,catalogMatch}} title={label} aria-label={label}>
    <Workflow aria-hidden="true" size={16}/>{!compact && "Research agent"}
  </Link>;
}
