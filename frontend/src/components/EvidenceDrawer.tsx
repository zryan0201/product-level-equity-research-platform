import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { EvidenceResponse } from "../api/types";

export default function EvidenceDrawer({
  ticker,
  open,
  onClose,
}: {
  ticker: string;
  open: boolean;
  onClose: () => void;
}) {
  const [data, setData] = useState<EvidenceResponse | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!open) return;
    setLoading(true);
    api
      .evidence(ticker)
      .then(setData)
      .catch(() => setData(null))
      .finally(() => setLoading(false));
  }, [open, ticker]);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    if (open) window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  const items = data?.evidence ?? [];
  const urls = items.filter((e) => e.kind === "url");
  const snippets = items.filter((e) => e.kind === "snippet");
  // unique EDGAR urls
  const edgar = Array.from(new Set(urls.map((u) => u.value)));

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-void/60 backdrop-blur-sm" onClick={onClose}>
      <div
        className="h-full w-full max-w-md card !rounded-none !rounded-l-2xl border-l border-edge overflow-y-auto animate-floatup"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="sticky top-0 bg-panel/90 backdrop-blur-md border-b border-edge px-5 py-4 flex items-center justify-between">
          <div>
            <div className="text-sm text-dim">Evidence</div>
            <div className="font-semibold">{ticker} · source trail</div>
          </div>
          <button onClick={onClose} className="chip hover:!text-ink">
            close <span className="kbd">esc</span>
          </button>
        </div>

        <div className="p-5 space-y-5">
          <p className="text-xs text-faint">
            Every figure on this page traces back to a primary SEC filing. Snippets are verbatim
            extracts; links open the filing on EDGAR.
          </p>

          {loading && <div className="text-sm text-dim">Loading evidence…</div>}

          {data?.sec_filing_url && (
            <a
              href={data.sec_filing_url}
              target="_blank"
              rel="noreferrer"
              className="block card !bg-accent/10 border-accent/40 px-4 py-3 hover:!bg-accent/20 transition"
            >
              <div className="text-sm font-medium flex items-center gap-2">
                <FileIcon /> Latest annual filing on SEC EDGAR
              </div>
              <div className="text-xs text-dim truncate mt-0.5">{data.sec_filing_url}</div>
            </a>
          )}

          {edgar.length > 1 && (
            <div>
              <div className="text-xs uppercase tracking-wide text-faint mb-2">Filing links</div>
              <div className="space-y-1.5">
                {edgar.map((u) => (
                  <a
                    key={u}
                    href={u}
                    target="_blank"
                    rel="noreferrer"
                    className="block text-xs text-accent2 hover:underline truncate"
                  >
                    {u}
                  </a>
                ))}
              </div>
            </div>
          )}

          <div>
            <div className="text-xs uppercase tracking-wide text-faint mb-2">
              Verbatim extracts ({snippets.length})
            </div>
            <div className="space-y-3">
              {snippets.map((s, i) => (
                <figure key={i} className="card px-3 py-2.5">
                  <div className="mb-1 flex items-center gap-2">
                    <span className="chip !py-0 text-[10px]">{labelCtx(s.context)}</span>
                    {s.product_lane_label && (
                      <span className="text-[11px] text-faint truncate">{s.product_lane_label}</span>
                    )}
                  </div>
                  <blockquote className="text-[13px] leading-relaxed text-ink/90">
                    “{s.value}”
                  </blockquote>
                </figure>
              ))}
              {snippets.length === 0 && !loading && (
                <div className="text-sm text-faint">No text snippets recorded for this company.</div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function labelCtx(c: string): string {
  if (c.startsWith("revenue_source")) return "revenue · src " + c.split("_").pop();
  if (c === "named_products") return "products";
  return c;
}

function FileIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <path d="M14 2v6h6" />
    </svg>
  );
}
