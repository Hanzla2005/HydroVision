import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatCoords(lat: number | null | undefined, lon: number | null | undefined): string {
  if (lat == null || lon == null) return "Not georeferenced";
  const latDir = lat >= 0 ? "N" : "S";
  const lonDir = lon >= 0 ? "E" : "W";
  return `${Math.abs(lat).toFixed(4)}°${latDir}, ${Math.abs(lon).toFixed(4)}°${lonDir}`;
}

export function formatArea(km2: number | null | undefined): string {
  if (km2 == null) return "Unavailable";
  if (km2 < 0.01) return `${(km2 * 100).toFixed(2)} ha`;
  return `${km2.toFixed(2)} km²`;
}

export function formatPercent(val: number | null | undefined, isRatio = false): string {
  if (val == null) return "N/A";
  const pct = isRatio ? val * 100 : val;
  return `${pct.toFixed(1)}%`;
}

export function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "Unavailable";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function severityBadgeClass(severity: string): string {
  switch (severity.toLowerCase()) {
    case "critical":
      return "bg-red-500/20 text-red-400 border-red-500/40";
    case "high":
      return "bg-orange-500/20 text-orange-400 border-orange-500/40";
    case "moderate":
      return "bg-amber-500/20 text-amber-400 border-amber-500/40";
    case "low":
      return "bg-yellow-500/15 text-yellow-400 border-yellow-500/35";
    case "none":
      return "bg-emerald-500/15 text-emerald-400 border-emerald-500/35";
    default:
      return "bg-slate-500/20 text-slate-400 border-slate-500/35";
  }
}

export const LAYER_COLORS = {
  flooded: "#ef4444",
  high_risk: "#f97316",
  moderate_risk: "#eab308",
  permanent_water: "#3b82f6",
  non_flooded: "#10b981",
  unknown: "#64748b",
} as const;
