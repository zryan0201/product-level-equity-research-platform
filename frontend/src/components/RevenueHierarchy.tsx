import { Fragment, useState } from "react";
import { ChevronDown, ChevronRight, FileCheck2, Layers3 } from "lucide-react";
import type { OfferingRevenue, RevenueTreeNode } from "../api/types";

const money = (n: number) => (n < 0 ? "-$" : "$") + (Math.abs(n) / 1e6).toLocaleString("en-US", {maximumFractionDigits: 3}) + "M";
const pct = (n: number | null) => n == null ? "Unavailable" : n.toFixed(2) + "%";

export default function RevenueHierarchy({root, rows, onEvidence, onOfferings, hasOfferings}: {
  root: RevenueTreeNode; rows: OfferingRevenue[]; onEvidence: (r: OfferingRevenue) => void;
  onOfferings?: (r: OfferingRevenue) => void; hasOfferings?: (r: OfferingRevenue) => boolean;
}) {
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const facts = Object.fromEntries(rows.map(r => [r.scope_id, r]));
  const toggle = (id: string) => setCollapsed(previous => {
    const next = new Set(previous); next.has(id) ? next.delete(id) : next.add(id); return next;
  });
  const render = (node: RevenueTreeNode, depth = 0): React.ReactNode => {
    const row = facts[node.scope_id];
    if (!row) return null;
    const expandable = node.children.length > 0;
    const open = !collapsed.has(node.scope_id);
    const rounded = row.value_qualifier === "reported_rounded";
    return <Fragment key={node.scope_id}>
      <tr className={depth ? "hierarchy-child" : "hierarchy-total"}>
        <td style={{paddingLeft: 10 + depth * 20}}>
          {expandable ? <button className="offering-drill" aria-expanded={open} aria-label={`${open ? "Collapse" : "Expand"} ${row.name}`} onClick={() => toggle(node.scope_id)}>
            {open ? <ChevronDown size={16}/> : <ChevronRight size={16}/>} {row.name}</button> : <span>{row.name}</span>}
          <small>{rounded ? "Rounded official disclosure" : row.method === "sum_disclosed_geographies" ? "Calculated subtotal" : "Direct filing fact"}</small>
          {hasOfferings?.(row) && <button className="offering-icon" title="Associated offerings, not a revenue allocation" aria-label={`Show offerings associated with ${row.name}`} onClick={() => onOfferings?.(row)}><Layers3 size={17}/></button>}
          {node.unavailable_note && <small className="hierarchy-note">{node.unavailable_note.replace(
            "U.S. Government / Commercial amounts are not verified for this period.",
            "U.S. Government / Commercial split: no supporting figures linked for this period."
          )}</small>}
        </td>
        <td>{rounded ? "~ " : ""}{money(row.revenue_amount!)}</td>
        <td>{rounded ? "~ " : ""}{pct(row.share_of_company_percent)}</td><td>{depth ? `${rounded ? "~ " : ""}${pct(node.share_of_parent_percent)}` : "Not applicable"}</td>
        <td>{rounded && row.yoy_percent != null ? "~ " : ""}{pct(row.yoy_percent)}</td>
        <td><button className="offering-icon" title="Inspect revenue evidence" aria-label={`Inspect ${row.name} revenue evidence`} onClick={() => onEvidence(row)}><FileCheck2 size={18}/></button></td>
      </tr>
      {expandable && open && <>
        {node.children.map(child => render(child, depth + 1))}
        {node.reconciliation === "within_reported_rounding" && <tr><td colSpan={6} className="hierarchy-reconciliation">
          {row.name}: rounded child disclosures differ from the parent by {money(node.child_sum_difference ?? 0)}; within {money(node.rounding_tolerance ?? 0)} combined rounding tolerance. No amounts are adjusted.
        </td></tr>}
      </>}
    </Fragment>;
  };
  return <div className="offering-table-scroll"><table className="offering-table hierarchy-table" aria-label="Revenue hierarchy">
    <thead><tr><th>Revenue scope</th><th>Revenue</th><th>Company share</th><th>Parent share</th><th>YoY</th><th>Evidence</th></tr></thead>
    <tbody>{render(root)}</tbody></table></div>;
}
