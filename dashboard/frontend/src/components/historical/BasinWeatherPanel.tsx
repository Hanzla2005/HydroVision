import React, { useMemo, useState } from "react";
import {
  CloudRain,
  Droplets,
  Thermometer,
  Umbrella,
  Wind,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { HistoricalSnapshotResponse, HistoricalStationSnapshot } from "@/types/api";
import { cn } from "@/lib/utils";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";

interface BasinWeatherPanelProps {
  snapshot: HistoricalSnapshotResponse;
  onSelectStation?: (stationId: string) => void;
}

type SortKey = "num" | "rain_mm" | "rain_7d_mm" | "t2m_c" | "rh2m_pct";

function shortStationLabel(name: string) {
  return name.replace("Gobind Sagar-", "").replace("Thein-", "");
}

export function BasinWeatherPanel({ snapshot, onSelectStation }: BasinWeatherPanelProps) {
  const [sortBy, setSortBy] = useState<SortKey>("num");
  const isLive = snapshot.mode === "live";
  const ss = snapshot.summary;

  const hasAnyWeather = snapshot.stations.some(
    (st) =>
      st.weather.t2m_c != null ||
      st.weather.rh2m_pct != null ||
      st.weather.rain_mm != null ||
      st.weather.rain_7d_mm != null
  );

  const chartData = useMemo(
    () =>
      snapshot.stations.map((st) => ({
        id: st.id,
        num: st.num,
        name: shortStationLabel(st.name),
        fullName: st.name,
        river: st.river,
        country: st.country,
        rain_mm: st.weather.rain_mm ?? 0,
        rain_7d_mm: st.weather.rain_7d_mm ?? 0,
        t2m_c: st.weather.t2m_c,
        rh2m_pct: st.weather.rh2m_pct,
        wind_kmh: st.weather.wind_kmh ?? null,
        weather_label: st.weather.weather_label ?? null,
      })),
    [snapshot.stations]
  );

  const sortedStations = useMemo(() => {
    const arr = [...snapshot.stations];
    if (sortBy === "num") return arr.sort((a, b) => a.num - b.num);
    if (sortBy === "rain_mm") return arr.sort((a, b) => (b.weather.rain_mm ?? -1) - (a.weather.rain_mm ?? -1));
    if (sortBy === "rain_7d_mm") return arr.sort((a, b) => (b.weather.rain_7d_mm ?? -1) - (a.weather.rain_7d_mm ?? -1));
    if (sortBy === "t2m_c") return arr.sort((a, b) => (b.weather.t2m_c ?? -999) - (a.weather.t2m_c ?? -999));
    return arr.sort((a, b) => (b.weather.rh2m_pct ?? -1) - (a.weather.rh2m_pct ?? -1));
  }, [snapshot.stations, sortBy]);

  if (!hasAnyWeather) {
    return (
      <Card>
        <CardContent className="p-6 text-center text-sm text-muted-foreground">
          Weather observations are currently unavailable for this timestamp. Try refreshing or switching to another date.
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-4">
      {/* 4 Weather KPI Cards */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Card>
          <CardContent className="p-4 flex items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="text-xs font-medium text-muted-foreground">Basin Avg Temperature</div>
              <div className="mt-1 text-2xl font-bold font-mono text-orange-400">
                {ss.basin_avg_temp_c != null ? `${ss.basin_avg_temp_c.toFixed(1)}°C` : "—"}
              </div>
              <div className="mt-1 text-[11px] text-muted-foreground truncate">
                {ss.coolest_station && ss.warmest_station
                  ? `${ss.coolest_station.name} ${ss.coolest_station.t2m_c}°C → ${ss.warmest_station.name} ${ss.warmest_station.t2m_c}°C`
                  : `${ss.active_weather_stations ?? 21} stations reporting`}
              </div>
            </div>
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-orange-500/30 bg-orange-500/10 text-orange-400">
              <Thermometer className="h-4 w-4" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-4 flex items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="text-xs font-medium text-muted-foreground">Basin Avg Humidity (RH2M)</div>
              <div className="mt-1 text-2xl font-bold font-mono text-cyan-400">
                {ss.basin_avg_rh2m_pct != null ? `${ss.basin_avg_rh2m_pct.toFixed(1)}%` : "—"}
              </div>
              <div className="mt-1 text-[11px] text-muted-foreground truncate">
                {isLive
                  ? `Updated ${snapshot.weather_updated_pkt || snapshot.updated_pkt || snapshot.date}`
                  : `Daily mean across ${ss.active_weather_stations ?? 21} stations (${snapshot.date})`}
              </div>
            </div>
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-cyan-500/30 bg-cyan-500/10 text-cyan-400">
              <Droplets className="h-4 w-4" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-4 flex items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="text-xs font-medium text-muted-foreground">
                {isLive ? "Today's Peak Rainfall" : "Daily Peak Rainfall"}
              </div>
              <div className="mt-1 text-2xl font-bold font-mono text-sky-400">
                {ss.wettest_station ? `${ss.wettest_station.rain_mm.toFixed(1)} mm` : "0.0 mm"}
              </div>
              <div className="mt-1 text-[11px] text-muted-foreground truncate">
                {ss.wettest_station && ss.wettest_station.rain_mm > 0
                  ? `${ss.wettest_station.name} (${ss.wettest_station.river}) · Avg ${(ss.basin_avg_rain_mm ?? 0).toFixed(1)} mm`
                  : "Dry across all 21 stations today"}
              </div>
            </div>
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-sky-500/30 bg-sky-500/10 text-sky-400">
              <CloudRain className="h-4 w-4" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-4 flex items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="text-xs font-medium text-muted-foreground">7-Day Cumulative Rain Peak</div>
              <div className="mt-1 text-2xl font-bold font-mono text-blue-400">
                {ss.wettest_7d_station ? `${ss.wettest_7d_station.rain_7d_mm.toFixed(1)} mm` : "0.0 mm"}
              </div>
              <div className="mt-1 text-[11px] text-muted-foreground truncate">
                {ss.wettest_7d_station && ss.wettest_7d_station.rain_7d_mm > 0
                  ? `${ss.wettest_7d_station.name} · Basin avg ${(ss.basin_avg_rain_7d_mm ?? 0).toFixed(1)} mm`
                  : "No 7-day rainfall accumulation"}
              </div>
            </div>
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-blue-500/30 bg-blue-500/10 text-blue-400">
              <Umbrella className="h-4 w-4" />
            </div>
          </CardContent>
        </Card>
      </div>

      {/* 2 Side-by-Side 21-Station Weather Charts */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader className="pb-2">
            <div className="flex items-center justify-between gap-2">
              <div>
                <CardTitle className="text-sm font-semibold flex items-center gap-1.5">
                  <CloudRain className="h-4 w-4 text-sky-400" />
                  21-Station Rainfall (Daily vs. 7-Day Total)
                </CardTitle>
                <CardDescription className="text-[11px]">
                  {isLive
                    ? `Live precipitation & past 7-day accumulation · ${snapshot.weather_source || "Open-Meteo"}`
                    : `Daily rainfall & trailing 7-day sum on ${snapshot.date} (NASA POWER)`}
                </CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} margin={{ top: 8, right: 12, left: 0, bottom: 40 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" opacity={0.35} />
                  <XAxis
                    dataKey="name"
                    angle={-38}
                    textAnchor="end"
                    interval={0}
                    height={58}
                    tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
                  />
                  <YAxis tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }} unit="mm" />
                  <Tooltip
                    formatter={(val: any, name: any) => [`${Number(val).toFixed(1)} mm`, String(name)]}
                    contentStyle={{
                      backgroundColor: "hsl(var(--card))",
                      borderColor: "hsl(var(--border))",
                      borderRadius: 8,
                      fontSize: 11,
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="rain_7d_mm" name="7-Day Rain (mm)" fill="#3b82f6" opacity={0.75} radius={[3, 3, 0, 0]} />
                  <Bar dataKey="rain_mm" name={isLive ? "Today Rain (mm)" : "Daily Rain (mm)"} fill="#06b6d4" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-semibold flex items-center gap-1.5">
              <Thermometer className="h-4 w-4 text-orange-400" />
              21-Station Temperature (T2M °C) &amp; Humidity (RH2M %)
            </CardTitle>
            <CardDescription className="text-[11px]">
              {isLive
                ? `Current temperature and relative humidity across all 21 monitoring coordinates`
                : `Observed daily mean temperature & relative humidity on ${snapshot.date}`}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={chartData} margin={{ top: 8, right: 12, left: 0, bottom: 40 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" opacity={0.35} />
                  <XAxis
                    dataKey="name"
                    angle={-38}
                    textAnchor="end"
                    interval={0}
                    height={58}
                    tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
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
                  <Bar yAxisId="temp" dataKey="t2m_c" name="Temp (°C)" fill="#f97316" opacity={0.82} radius={[3, 3, 0, 0]} />
                  <Line
                    yAxisId="rh"
                    type="monotone"
                    dataKey="rh2m_pct"
                    name="Humidity (%)"
                    stroke="#22d3ee"
                    strokeWidth={2.2}
                    dot={{ r: 2.5 }}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Sortable 21-Station Meteorology Matrix */}
      <Card>
        <CardHeader className="py-3 px-4 border-b border-border/70 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle className="text-sm font-semibold">
              All 21 Stations — Complete Weather Readings
            </CardTitle>
            <CardDescription className="text-[11px]">
              {isLive
                ? `${snapshot.weather_source || "Open-Meteo"} · Updated ${snapshot.weather_updated_pkt || snapshot.date} · Click any station to inspect historical trends`
                : `NASA POWER daily station observations for ${snapshot.date} · Click any station to view full time series`}
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-1 rounded-lg bg-secondary/70 p-0.5 text-[11px]">
            {(
              [
                { id: "num", label: "Basin Order" },
                { id: "rain_7d_mm", label: "7d Rain" },
                { id: "rain_mm", label: "Daily Rain" },
                { id: "t2m_c", label: "Temp" },
                { id: "rh2m_pct", label: "Humidity" },
              ] as const
            ).map((opt) => (
              <button
                key={opt.id}
                onClick={() => setSortBy(opt.id)}
                className={cn(
                  "rounded-md px-2 py-1 font-medium transition-colors",
                  sortBy === opt.id
                    ? "bg-card text-foreground shadow-sm"
                    : "text-muted-foreground hover:text-foreground"
                )}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </CardHeader>
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-border/80 bg-secondary/30 text-[10px] uppercase tracking-wider text-muted-foreground">
                  <th className="py-2.5 pl-4 pr-2">#</th>
                  <th className="py-2.5 px-2.5">Station</th>
                  <th className="py-2.5 px-2.5">River</th>
                  <th className="py-2.5 px-2.5 text-right">Temp (°C)</th>
                  {isLive && <th className="py-2.5 px-2.5 text-right">Min / Max</th>}
                  <th className="py-2.5 px-2.5 text-right">Humidity (RH2M)</th>
                  <th className="py-2.5 px-2.5 text-right">{isLive ? "Today Rain" : "Daily Rain"}</th>
                  <th className="py-2.5 px-2.5 text-right">7-Day Rain</th>
                  {isLive ? (
                    <>
                      <th className="py-2.5 px-2.5 text-right">Wind</th>
                      <th className="py-2.5 pl-2.5 pr-4">Condition</th>
                    </>
                  ) : (
                    <th className="py-2.5 pl-2.5 pr-4">River Status</th>
                  )}
                </tr>
              </thead>
              <tbody className="divide-y divide-border/50">
                {sortedStations.map((st: HistoricalStationSnapshot) => (
                  <tr
                    key={st.id}
                    onClick={() => onSelectStation?.(st.id)}
                    className={cn(
                      "transition-colors",
                      onSelectStation && "cursor-pointer hover:bg-secondary/35"
                    )}
                  >
                    <td className="py-2.5 pl-4 pr-2 font-mono text-muted-foreground">{st.num}</td>
                    <td className="py-2.5 px-2.5 font-semibold text-foreground">
                      {st.name}
                      {st.country === "India" && (
                        <span className="ml-1.5 text-[10px] font-normal text-muted-foreground">(India)</span>
                      )}
                    </td>
                    <td className="py-2.5 px-2.5 text-muted-foreground">{st.river}</td>
                    <td className="py-2.5 px-2.5 text-right font-mono font-semibold text-orange-400">
                      {st.weather.t2m_c != null ? `${st.weather.t2m_c.toFixed(1)}°C` : "—"}
                    </td>
                    {isLive && (
                      <td className="py-2.5 px-2.5 text-right font-mono text-[11px] text-muted-foreground">
                        {st.weather.temp_min_c != null && st.weather.temp_max_c != null
                          ? `${st.weather.temp_min_c.toFixed(0)}° / ${st.weather.temp_max_c.toFixed(0)}°`
                          : "—"}
                      </td>
                    )}
                    <td className="py-2.5 px-2.5 text-right font-mono text-cyan-400">
                      {st.weather.rh2m_pct != null ? `${st.weather.rh2m_pct.toFixed(0)}%` : "—"}
                    </td>
                    <td className="py-2.5 px-2.5 text-right font-mono">
                      <span
                        className={cn(
                          (st.weather.rain_mm ?? 0) >= 10
                            ? "font-bold text-sky-400"
                            : (st.weather.rain_mm ?? 0) > 0
                            ? "text-sky-300"
                            : "text-muted-foreground"
                        )}
                      >
                        {st.weather.rain_mm != null ? `${st.weather.rain_mm.toFixed(1)} mm` : "—"}
                      </span>
                    </td>
                    <td className="py-2.5 px-2.5 text-right font-mono">
                      <span
                        className={cn(
                          (st.weather.rain_7d_mm ?? 0) >= 25
                            ? "font-bold text-blue-400"
                            : (st.weather.rain_7d_mm ?? 0) > 0
                            ? "text-sky-400"
                            : "text-muted-foreground"
                        )}
                      >
                        {st.weather.rain_7d_mm != null ? `${st.weather.rain_7d_mm.toFixed(1)} mm` : "—"}
                      </span>
                    </td>
                    {isLive ? (
                      <>
                        <td className="py-2.5 px-2.5 text-right font-mono text-muted-foreground">
                          {st.weather.wind_kmh != null ? (
                            <span className="inline-flex items-center gap-1">
                              <Wind className="h-3 w-3 text-muted-foreground/70" />
                              {st.weather.wind_kmh.toFixed(1)} km/h
                            </span>
                          ) : (
                            "—"
                          )}
                        </td>
                        <td className="py-2.5 pl-2.5 pr-4">
                          {st.weather.weather_label ? (
                            <Badge variant="secondary" className="text-[10px] font-medium">
                              {st.weather.weather_label}
                            </Badge>
                          ) : (
                            "—"
                          )}
                        </td>
                      </>
                    ) : (
                      <td className="py-2.5 pl-2.5 pr-4">
                        <span
                          className="inline-flex rounded-full px-2 py-0.5 text-[10px] font-semibold text-white"
                          style={{ backgroundColor: st.flood_status_color }}
                        >
                          {st.flood_status}
                        </span>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
