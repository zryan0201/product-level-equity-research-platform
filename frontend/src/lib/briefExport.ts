import type {Investigation} from "./researchAgent.ts";

export function briefFields(review:Investigation|null) {
  if(!review) return {};
  const selected=review.criteria?.shortlist;
  const records=review.findings.flatMap(f=>{
    const pair=f.product??f.filingPair;
    if(!pair || !selected?.includes(pair.ticker)) return [];
    return [{ticker:pair.ticker,cik:pair.cik,anchor:pair.anchor,
      ...(f.product ? {product:f.label,similarity_percent:f.similarity?.percent??null} :
        {scope:f.label,disclosure_overlap_percent:f.similarity?.percent??null}),
      coverage_percent:f.similarity?.coverage}];
  });
  return {agent_review:review,...(!selected ? {} : review.goal==="filings" ?
    {selected_filing_comparisons:records} : {selected_comparables:records})};
}

export function download(value: unknown, filename: string) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:"application/json"}));
  const a = document.createElement("a"); a.href=url; a.download=filename; a.click();
  setTimeout(() => URL.revokeObjectURL(url),1000);
}
