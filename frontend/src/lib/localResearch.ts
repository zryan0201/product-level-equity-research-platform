export type EvidenceTopic = "offering" | "filing" | "comparison" | "revenue" | "gaps";

export interface LocalEvidence {
  id: string;
  topic: EvidenceTopic;
  title: string;
  text: string;
  keywords?: string;
  links: { label: string; href: string }[];
  view: "compare" | "revenue" | "evidence";
}

const aliases: [RegExp, string][] = [
  [/财报|季度|披露|文件/g, " filing "], [/产品|用途|功能/g, " offering "],
  [/对手|竞争|可比|对比|\b(compares?|competitors?|compete|competitive|peers?|vs)\b/gi, " comparison "],
  [/收入|营收|\b(revenue|sales)\b/gi, " revenue "],
  [/缺失|验证|核实|风险|不足|证据|来源|\b(sources?|evidence|missing|verify|verification|gaps?)\b/gi, " gaps "],
  [/\b(products?|offerings?|capabilities|use cases?|features?)\b/gi, " offering "],
  [/\b(filings?|quarterly|quarters?|edgar|sec|10-[qk]|20-f|20\d{2}\s*q[1-4])\b/gi, " filing "],
];

const stop = new Set("about all and are can current find for from had has have how into its latest much only say see show tell that the their them there this what when where which who why will with would you your".split(" "));

function tokenize(value: string) {
  const text = aliases.reduce((s, [pattern, word]) => s.replace(pattern, word), value.normalize("NFKC"));
  return (text.toLowerCase().match(/[a-z0-9]+[.-][a-z0-9]+|[a-z0-9]+/g) ?? [])
    .filter(word => word.length > 1 && !stop.has(word));
}

export function isTradeRequest(query: string) {
  return /\b(?:buy|sell|short|price target|trade recommendation)\b|买入|卖出|做空|目标价|买股票/i.test(query);
}

/** Rank only in-scope evidence. Query terms never become part of the response. */
export function rankLocalEvidence(query: string, items: LocalEvidence[], limit = 3): LocalEvidence[] {
  const terms = [...new Set(tokenize(query.slice(0, 240)))];
  if (!terms.length || isTradeRequest(query)) return [];
  // Intent is independent of coverage. Missing filings must not fall back to
  // a product description just because it happens to mention a filing.
  const intents: EvidenceTopic[] = ["offering", "filing", "comparison", "revenue", "gaps"];
  const topics = new Set(intents.filter(t => terms.includes(t)));
  if (topics.has("revenue") && topics.has("offering")) topics.delete("offering");
  if (topics.has("comparison")) topics.delete("offering");
  if (topics.has("filing") && !topics.has("offering") && !items.some(item => item.topic === "filing")) return [];
  const scope = topics.size ? items.filter(item => topics.has(item.topic)) : items;
  const rows = scope.map(item => ({
    item, title: tokenize(item.title), body: tokenize(item.text), keys: tokenize(item.keywords ?? ""),
  }));
  const has = (row: typeof rows[number], term: string) =>
    row.item.topic === term || row.title.includes(term) || row.body.includes(term) || row.keys.includes(term);
  const df = new Map(terms.map(t => [t, rows.filter(row => has(row, t)).length]));
  return rows.map(row => {
    const score = terms.reduce((sum, term) => {
      if (!has(row, term)) return sum;
      const n = df.get(term)!;
      const weight = Math.log(1 + (rows.length - n + 0.5) / (n + 0.5));
      return sum + weight * (row.item.topic === term ? 4 : row.title.includes(term) ? 3 : row.keys.includes(term) ? 2 : 1);
    }, 0);
    return { item: row.item, score };
  }).filter(row => row.score > 0)
    .sort((a, b) => b.score - a.score || a.item.id.localeCompare(b.item.id))
    .slice(0, limit).map(row => row.item);
}
