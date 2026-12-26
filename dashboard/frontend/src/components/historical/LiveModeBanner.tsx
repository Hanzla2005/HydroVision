import React from "react";
import { Calendar, CheckCircle2, ExternalLink, History, Radio, RefreshCw } from "lucide-react";
import type { HistoricalSnapshotResponse } from "@/types/api";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";

interface LiveModeBannerProps {
  mode: "live" | "historical";
  onChangeMode: (mode: "live" | "historical") => void;
  liveSnapshot: HistoricalSnapshotResponse | null;
  selectedDate?: string;
  liveLoading?: boolean;
  liveError?: string | null;
  onRefreshLive?: () => void;
}

export function LiveModeBanner({
  mode,
  onChangeMode,
  liveSnapshot,
  selectedDate,
  liveLoading = false,
  liveError = null,
  onRefreshLive,
}: LiveModeBannerProps) {
  const isLive = mode === "live";
  const incomplete = liveSnapshot?.station_pages_loaded && liveSnapshot.stations.filter(
    (station) => station.country === "Pakistan" && (!station.station_page_reading || !station.daily?.length || station.daily_stale)
  );
  const warning = liveSnapshot?.stale_cache_warning || liveSnapshot?.storage_warning || liveError;

  return (
    <div
      className={cn(
        "rounded-xl border bg-card shadow-sm overflow-hidden transition-colors",
        isLive
          ? "border-emerald-500/45 ring-1 ring-emerald-500/15"
          : "border-sky-500/45 ring-1 ring-sky-500/15"
      )}
    >
      {/* Top thin color-coded mode stripe */}
      <div
        className={cn(
          "h-1 w-full",
          isLive
            ? "bg-gradient-to-r from-emerald-500 via-teal-500 to-emerald-400"
            : "bg-gradient-to-r from-sky-600 via-blue-500 to-indigo-500"
        )}
      />

      <div className="p-3 sm:px-4 sm:py-3 flex flex-col gap-3 xl:flex-row xl:items-center xl:justify-between">
        {/* Left: Clear Two-Option Mode Switcher (Live vs Historical) */}
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <span className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground shrink-0 sm:mr-1">
            View Mode
          </span>

          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {/* LIVE DATA BUTTON */}
            <button
              type="button"
              onClick={() => onChangeMode("live")}
              aria-pressed={isLive}
              className={cn(
                "group relative flex items-center gap-2.5 rounded-lg border px-3.5 py-2 text-left transition-all",
                isLive
                  ? "border-emerald-600 bg-emerald-600 text-white shadow-md"
                  : "border-border bg-secondary/45 text-foreground hover:border-emerald-500/60 hover:bg-emerald-500/10"
              )}
            >
              <div
                className={cn(
                  "flex h-8 w-8 shrink-0 items-center justify-center rounded-md",
                  isLive
                    ? "bg-white/20 text-white"
                    : "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400"
                )}
              >
                <Radio className="h-4 w-4" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5 text-xs font-bold leading-tight">
                  <span
                    className={cn(
                      "h-2 w-2 rounded-full shrink-0",
                      isLive ? "bg-white animate-pulse" : "bg-emerald-500"
                    )}
                  />
                  <span>Live Monitoring</span>
                  {isLive && (
                    <span className="ml-1 rounded bg-white/20 px-1.5 py-0.5 text-[9px] font-extrabold uppercase tracking-wider text-white">
                      Active
                    </span>
                  )}
                </div>
                <div
                  className={cn(
                    "mt-0.5 text-[10.5px] leading-tight truncate",
                    isLive ? "text-emerald-50/90" : "text-muted-foreground"
                  )}
                >
                  PMD flows · CWC storage · Weather
                </div>
              </div>
            </button>

            {/* HISTORICAL ARCHIVE BUTTON */}
            <button
              type="button"
              onClick={() => onChangeMode("historical")}
              aria-pressed={!isLive}
              className={cn(
                "group relative flex items-center gap-2.5 rounded-lg border px-3.5 py-2 text-left transition-all",
                !isLive
                  ? "border-sky-600 bg-sky-600 text-white shadow-md"
                  : "border-border bg-secondary/45 text-foreground hover:border-sky-500/60 hover:bg-sky-500/10"
              )}
            >
              <div
                className={cn(
                  "flex h-8 w-8 shrink-0 items-center justify-center rounded-md",
                  !isLive
                    ? "bg-white/20 text-white"
                    : "bg-sky-500/15 text-sky-600 dark:text-sky-400"
                )}
              >
                <History className="h-4 w-4" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5 text-xs font-bold leading-tight">
                  <span>Historical Archive</span>
                  <span
                    className={cn(
                      "font-mono text-[10px]",
                      !isLive ? "text-sky-100" : "text-muted-foreground"
                    )}
                  >
                    1982–2025
                  </span>
                  {!isLive && (
                    <span className="ml-1 rounded bg-white/20 px-1.5 py-0.5 text-[9px] font-extrabold uppercase tracking-wider text-white">
                      Active
                    </span>
                  )}
                </div>
                <div
                  className={cn(
                    "mt-0.5 text-[10.5px] leading-tight truncate",
                    !isLive ? "text-sky-50/90" : "text-muted-foreground"
                  )}
                >
                  Pick any past date · 18 PK + 3 India dams
                </div>
              </div>
            </button>
          </div>
        </div>

        {/* Right: Exact Current Mode Status, Timestamp & Actions */}
        <div className="flex flex-wrap items-center justify-between gap-2.5 border-t border-border/60 pt-2.5 xl:border-t-0 xl:pt-0 xl:justify-end">
          {isLive ? (
            <>
              <div className="flex flex-wrap items-center gap-2 text-xs">
                {liveSnapshot ? (
                  <>
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-500/12 px-2.5 py-1 font-semibold text-emerald-700 dark:text-emerald-400">
                      <span className="h-2 w-2 rounded-full bg-emerald-500 animate-pulse" />
                      {liveSnapshot.stale_cache_warning ? "Cached readings" : liveLoading ? "Updating readings…" : "Showing Live Data"}
                    </span>
                    <div className="flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-[11px] font-mono text-muted-foreground">
                      {liveSnapshot.updated_pkt && (
                        <span>
                          PMD: <strong className="text-foreground">{liveSnapshot.updated_pkt}</strong>
                        </span>
                      )}
                      {liveSnapshot.weather_updated_pkt && (
                        <span>
                          Weather: <strong className="text-sky-600 dark:text-sky-400">{liveSnapshot.weather_updated_pkt}</strong>
                        </span>
                      )}
                    </div>
                  </>
                ) : liveError ? (
                  <span className="text-xs font-medium text-red-500 dark:text-red-400">{liveError}</span>
                ) : (
                  <span className="text-xs text-muted-foreground">Loading live PMD FFD feed...</span>
                )}
              </div>

              <div className="flex items-center gap-2">
                <a
                  href={liveSnapshot?.source_url || "https://ffd.pmd.gov.pk/"}
                  target="_blank"
                  rel="noreferrer"
                  className="hidden md:inline-flex items-center gap-1 text-[11px] text-sky-600 dark:text-sky-400 hover:underline font-medium"
                >
                  ffd.pmd.gov.pk
                  <ExternalLink className="h-3 w-3" />
                </a>
                {onRefreshLive && (
                  <Button
                    variant="outline"
                    size="sm"
                    className="h-8 px-2.5 text-xs"
                    onClick={onRefreshLive}
                    disabled={liveLoading}
                  >
                    <RefreshCw className={cn("h-3.5 w-3.5", liveLoading && "animate-spin")} />
                    Refresh Live
                  </Button>
                )}
              </div>
            </>
          ) : (
            <div className="flex flex-wrap items-center gap-2.5 text-xs">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-sky-500/40 bg-sky-500/12 px-2.5 py-1 font-semibold text-sky-700 dark:text-sky-400">
                <Calendar className="h-3.5 w-3.5" />
                Showing Historical Record
              </span>
              {selectedDate && (
                <span className="inline-flex items-center gap-1.5 rounded-md border border-border bg-secondary/60 px-2.5 py-1 font-mono text-xs font-bold text-foreground">
                  <CheckCircle2 className="h-3.5 w-3.5 text-sky-500" />
                  Date: {selectedDate}
                </span>
              )}
              <Button
                variant="outline"
                size="sm"
                className="h-8 px-2.5 text-xs border-emerald-500/50 text-emerald-700 dark:text-emerald-400 hover:bg-emerald-500/10"
                onClick={() => onChangeMode("live")}
              >
                <Radio className="h-3.5 w-3.5" />
                Back to Live
              </Button>
            </div>
          )}
        </div>
      </div>
      {isLive && liveSnapshot && (warning || (incomplete && incomplete.length > 0)) && (
        <p role="status" className="border-t px-4 py-2 text-xs text-amber-700 dark:text-amber-400">
          {warning}
          {incomplete && incomplete.length > 0 && ` Some readings or daily tables could not be updated for ${incomplete.map((s) => s.name).join(", ")}.`}
        </p>
      )}
    </div>
  );
}
