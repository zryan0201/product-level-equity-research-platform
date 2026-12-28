import {createHash} from "node:crypto";

// Human-reviewed issuer text is supplemental only: never promote a product
// from these snippets. Hash the excerpt, not a page we did not download.
const notes=[
  {id:"wavelogic",cik:936395,issued:"2024-01-18",name:"WaveLogic 6 Extreme",
    title:"Ciena · Vocus deployment plan",url:"https://investor.ciena.com/news/news-details/2024/Vocus-to-Roll-Out-1-6-Tbs-Technology-with-Cienas-WaveLogic-6-01-18-2024/default.aspx",
    quote:"WaveLogic 6 Extreme (WL6e) 1.6 Tb/s coherent technology across its long haul and metro links."},
  {id:"wavelogic",cik:936395,issued:"2024-11-11",name:"WaveLogic 6 Extreme",
    title:"Ciena · euNetworks deployment",url:"https://investor.ciena.com/news/news-details/2024/euNetworks-First-to-Deploy-1-6-Tbs-Coherent-Solution-in-Europe-with-Cienas-WaveLogic-6-Extreme-11-11-2024/default.aspx",
    quote:"WL6e uses 3nm silicon technology"},
  {id:"pse",cik:924613,issued:"2023-02-16",name:"PSE-6s",
    title:"Nokia · PSE-6s technical launch",url:"https://www.nokia.com/newsroom/nokia-launches-next-gen-coherent-optics-to-reduce-network-power-consumption-by-60-percent-mwc23/",
    quote:"PSE-6s tightly integrates the latest generation of 5nm coherent digital signal processors",
    supporting:["metro and datacenter interconnect (DCI) applications"]},
];

export function reviewedContext(product) {
  return notes.filter(n=>n.id===product.id && n.cik===product.cik && n.name===product.name)
    .flatMap(n=>[n.quote,...n.supporting??[]].map(quote=>({
      ticker:product.ticker,cik:n.cik,name:n.name,via:"reviewed",issued:n.issued,
      checked:"2026-12-28",title:n.title,url:n.url,quote,sourceType:"Issuer release",
      digestScope:"excerpt",sha256:createHash("sha256").update(quote).digest("hex"),
    })));
}
