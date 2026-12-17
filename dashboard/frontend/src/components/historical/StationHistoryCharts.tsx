import React, { useEffect, useState } from "react";
import { CloudRain, Database, Droplets, Gauge, Thermometer, Waves } from "lucide-react";
import {
  Area,
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { floodApi } from "@/services/api";
import type { StationTimeseriesResponse } from "@/types/api";
import { cn } from "@/lib/utils";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";

interface StationHistoryChartsProps {
  stationId: string;
  centerDate: string;
  onJumpToDate?: (date: string) => void;
}

export function StationHistoryCharts({
  stationId,
  centerDate,
  onJumpToDate,
}: StationHistoryChartsProps) {
  const [windowDays, setWindowDays] = useState<number>(30);
  const [data, setData] = useState<StationTimeseriesResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    floodApi
      .getStationHistory(stationId, { date: centerDate, window_days: windowDays })
      .then((res) => {
        if (active) setData(res);
      })
      .catch((err: any) => {
        if (active) setError(err?.response?.data?.detail || err?.message || "Failed to load station series.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [stationId, centerDate, windowDays]);

  if (loading && !data) {
    return <Skeleton className="h-80 rounded-xl" />;
  }

  if (error || !data) {
    return (
      <Card className="border-red-500/30 bg-red-500/5">
        <CardContent className="p-4 text-xs text-red-400">{error || "No station records."}</CardContent>
      </Card>
    );
  }

  const st = data.station;
  const stats = data.all_time_stats;
  const effectiveCenter = data.effective_center_date || centerDate;
  const isPakistan = st.country === "Pakistan";
  const isStorage = st.category === "storage";
  const hasUs = data.series.some((pt) => pt.us_cusecs != null);
  const hasDs = data.series.some((pt) => pt.ds_cusecs != null);
  const windowRainTotal = data.series.reduce((acc, pt) => acc + (pt.rain_mm ?? 0), 0);
  const windowRainMax = data.series.reduce((mx, pt) => Math.max(mx, pt.rain_mm ?? 0), 0);
  const validTemps = data.series.map((p) => p.t2m_c).filter((v): v is number => v != null);
  const validRh = data.series.map((p) => p.rh2m_pct).filter((v): v is number => v != null);
  const windowAvgTemp = validTemps.length ? validTemps.reduce((a, b) => a + b, 0) / validTemps.length : null;
  const windowAvgRh = validRh.length ? validRh.reduce((a, b) => a + b, 0) / validRh.length : null;

  return (
    <Card>
      <CardHeader className="pb-3">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <CardTitle className="text-base flex items-center gap-2">
                {isStorage ? (
                  <Database className="h-4 w-4 text-sky-400" />
                ) : (
                  <Waves className="h-4 w-4 text-sky-400" />
                )}
                #{st.num} {st.name} — Historical Hydrology &amp; Weather
              </CardTitle>
              <Badge variant="secondary">{st.river} River</Badge>
              <Badge variant="outline">{st.source_agency}</Badge>
            </div>
            <CardDescription className="mt-1">
              Window: <span className="font-mono text-foreground">{data.start_date}</span> to{" "}
              <span className="font-mono text-foreground">{data.end_date}</span> · Centered on{" "}
              <span className="font-mono text-sky-400">{effectiveCenter}</span>
            </CardDescription>
          </div>

          <div className="flex items-center gap-1 rounded-lg bg-secondary/70 p-0.5 text-xs">
            {[
              { days: 30, label: "30 Days" },
              { days: 90, label: "90 Days" },
              { days: 365, label: "1 Year" },
            ].map((opt) => (
              <button
                key={opt.days}
                onClick={() => setWindowDays(opt.days)}
                className={cn(
                  "rounded-md px-2.5 py-1 font-medium transition-colors",
                  windowDays === opt.days
                    ? "bg-card text-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                )}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        {/* All-Time Authentic Station Record KPIs */}
        <div className="grid grid-cols-2 gap-2.5 pt-2 sm:grid-cols-3 lg:grid-cols-5 text-xs">
          <div className="rounded-lg border border-border/70 bg-secondary/35 p-2.5">
            <div className="text-[10px] uppercase text-muted-foreground">Observed Span</div>
            <div className="font-mono font-bold mt-0.5">{stats.total_days.toLocaleString()} days</div>
            <div className="text-[10px] text-muted-foreground font-mono">
              {stats.first_date?.slice(0, 4) || "—"}–{stats.last_date?.slice(0, 4) || "—"}
            </div>
          </div>

          {isPakistan ? (
            <div className="rounded-lg border border-border/70 bg-secondary/35 p-2.5">
              <div className="text-[10px] uppercase text-muted-foreground">All-Time Peak Flow</div>
              <div className="font-mono font-bold text-red-400 mt-0.5">
                {stats.max_discharge_cusecs != null
                  ? `${Math.round(stats.max_discharge_cusecs).toLocaleString()} cs`
                  : "—"}
              </div>
              {stats.peak_discharge_date && (
                <button
                  onClick={() => onJumpToDate?.(stats.peak_discharge_date!)}
                  className="text-[10px] text-sky-400 hover:underline font-mono"
                >
                  Jump: {stats.peak_discharge_date}
                </button>
              )}
            </div>
          ) : (
            <div className="rounded-lg border border-border/70 bg-secondary/35 p-2.5">
              <div className="text-[10px] uppercase text-muted-foreground">Full Reservoir Level</div>
              <div className="font-mono font-bold text-sky-400 mt-0.5">
                {st.max_level_m != null ? `${st.max_level_m.toFixed(2)} m` : "—"}
              </div>
              <div className="text-[10px] text-muted-foreground font-mono">
                Obs: {stats.min_level_m ?? "—"}–{stats.max_level_m ?? "—"}m
              </div>
            </div>
          )}

          <div className="rounded-lg border border-border/70 bg-secondary/35 p-2.5">
            <div className="text-[10px] uppercase text-muted-foreground flex items-center gap-1">
              <CloudRain className="h-3 w-3 text-sky-400" />
              Max Daily Rain
            </div>
            <div className="font-mono font-bold text-sky-400 mt-0.5">
              {stats.max_daily_rain_mm != null ? `${stats.max_daily_rain_mm.toFixed(1)} mm` : "—"}
            </div>
            <div className="text-[10px] text-muted-foreground">Station grid cell</div>
          </div>

          <div className="rounded-lg border border-border/70 bg-secondary/35 p-2.5">
            <div className="text-[10px] uppercase text-muted-foreground flex items-center gap-1">
              <Thermometer className="h-3 w-3 text-orange-400" />
              Mean Temp (T2M)
            </div>
            <div className="font-mono font-bold text-orange-400 mt-0.5">
              {stats.avg_temp_c != null ? `${stats.avg_temp_c}°C` : "—"}
            </div>
            <div className="text-[10px] text-muted-foreground">Long-term mean</div>
          </div>

          <div className="rounded-lg border border-border/70 bg-secondary/35 p-2.5">
            <div className="text-[10px] uppercase text-muted-foreground flex items-center gap-1">
              <Droplets className="h-3 w-3 text-cyan-400" />
              Mean Humidity
            </div>
            <div className="font-mono font-bold text-cyan-400 mt-0.5">
              {stats.avg_humidity_pct != null ? `${stats.avg_humidity_pct}%` : "—"}
            </div>
            <div className="text-[10px] text-muted-foreground">RH2M long-term</div>
          </div>
        </div>
      </CardHeader>

      <CardContent className="space-y-5">
        {/* Chart 1: Discharge (or India Reservoir Level) + Daily Rainfall */}
        <div className="space-y-1.5">
          <div className="text-xs font-semibold flex items-center justify-between">
            <span className="flex items-center gap-1.5">
              <Gauge className="h-3.5 w-3.5 text-sky-400" />
              {isPakistan
                ? hasUs
                  ? "Daily Upstream / Downstream Discharge (Cusecs) vs. Rainfall (mm)"
                  : "Daily Downstream Discharge (Cusecs) vs. Rainfall (mm)"
                : "Daily Reservoir Water Level (m) vs. Full Reservoir Level & Rainfall (mm)"}
            </span>
            {st.flood_thresholds && (
              <span className="text-[10px] font-mono text-orange-400">
                High Flood Limit: {st.flood_thresholds.high.toLocaleString()} cs
              </span>
            )}
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={data.series} margin={{ top: 8, right: 12, left: 4, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" opacity={0.35} />
                <XAxis
                  dataKey="date"
                  tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
                  tickFormatter={(d: string) => d.slice(5)}
                />
                <YAxis
                  yAxisId="left"
                  tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
                  tickFormatter={(v: number) =>
                    isPakistan ? (v >= 1000 ? `${Math.round(v / 1000)}k` : String(v)) : `${v}m`
                  }
                  domain={isPakistan ? ["auto", "auto"] : ["dataMin - 5", "auto"]}
                />
                <YAxis
                  yAxisId="right"
                  orientation="right"
                  tick={{ fontSize: 10, fill: "#38bdf8" }}
                  unit="mm"
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "hsl(var(--card))",
                    borderColor: "hsl(var(--border))",
                    borderRadius: 8,
                    fontSize: 11,
                  }}
                />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <ReferenceLine x={effectiveCenter} yAxisId="left" stroke="#38bdf8" strokeDasharray="4 3" />
                <Bar
                  yAxisId="right"
                  dataKey="rain_mm"
                  name="Rainfall (mm)"
                  fill="#0ea5e9"
                  opacity={0.45}
                  radius={[2, 2, 0, 0]}
                />
                {isPakistan ? (
                  <>
                    {st.flood_thresholds && (
                      <ReferenceLine
                        yAxisId="left"
                        y={st.flood_thresholds.high}
                        stroke="#f97316"
                        strokeDasharray="5 4"
                      />
                    )}
                    {hasUs && (
                      <Line
                        yAxisId="left"
                        type="monotone"
                        dataKey="us_cusecs"
                        name="U/S Discharge (cusecs)"
                        stroke="#ef4444"
                        strokeWidth={2.2}
                        dot={false}
                        connectNulls
                      />
                    )}
                    {hasDs && (
                      <Line
                        yAxisId="left"
                        type="monotone"
                        dataKey="ds_cusecs"
                        name="D/S Discharge (cusecs)"
                        stroke={hasUs ? "#f59e0b" : "#ef4444"}
                        strokeWidth={hasUs ? 1.8 : 2.2}
                        dot={false}
                        connectNulls
                      />
                    )}
                  </>
                ) : (
                  <>
                    {st.max_level_m && (
                      <ReferenceLine
                        yAxisId="left"
                        y={st.max_level_m}
                        stroke="#ef4444"
                        strokeDasharray="5 4"
                      />
                    )}
                    <Area
                      yAxisId="left"
                      type="monotone"
                      dataKey="level_m"
                      name="Reservoir Level (m)"
                      stroke="#8b5cf6"
                      fill="#8b5cf6"
                      fillOpacity={0.2}
                      strokeWidth={2.2}
                      connectNulls
                    />
                  </>
                )}
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart 2: Pakistan Reservoir Water Level (ft) vs Max Conservation Level */}
        {isPakistan && isStorage && (
          <div className="space-y-1.5 border-t border-border/60 pt-4">
            <div className="text-xs font-semibold flex items-center justify-between">
              <span>Reservoir Water Level (ft) vs. Maximum Conservation Level</span>
              {st.max_level_ft && (
                <span className="text-[10px] font-mono text-red-400">
                  Max Limit: {st.max_level_ft.toLocaleString()} ft
                </span>
              )}
            </div>
            <div className="h-44">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={data.series} margin={{ top: 6, right: 12, left: 4, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" opacity={0.35} />
                  <XAxis
                    dataKey="date"
                    tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
                    tickFormatter={(d: string) => d.slice(5)}
                  />
                  <YAxis
                    tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
                    domain={["dataMin - 15", st.max_level_ft ? st.max_level_ft + 5 : "auto"]}
                    unit="ft"
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "hsl(var(--card))",
                      borderColor: "hsl(var(--border))",
                      borderRadius: 8,
                      fontSize: 11,
                    }}
                  />
                  {st.max_level_ft && (
                    <ReferenceLine y={st.max_level_ft} stroke="#ef4444" strokeDasharray="5 4" />
                  )}
                  <ReferenceLine x={effectiveCenter} stroke="#38bdf8" strokeDasharray="4 3" />
                  <Area
                    type="monotone"
                    dataKey="level_ft"
                    name="Reservoir Level (ft)"
                    stroke="#0ea5e9"
                    fill="#0ea5e9"
                    fillOpacity={0.22}
                    strokeWidth={2}
                    connectNulls
                  />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}

        {/* Chart 3: Dedicated Daily Rainfall, Temperature (T2M) & Relative Humidity (RH2M) */}
        <div className="space-y-3 border-t border-border/60 pt-4">
          <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
            <div className="text-xs font-semibold flex items-center gap-1.5">
              <CloudRain className="h-3.5 w-3.5 text-sky-400" />
              Station Meteorology — Daily Rainfall (mm), Temperature (T2M °C) &amp; Humidity (RH2M %)
            </div>
            <div className="flex flex-wrap items-center gap-3 text-[11px] font-mono text-muted-foreground">
              <span>
                Window Rain: <strong className="text-sky-400">{windowRainTotal.toFixed(1)} mm</strong> (max {windowRainMax.toFixed(1)} mm/d)
              </span>
              {windowAvgTemp != null && (
                <span>
                  Avg Temp: <strong className="text-orange-400">{windowAvgTemp.toFixed(1)}°C</strong>
                </span>
              )}
              {windowAvgRh != null && (
                <span>
                  Avg RH2M: <strong className="text-cyan-400">{windowAvgRh.toFixed(0)}%</strong>
                </span>
              )}
            </div>
          </div>

          <div className="h-48">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={data.series} margin={{ top: 6, right: 12, left: 4, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" opacity={0.35} />
                <XAxis
                  dataKey="date"
                  tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
                  tickFormatter={(d: string) => d.slice(5)}
                />
                <YAxis
                  yAxisId="temp"
                  tick={{ fontSize: 10, fill: "#f97316" }}
                  unit="°C"
                />
                <YAxis
                  yAxisId="rh"
                  orientation="right"
                  domain={[0, 100]}
                  tick={{ fontSize: 10, fill: "#22d3ee" }}
                  unit="%"
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "hsl(var(--card))",
                    borderColor: "hsl(var(--border))",
                    borderRadius: 8,
                    fontSize: 11,
                  }}
                />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <ReferenceLine x={effectiveCenter} yAxisId="temp" stroke="#38bdf8" strokeDasharray="4 3" />
                <Bar
                  yAxisId="rh"
                  dataKey="rain_mm"
                  name="Daily Rain (mm)"
                  fill="#0ea5e9"
                  opacity={0.45}
                  radius={[2, 2, 0, 0]}
                />
                <Line
                  yAxisId="temp"
                  type="monotone"
                  dataKey="t2m_c"
                  name="Temp T2M (°C)"
                  stroke="#f97316"
                  strokeWidth={2}
                  dot={false}
                  connectNulls
                />
                <Line
                  yAxisId="rh"
                  type="monotone"
                  dataKey="rh2m_pct"
                  name="Humidity RH2M (%)"
                  stroke="#22d3ee"
                  strokeWidth={1.8}
                  dot={false}
                  connectNulls
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
