// Run offline from the request path. Only reviewed URLs and exact, short,
// reproducible passages are eligible. No shell, cookies or SEC credentials
// are passed to the PDF reader. A changed document requires re-review.
import {spawnSync} from "node:child_process";
import {createHash} from "node:crypto";
import {writeFileSync,renameSync} from "node:fs";
import {permittedRead,limitedBytes} from "../server/webSources.mjs";
import {issuerDocument} from "../server/edgar.mjs";
import {filingText} from "../server/filingEvidence.mjs";
import inventory from "../src/lib/productSources.json" with {type:"json"};

const sheets=[
  {id:"pse",title:"ASN · Subsea coherent optics",sourceType:"Technical release",issued:"2023-03-15",
    url:"https://www.asn.com/wp-content/uploads/2024/02/Press-Release-PSE6-SubOptic.pdf",page:1,
    quote:/PSE-6s powers the next generation of coherent transport at up to 1\.2\s*Tb\/s of capacity per wavelength/i},
  {id:"crosswork",title:"Cisco · Crosswork NSO",sourceType:"Product datasheet",page:3,
    url:"https://www.cisco.com/c/en/us/products/collateral/cloud-systems-management/network-services-orchestrator/datasheet-c78-734576.pdf",
    quote:/multivendor, cross-domain automation platform for service providers and large enterprises, Cisco®? Crosswork Network Services Orchestrator/i},
  {id:"falcon",title:"CrowdStrike · Falcon Insight XDR",sourceType:"Product datasheet",page:1,
    url:"https://www.crowdstrike.com/wp-content/uploads/2024/09/crowdstrike-falcon-insight-xdr-data-sheet.pdf",
    quote:/Falcon Insight XDR The world.s leading AI-powered platform for unified endpoint detection and response \(EDR\) and extended detection and response \(XDR\)/i},
];
const exhibits=[
  {id:"wavelogic",title:"Ciena · 8-K · Exhibit 99.2 · FY2026 Q4 slide 14",sourceType:"Investor presentation",issued:"2026-12-10",
    accession:"0001628280-26-078279",file:"ex9922026q4earningsprese.htm",
    quote:/WaveLogic 6 Extreme, the industry.s only commercially deployed 1\.6T coherent solution/i},
  {id:"blueplanet",title:"Ciena · 10-K · Business",sourceType:"10-K",issued:"2026-12-11",
    accession:"0001628280-26-078523",file:"cien-20261031.htm",
    quote:/Blue Planet Automation Software\. This software includes a suite of solutions for inventory management, multi-domain service orchestration, multi-cloud orchestration/i},
  // Multi-CIK exhibits are excluded from automated search. This particular
  // passage is attributed explicitly to Nokia, not the merger counterparty.
  {id:"pse",title:"Nokia · Form 425 · Optical portfolio",sourceType:"SEC Form 425",issued:"2024-06-28",
    accession:"0001193125-24-171499",file:"d862617d425.htm",
    quote:/Nokia:\s*•\s*PSE-V and PSE-6s chipsets \(PSE-6s: 1\.2 Tb\/s per wavelength\)/i},
];

const records=[];
const get=id=>inventory.find(p=>p.id===id);
function record(doc,url,text,sha256) {
  const {id,title,sourceType,issued,page}=doc;
  const {ticker,cik,name}=get(id);
  const quote=text.replace(/\s+/g," ").match(doc.quote)?.[0];
  if (!quote || !quote.includes(name) || quote.split(/\s+/).length>25) throw Error("Review source: "+id+" "+title);
  const supporting=[];
  if (id==="pse" && page) {
    const reach=text.replace(/\s+/g," ").match(/challenging long-haul and subsea links/i)?.[0];
    if (!reach) throw Error("Check ASN reach disclosure");
    supporting.push(reach);
  }
  records.push({supporting,id,ticker,cik,name,sourceType,issued,page,title,url,quote,sha256,checked:new Date().toISOString()});
}
for (const doc of sheets) {
  const r=await permittedRead(doc.url,AbortSignal.timeout(12000));
  if (!r.headers.get("content-type")?.includes("application/pdf")) throw Error("Not a PDF");
  const bytes=await limitedBytes(r,8000000);
  if (bytes.subarray(0,5).toString()!=="%PDF-") throw Error("Invalid PDF");
  const p=String(doc.page);
  const result=spawnSync("pdftotext",["-f",p,"-l",p,"-","-"],{input:bytes,timeout:6000,encoding:"utf8",
    maxBuffer:300000,env:{PATH:process.env.PATH}});
  if (result.status!==0) throw Error("Check pdftotext and PDF: "+doc.id);
  record(doc,doc.url,result.stdout,createHash("sha256").update(bytes).digest("hex"));
}
for (const doc of exhibits) {
  const file=await issuerDocument(get(doc.id).cik,doc.accession,doc.file,AbortSignal.timeout(12000));
  record(doc,file.url,filingText(file.html),file.sha256);
}
const out=new URL("../server/productEvidence.json",import.meta.url);
const temp=new URL(out.href+".tmp");
writeFileSync(temp,JSON.stringify(records,null,2)+"\n");
renameSync(temp,out);
console.log("Checked",records.length,"official documents");
