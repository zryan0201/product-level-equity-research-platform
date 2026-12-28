import {Parser} from "htmlparser2";

// EDGAR exhibits can supply slide transcripts as text beside slide images.
// Do not extract scripts, XBRL header facts or template contents.
export function filingText(html) {
  const skip=new Set(["script","style","head","ix:hidden","ix:header","noscript","svg","template"]);
  const parts=[];
  let depth=0;
  const parser=new Parser({
    onopentag(t,attrs) {
      if (depth || skip.has(t) || "hidden" in attrs || attrs["aria-hidden"]==="true" ||
          /display\s*:\s*none|visibility\s*:\s*hidden/i.test(attrs.style??"")) depth++;
      else if (/^(?:div|br|p|li|tr|td|h[1-6])$/.test(t)) parts.push(" ");
    },
    ontext(s) {if (!depth) parts.push(s);},
    onclosetag() {if (depth) depth--;},
  });
  parser.end(html);
  return parts.join("").replace(/\s+/g," ").trim();
}

export function filingPassage(item,doc,row,rule) {
  const text=filingText(doc.html);
  const term=item.name.replace(/[.*+?^${}()|[\]\\]/g,"\\$&").replaceAll(" ","[™®\\s]+");
  const name=new RegExp("\\b"+term+"(?![a-z0-9-])","gi");
  // A matching full-text search result is only a pointer. Require the actual
  // model and its use in the same short contiguous passage in the document.
  for (const hit of text.matchAll(name)) {
    const area=text.slice(Math.max(0,hit.index-100),hit.index+hit[0].length+170);
    const pos=Math.min(hit.index,100);
    const right=area.slice(pos).split(/[;•▪|]|\.\s+(?!This software )(?=[A-Z])/)[0];
    const left=area.slice(0,pos).split(/[;•▪|]|\.\s+(?!This software )(?=[A-Z])/).at(-1);
    const sentence=left+right;
    const use=rule.evidence.exec(sentence);
    if (item.name.startsWith("WaveLogic") && /\bWaveLogic\b/i.test(left+right.slice(hit[0].length))) continue;
    if (!use || rule.context && !rule.context.test(sentence) ||
        /\b(?:discontinued|not supported|does not|competitor|third.party|unrelated|no longer|retired|do not|compete with|instead of|lack of)\b/i.test(sentence)) continue;
    const begin=Math.min(left.length,use.index);
    const end=Math.max(left.length+hit[0].length,use.index+use[0].length);
    const suffix=sentence.slice(end).match(/^\s+(?:and response|and protection|and analysis)\b/i)?.[0]??"";
    const quote=sentence.slice(begin,end+suffix.length).trim();
    if (quote.split(/\s+/).length>24) continue;
    const deck=/present|prese\.htm|slides/i.test(row.file);
    const type=deck ? "Investor presentation" : row.form;
    return {ticker:item.ticker,cik:item.cik,name:item.name,via:"filing",url:doc.url,
      title:`${row.form}${row.type===row.form?"":" · "+row.type} · ${deck?"Earnings presentation":item.name}`,
      quote,checked:doc.checked,issued:row.date,sourceType:type,sha256:doc.sha256};
  }
}
