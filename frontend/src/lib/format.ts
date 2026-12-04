export function money(v: number | null | undefined, unit = "USD"): string {
  if (v == null) return "—";
  const sym = unit === "USD" ? "$" : "";
  const suffix = unit === "USD" ? "" : ` ${unit}`;
  const abs = Math.abs(v);
  let s: string;
  if (abs >= 1e12) s = (v / 1e12).toFixed(2) + "T";
  else if (abs >= 1e9) s = (v / 1e9).toFixed(2) + "B";
  else if (abs >= 1e6) s = (v / 1e6).toFixed(1) + "M";
  else if (abs >= 1e3) s = (v / 1e3).toFixed(0) + "K";
  else s = v.toFixed(0);
  return `${sym}${s}${suffix}`;
}

export function pct(v: number | null | undefined): string {
  if (v == null) return "—";
  const sign = v > 0 ? "+" : "";
  return `${sign}${v.toFixed(1)}%`;
}

export function pctColor(v: number | null | undefined): string {
  if (v == null) return "#8a93b8";
  if (v > 0) return "#3ddc97";
  if (v < 0) return "#ff5d7a";
  return "#8a93b8";
}

// One distinct neon hue per ICB subsector — used for node color + accents.
export const SUBSECTOR_COLOR: Record<string, string> = {
  "10101010": "#7c5cff", // Computer Services — violet
  "10101015": "#38e8ff", // Software — cyan
  "10101020": "#ff7ad5", // Consumer Digital Services — pink
  "10102010": "#3ddc97", // Semiconductors — green
  "10102015": "#ffb454", // Electronic Components — amber
  "10102020": "#ff5d7a", // Production Technology Equipment — red
  "10102030": "#5b8cff", // Computer Hardware — blue
  "10102035": "#c2a3ff", // Electronic Office Equipment — lilac
  "15101010": "#7effc2", // Telecommunications Equipment — mint
  OUT_OF_SCOPE: "#5a6488",
};

export function subColor(code: string | null | undefined): string {
  if (!code) return "#8a93b8";
  return SUBSECTOR_COLOR[code] || "#8a93b8";
}

export function hexAlpha(hex: string, alpha: number): string {
  const h = hex.replace("#", "");
  const r = parseInt(h.substring(0, 2), 16);
  const g = parseInt(h.substring(2, 4), 16);
  const b = parseInt(h.substring(4, 6), 16);
  return `rgba(${r},${g},${b},${alpha})`;
}
