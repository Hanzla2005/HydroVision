import React, { useEffect } from "react";
import {
  Calendar,
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  Download,
  Pause,
  Play,
} from "lucide-react";
import type { HistoricalSummaryResponse } from "@/types/api";
import { hydroApi } from "@/services/api";
import { Button } from "@/components/ui/button";

interface HistoricalDateBarProps {
  date: string;
  onChangeDate: (nextDate: string) => void;
  summary: HistoricalSummaryResponse | null;
  playing?: boolean;
  onTogglePlay?: () => void;
  loading?: boolean;
  compact?: boolean;
}

function shiftIsoDate(iso: string, days: number, minDate: string, maxDate: string): string {
  const parts = iso.split("-").map(Number);
  if (parts.length !== 3) return iso;
  const d = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2]));
  d.setUTCDate(d.getUTCDate() + days);
  const out = d.toISOString().slice(0, 10);
  if (out < minDate) return minDate;
  if (out > maxDate) return maxDate;
  return out;
}

export function HistoricalDateBar({
  date,
  onChangeDate,
  summary,
  playing = false,
  onTogglePlay,
  loading = false,
  compact = false,
}: HistoricalDateBarProps) {
  const minDate = summary?.min_date || "1982-01-01";
  const maxDate = summary?.max_date || "2025-12-31";

  useEffect(() => {
    if (!playing) return;
    const timer = window.setInterval(() => {
      const next = shiftIsoDate(date, 1, minDate, maxDate);
      if (next === date) onTogglePlay?.();
      else onChangeDate(next);
    }, 950);
    return () => window.clearInterval(timer);
  }, [playing, date, minDate, maxDate, onChangeDate, onTogglePlay]);

  const indiaMin = summary?.india_cwc.min_date || "2001-01-01";
  const indiaMax = summary?.india_cwc.max_date || "2022-12-31";
  const indiaCovered = date >= indiaMin && date <= indiaMax;

  return (
    <div className="flex flex-wrap items-center justify-between gap-2.5 rounded-xl border border-sky-500/35 bg-sky-500/[0.04] dark:bg-sky-500/[0.07] px-3.5 py-2.5 shadow-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[10px] font-bold uppercase tracking-wider text-sky-700 dark:text-sky-400 mr-0.5">
          Select Past Date
        </span>
        <div className="flex items-center gap-2 rounded-lg border border-sky-500/40 bg-card px-2.5 py-1 shadow-xs">
          <Calendar className="h-3.5 w-3.5 text-primary shrink-0" />
          <input
            type="date"
            value={date}
            min={minDate}
            max={maxDate}
            onChange={(e) => {
              if (e.target.value) onChangeDate(e.target.value);
            }}
            aria-label="Select historical date"
            className="bg-transparent font-mono text-xs font-semibold text-foreground focus:outline-none"
          />
        </div>

        <div className="inline-flex items-center rounded-lg border border-border bg-secondary/30 p-0.5">
          <Button
            variant="ghost"
            size="sm"
            className="h-7 px-2 text-[11px] font-mono"
            title="Back 7 days"
            onClick={() => onChangeDate(shiftIsoDate(date, -7, minDate, maxDate))}
          >
            <ChevronsLeft className="h-3.5 w-3.5" />
            7d
          </Button>
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            title="Previous day"
            onClick={() => onChangeDate(shiftIsoDate(date, -1, minDate, maxDate))}
          >
            <ChevronLeft className="h-4 w-4" />
          </Button>
          {onTogglePlay && (
            <Button
              variant={playing ? "destructive" : "default"}
              size="sm"
              className="h-7 px-2.5 text-[11px] mx-0.5"
              onClick={onTogglePlay}
              title="Animate day-by-day flood progression"
            >
              {playing ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
              {playing ? "Pause" : "Replay"}
            </Button>
          )}
          <Button
            variant="ghost"
            size="icon"
            className="h-7 w-7"
            title="Next day"
            onClick={() => onChangeDate(shiftIsoDate(date, 1, minDate, maxDate))}
          >
            <ChevronRight className="h-4 w-4" />
          </Button>
          <Button
            variant="ghost"
            size="sm"
            className="h-7 px-2 text-[11px] font-mono"
            title="Forward 7 days"
            onClick={() => onChangeDate(shiftIsoDate(date, 7, minDate, maxDate))}
          >
            7d
            <ChevronsRight className="h-3.5 w-3.5" />
          </Button>
        </div>

        {summary && summary.notable_events.length > 0 && (
          <select
            value={summary.notable_events.some((e) => e.date === date) ? date : ""}
            onChange={(e) => {
              if (e.target.value) onChangeDate(e.target.value);
            }}
            aria-label="Jump to notable historic flood event"
            className="h-8 rounded-lg border border-border bg-background px-2.5 text-xs text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
          >
            <option value="">Jump to Historic Event...</option>
            {summary.notable_events.map((ev) => (
              <option key={ev.date + ev.label} value={ev.date}>
                {ev.label} ({ev.date})
              </option>
            ))}
          </select>
        )}

        {loading && <span className="text-[11px] font-mono text-primary animate-pulse">Updating...</span>}
      </div>

      <div className="flex items-center gap-2.5 text-[11px] text-muted-foreground">
        {summary && (
          <span className="hidden xl:inline">
            FFC <strong className="text-foreground">{summary.pakistan_ffc.points}</strong> · CWC{" "}
            <strong className={indiaCovered ? "text-foreground" : "text-muted-foreground"}>
              {indiaCovered ? summary.india_cwc.points : "0 (2001–22)"}
            </strong>{" "}
            · Weather <strong className="text-foreground">{summary.weather.points}</strong>
          </span>
        )}
        {!compact && (
          <Button variant="outline" size="sm" className="h-7 px-2.5 text-[11px]" asChild>
            <a href={hydroApi.getHistoricalExportUrl(date, "csv")} download>
              <Download className="h-3 w-3" />
              Export CSV
            </a>
          </Button>
        )}
      </div>
    </div>
  );
}
