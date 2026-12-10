import { useEffect, useState } from "react";
import { isWarm } from "../api/client";

/** Loading indicator that, if the wait drags on (free-tier backend cold start),
 *  explains what's happening instead of leaving a silent spinner. */
export default function LoadingHint({ label }: { label: string }) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (isWarm()) return;
    const t = setTimeout(() => setSlow(!isWarm()), 3500);
    return () => clearTimeout(t);
  }, []);
  return (
    <div className="flex flex-col items-center justify-center gap-2 text-sm text-dim">
      <span className="inline-flex items-center gap-2">
        <span className="h-3 w-3 rounded-full border-2 border-accent2/70 border-t-transparent animate-spin" />
        {label}
      </span>
      {slow && (
        <span className="text-xs text-faint max-w-xs text-center">
          {import.meta.env.DEV
            ? "Still waiting for the local API. Check that the backend terminal is running."
            : "The hosted API may be waking up. The first request can take a little longer."}
        </span>
      )}
    </div>
  );
}
