import { IndiaReservoirs } from "@/components/historical/IndiaReservoirs";
import { FfdTrends, FlowWeek } from "@/components/historical/FfdTrends";
import { useLivePakistan } from "@/hooks/useLivePakistan";
import React, { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  BarChart2,
  CloudRain,
  Database,
  Download,
  GitBranch,
  Globe2,
  RefreshCw,
  Table as TableIcon,
  Waves,
} from "lucide-react";
import { getApiBaseUrl, hydroApi } from "@/services/api";
import type {
  BasinNetworkResponse,
  BasinStation,
  HistoricalSnapshotResponse,
  HistoricalSummaryResponse,
} from "@/types/api";
import { cn } from "@/lib/utils";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { FloodMap } from "@/components/map/FloodMap";
import { HistoricalDateBar } from "@/components/historical/HistoricalDateBar";
import { LiveModeBanner } from "@/components/historical/LiveModeBanner";
import { StationHistoryCharts } from "@/components/historical/StationHistoryCharts";
import { BasinWeatherPanel } from "@/components/historical/BasinWeatherPanel";

function trendBadge(trend?: "up" | "down" | "right" | null, label?: string | null) {
  if (!trend) return "—";
  const glyph = trend === "up" ? "▲" : trend === "down" ? "▼" : "▬";
  const cls =
    trend === "up"
      ? "text-red-400"
      : trend === "down"
      ? "text-sky-400"
      : "text-muted-foreground";
  return (
    <span className={cn("font-medium", cls)}>
      {glyph} {label || trend}
    </span>
  );
}

export function DashboardPage() {
  const navigate = useNavigate();
  const indiaRef = useRef<HTMLDivElement>(null);
  const trendRef = useRef<HTMLDivElement>(null);
  const detailRef = useRef<HTMLDivElement>(null);

  const [mode, setMode] = useState<"live" | "historical">("live");
  const [network, setNetwork] = useState<BasinNetworkResponse | null>(null);
  const [histSummary, setHistSummary] = useState<HistoricalSummaryResponse | null>(null);

  const { liveSnapshot, liveLoading, liveError, fetchLive } = useLivePakistan();

  const [selectedDate, setSelectedDate] = useState<string>("");
  const [histSnapshot, setHistSnapshot] = useState<HistoricalSnapshotResponse | null>(null);
  const [snapLoading, setSnapLoading] = useState(false);
  const [playing, setPlaying] = useState(false);

  const [selectedStation, setSelectedStation] = useState<BasinStation | null>(null);
  const [chartStationId, setChartStationId] = useState<string>("tarbela");
  const [bottomTab, setBottomTab] = useState<string>("table");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadInitial = async () => {
    setLoading(true);
    setError(null);
    try {
      const [nRes, hSum] = await Promise.all([
        hydroApi.getNetwork(),
        hydroApi.getHistoricalSummary(),
      ]);
      setNetwork(nRes);
      setHistSummary(hSum);
      const initDate = hSum.default_date;
      setSelectedDate(initDate);

      const [liveRes, initHistSnap] = await Promise.all([
        fetchLive(false),
        hydroApi.getHistoricalSnapshot(initDate),
      ]);
      setHistSnapshot(initHistSnap);

      if (!liveRes) {
        setMode("historical");
        if (initHistSnap.summary.peak_discharge?.id) {
          setChartStationId(initHistSnap.summary.peak_discharge.id);
        }
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || err?.message || "Failed to load dashboard data.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadInitial();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (loading || !selectedDate) return;
    let active = true;
    setSnapLoading(true);
    hydroApi
      .getHistoricalSnapshot(selectedDate)
      .then((snap) => {
        if (active) setHistSnapshot(snap);
      })
      .catch(() => {})
      .finally(() => {
        if (active) setSnapLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedDate, loading]);

  const activeSnapshot = mode === "live" && liveSnapshot ? liveSnapshot : histSnapshot;
  const isLive = mode === "live" && Boolean(liveSnapshot);

  const handleSelectStation = (st: BasinStation | null) => {
    setSelectedStation(st);
    if (st) setChartStationId(st.id);
  };

  if (loading) {
    return (
      <div className="space-y-5">
        <Skeleton className="h-14 rounded-xl" />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-24 rounded-xl" />
          ))}
        </div>
        <Skeleton className="h-[540px] rounded-xl" />
      </div>
    );
  }

  if (error || !network || !activeSnapshot) {
    return (
      <Card className="border-red-500/40 bg-red-500/5">
        <CardContent className="p-6 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
          <div className="space-y-1">
            <h2 className="text-base font-semibold text-red-400">Backend Unavailable</h2>
            <p className="text-sm text-muted-foreground">{error || "Could not connect to HydroVision API."}</p>
          </div>
          <Button onClick={loadInitial} variant="outline" size="sm">
            <RefreshCw className="h-4 w-4" />
            Retry
          </Button>
        </CardContent>
      </Card>
    );
  }

  const ss = activeSnapshot.summary;
  const ns = network.summary;
  const pakistan = activeSnapshot.stations.filter((s) => s.country === "Pakistan");
  const trendStation = pakistan.find((s) => s.id === chartStationId) ?? pakistan[0];
  const inspectStation = (st: BasinStation) => {
    handleSelectStation(st);
    if (!isLive) setBottomTab("charts");
    const target = !isLive ? detailRef : st.country === "India" ? indiaRef : trendRef;
    target.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  const liveTarbela = isLive ? activeSnapshot.stations.find((s) => s.id === "tarbela") : null;
  const liveMangla = isLive ? activeSnapshot.stations.find((s) => s.id === "mangla") : null;

  return (
    <div className="space-y-4">
      {/* Live PMD FFD vs Historical Archive Switcher */}
      <LiveModeBanner
        mode={mode}
        onChangeMode={(next) => {
          setMode(next);
          if (next === "live" && !liveSnapshot) {
            fetchLive(true);
          }
        }}
        liveSnapshot={liveSnapshot}
        selectedDate={selectedDate}
        liveLoading={liveLoading}
        liveError={liveError}
        onRefreshLive={() => fetchLive(true)}
      />

      {/* Historical Date Bar (shown only when in Historical Archive mode) */}
      {mode === "historical" && (
        <HistoricalDateBar
          date={selectedDate}
          onChangeDate={setSelectedDate}
          summary={histSummary}
          playing={playing}
          onTogglePlay={() => setPlaying((p) => !p)}
          loading={snapLoading}
        />
      )}

      {/* Live 6-River Status Strip directly from PMD FFD */}
      {isLive && activeSnapshot.rivers_summary && activeSnapshot.rivers_summary.length > 0 && (
        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
          {activeSnapshot.rivers_summary.map((rv) => (
            <div
              key={rv.river}
              className="rounded-xl border border-border/80 bg-card/90 px-3 py-2.5 text-xs space-y-1"
            >
              <div className="flex items-center justify-between gap-1">
                <span className="font-bold text-foreground">{rv.river}</span>
                <span
                  className="inline-flex rounded-full px-1.5 py-0.5 text-[9.5px] font-semibold text-white"
                  style={{ backgroundColor: rv.status_color }}
                >
                  {rv.status}
                </span>
              </div>
              <div className="font-mono text-sm font-bold text-foreground">
                {rv.discharge_cusecs != null ? (
                  <>
                    {rv.discharge_text} <span className="text-[10px] font-normal text-muted-foreground">cs</span>
                  </>
                ) : (
                  <span className="font-sans text-xs font-medium text-muted-foreground">No record</span>
                )}
              </div>
              <div className="flex items-center justify-between text-[10px] text-muted-foreground truncate">
                <span className="truncate">{rv.station}</span>
                {trendBadge(rv.trend, rv.trend_label)}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* 4 Clean Real-Data KPI Cards */}
      <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 xl:grid-cols-4">
        <Card>
          <CardContent className="p-4 flex items-start justify-between gap-3">
            <div>
              <div className="text-xs font-medium text-muted-foreground">
                {isLive ? "Live Flood Alerts (PMD)" : "Flood Alerts on Date"}
              </div>
              <div className="mt-1.5 text-2xl font-bold font-mono tracking-tight">
                {ss.stations_in_flood}{" "}
                <span className="text-sm font-normal text-muted-foreground">
                  / {isLive ? ss.active_pakistan_stations : ss.active_hydro_stations} {isLive ? "PK live" : "active"}
                </span>
              </div>
              <div className="mt-1 text-[11px] text-muted-foreground">
                {isLive
                  ? `${ss.active_pakistan_stations} Pakistan PMD · ${liveLoading ? "Checking CWC…" : `${ss.active_indian_reservoirs} India CWC`}`
                  : `${ns.total_points} stations (${ns.pakistan_points} FFC · ${ns.india_points} CWC)`}
              </div>
            </div>
            <div
              className={cn(
                "flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border",
                ss.stations_in_flood > 0
                  ? "border-red-500/30 bg-red-500/10 text-red-400"
                  : "border-emerald-500/30 bg-emerald-500/10 text-emerald-400"
              )}
            >
              <AlertTriangle className="h-4 w-4" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-4 flex items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="text-xs font-medium text-muted-foreground">
                {isLive ? "Live Peak Discharge" : "Peak Basin Discharge"}
              </div>
              <div className="mt-1.5 text-2xl font-bold font-mono tracking-tight truncate">
                {ss.peak_discharge ? `${Math.round(ss.peak_discharge.cusecs).toLocaleString()}` : "—"}
                {ss.peak_discharge && <span className="text-xs font-normal text-muted-foreground ml-1">cs</span>}
              </div>
              <div className="mt-1 text-[11px] text-muted-foreground truncate">
                {ss.peak_discharge
                  ? `${ss.peak_discharge.name} (${ss.peak_discharge.river}) · ${ss.peak_discharge.status}`
                  : "No discharge reading"}
              </div>
            </div>
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-orange-500/30 bg-orange-500/10 text-orange-400">
              <Waves className="h-4 w-4" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-4 flex items-start justify-between gap-3">
            <div className="min-w-0">
              <div className="text-xs font-medium text-muted-foreground">
                {isLive ? "Live Basin Weather (21 Pts)" : "Basin Weather & Rainfall"}
              </div>
              <div className="mt-1.5 text-2xl font-bold font-mono tracking-tight flex items-baseline gap-2">
                <span className="text-orange-400">
                  {ss.basin_avg_temp_c != null ? `${ss.basin_avg_temp_c.toFixed(1)}°C` : "—"}
                </span>
                <span className="text-sm font-normal text-cyan-400">
                  {ss.basin_avg_rh2m_pct != null ? `${Math.round(ss.basin_avg_rh2m_pct)}% RH` : ""}
                </span>
              </div>
              <div className="mt-1 text-[11px] text-muted-foreground truncate">
                {ss.wettest_station && ss.wettest_station.rain_mm > 0
                  ? `Rain ${ss.wettest_station.rain_mm.toFixed(1)}mm (${ss.wettest_station.name})`
                  : ss.wettest_7d_station && ss.wettest_7d_station.rain_7d_mm > 0
                  ? `7d Rain ${ss.wettest_7d_station.rain_7d_mm.toFixed(1)}mm (${ss.wettest_7d_station.name})`
                  : "Dry across all 21 stations"}
              </div>
            </div>
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-sky-500/30 bg-sky-500/10 text-sky-400">
              <CloudRain className="h-4 w-4" />
            </div>
          </CardContent>
        </Card>

        {isLive ? (
          <Card>
            <CardContent className="p-4 flex items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="text-xs font-medium text-muted-foreground">Live Dam Levels (PMD)</div>
                <div className="mt-1.5 text-base font-bold font-mono tracking-tight leading-snug">
                  <div>
                    Tarbela{" "}
                    <span className="text-sky-400">
                      {liveTarbela?.level_ft != null ? `${liveTarbela.level_ft.toFixed(2)} ft` : "—"}
                    </span>
                  </div>
                  <div className="text-sm text-muted-foreground">
                    Mangla{" "}
                    <span className="text-foreground">
                      {liveMangla?.level_ft != null ? `${liveMangla.level_ft.toFixed(2)} ft` : "—"}
                    </span>
                  </div>
                </div>
                <div className="mt-0.5 text-[10px] text-muted-foreground truncate">
                  PMD Bulletin: <span className="text-emerald-400 font-medium">{activeSnapshot.national_status || "Normal"}</span>
                </div>
              </div>
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-violet-500/30 bg-violet-500/10 text-violet-400">
                <Database className="h-4 w-4" />
              </div>
            </CardContent>
          </Card>
        ) : (
          <Card>
            <CardContent className="p-4 flex items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="text-xs font-medium text-muted-foreground">
                  {ns.storage_total} Storage Reservoirs
                </div>
                <div className="mt-1.5 text-xl font-bold font-mono tracking-tight truncate">
                  {ss.reservoirs_near_max}{" "}
                  <span className="text-sm font-normal text-muted-foreground">within 5 m of max</span>
                </div>
                <div className="mt-1 text-[11px] text-muted-foreground truncate">
                  {ns.storage_pakistan} Pakistan FFC · {ns.storage_india} India CWC
                </div>
              </div>
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-violet-500/30 bg-violet-500/10 text-violet-400">
                <Database className="h-4 w-4" />
              </div>
            </CardContent>
          </Card>
        )}
      </div>

      {isLive && (
        <div ref={indiaRef}>
          <IndiaReservoirs stations={activeSnapshot.stations.filter((s) => s.country === "India")} loading={liveLoading} />
        </div>
      )}

      {isLive && trendStation && (
        <div ref={trendRef}>
          <FfdTrends
            station={trendStation}
            stations={pakistan}
            onSelect={setChartStationId}
            loading={liveLoading}
          />
        </div>
      )}

      {/* Hero Interactive Indus Basin River State Map */}
      <Card className="overflow-hidden">
        <CardHeader className="py-3.5 px-5 border-b border-border/70 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-2.5">
            <Globe2 className="h-4 w-4 text-primary shrink-0" />
            <div>
              <CardTitle className="text-sm font-semibold flex flex-wrap items-center gap-2">
                <span>
                  Indus Basin River State Map ({isLive ? "PMD & CWC" : `${ns.total_points} Points`}) —{" "}
                  <span className="font-mono text-primary">
                    {isLive ? `PMD · ${activeSnapshot.updated_pkt}` : activeSnapshot.date}
                  </span>
                </span>
              </CardTitle>
              <CardDescription className="text-[11px]">
                {isLive
                  ? "Pakistan river flows from PMD FFD and weekly Indian reservoir levels from CWC. Select a station for its observation date."
                  : "Official PMD/FFD flood severity limits · Click any station to trace upstream/downstream flow"}
              </CardDescription>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              className="h-7 text-xs"
              onClick={() => navigate(isLive ? "/network" : `/network?date=${selectedDate}`)}
            >
              <GitBranch className="h-3.5 w-3.5" />
              Flow Diagram
            </Button>
            <Button
              variant="outline"
              size="sm"
              className="h-7 text-xs"
              onClick={() => navigate(isLive ? "/map" : `/map?date=${selectedDate}`)}
            >
              Fullscreen Map
              <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </div>
        </CardHeader>
        <CardContent className="p-0">
          <FloodMap
            network={network}
            snapshot={activeSnapshot}
            selectedStationId={selectedStation?.id || null}
            onSelectStation={handleSelectStation}
            onInspectStationHistory={inspectStation}
            heightClass="h-[660px] rounded-none border-0"
          />
        </CardContent>
      </Card>

      {/* Tabbed Bottom Section: Live / Daily Readings vs. Historical Station Charts */}
      <div ref={detailRef}>
        <Tabs value={bottomTab} onValueChange={setBottomTab} className="w-full">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <TabsList className="h-auto flex-wrap justify-start">
              <TabsTrigger value="table">
                <TableIcon className="h-3.5 w-3.5 mr-1.5" />
                {isLive
                  ? `Live Pakistan (${ns.pakistan_points})`
                  : `${ns.total_points}-Station Daily Readings (${activeSnapshot.date})`}
              </TabsTrigger>
              <TabsTrigger value="weather">
                <CloudRain className="h-3.5 w-3.5 mr-1.5" />
                Basin Weather ({ns.total_points})
              </TabsTrigger>
              <TabsTrigger value="charts">
                <BarChart2 className="h-3.5 w-3.5 mr-1.5" />
                Archive Charts
              </TabsTrigger>
            </TabsList>

            {bottomTab === "table" && isLive && activeSnapshot.station_pages_loaded && !activeSnapshot.storage_warning && (
              <div className="flex flex-wrap gap-2">
                {(["live", "history"] as const).map((dataset) => (
                  <Button asChild variant="outline" size="sm" key={dataset}>
                    <a href={`${getApiBaseUrl()}/api/live/pakistan/export?dataset=${dataset}`} download>
                      <Download className="h-3.5 w-3.5" />
                      {dataset === "live" ? "Live CSV" : "History CSV"}
                    </a>
                  </Button>
                ))}
              </div>
            )}
            {bottomTab === "charts" && (
              <select
                value={chartStationId}
                onChange={(e) => setChartStationId(e.target.value)}
                className="h-8 rounded-lg border border-border bg-card px-2.5 text-xs text-foreground"
              >
                {network.stations.map((st) => (
                  <option key={st.id} value={st.id}>
                    #{st.num} {st.name} ({st.river})
                  </option>
                ))}
              </select>
            )}
          </div>

          <TabsContent value="table" className="space-y-4">
            <Card>
              <CardContent className="p-0">
                <div className="overflow-x-auto">
                  {isLive ? (
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-border/80 bg-secondary/30 text-[10px] uppercase tracking-wider text-muted-foreground">
                          <th className="py-2.5 pl-4 pr-2">#</th>
                          <th className="py-2.5 px-2.5">Station</th>
                          <th className="py-2.5 px-2.5">River</th>
                          <th className="py-2.5 px-2.5">PMD Status</th>
                          <th className="py-2.5 px-2.5 text-right">Inflow (cs)</th>
                          <th className="py-2.5 px-2.5 text-right">Outflow / discharge (cs)</th>
                          <th className="py-2.5 px-2.5">PMD trend</th>
                          <th className="py-2.5 px-2.5">7-day flow</th>
                          <th className="py-2.5 px-2.5 text-right">Level (ft)</th>
                          <th className="py-2.5 px-2.5 text-right">Temp</th>
                          <th className="py-2.5 px-2.5 text-right">RH2M</th>
                          <th className="py-2.5 px-2.5 text-right">Rain / 7d</th>
                          <th className="py-2.5 pl-2.5 pr-4">Weather</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border/50">
                        {pakistan.map((st) => (
                          <tr
                            key={st.id}
                            onClick={() => {
                              const base = network.stations.find((x) => x.id === st.id) || null;
                              if (base) inspectStation(base);
                            }}
                            className="cursor-pointer hover:bg-secondary/35 transition-colors"
                          >
                            <td className="py-2.5 pl-4 pr-2 font-mono text-muted-foreground">{st.num}</td>
                            <td className="py-2.5 px-2.5">
                              <div className="font-semibold text-foreground flex items-center gap-2">
                                <span
                                  className={cn(
                                    "inline-block h-2 w-2 shrink-0",
                                    st.category === "storage" ? "rotate-45" : "rounded-full"
                                  )}
                                  style={{ backgroundColor: st.flood_status_color }}
                                />
                                <button type="button" className="whitespace-nowrap hover:underline" aria-label={`Show trends for ${st.name}`}>{st.name}</button>
                              </div>
                              <div className="mt-1 whitespace-nowrap text-[10px] text-muted-foreground">
                                {st.stale && "Stale · "}{st.obs_time || "Time unavailable"}
                              </div>
                            </td>
                            <td className="py-2.5 px-2.5 text-muted-foreground">{st.river}</td>
                            <td className="py-2.5 px-2.5">
                              <span
                                className="inline-flex rounded-full px-2 py-0.5 text-[10px] font-semibold text-white"
                                style={{ backgroundColor: st.flood_status_color }}
                              >
                                {st.flood_status}
                              </span>
                            </td>
                            <td className="py-2.5 px-2.5 text-right font-mono font-semibold">
                              {st.us_cusecs?.toLocaleString() ?? "—"}
                            </td>
                            <td className="py-2.5 px-2.5 text-right font-mono font-semibold">
                              {st.flow_kind === "discharge" && st.peak_cusecs != null
                                ? <>{st.peak_cusecs.toLocaleString()} <span className="text-[10px] font-normal">discharge</span></>
                                : st.ds_cusecs?.toLocaleString() ?? "—"}
                            </td>
                            <td className="py-2.5 px-2.5 text-[11px]">
                              {trendBadge(st.trend, st.trend_label)}
                            </td>
                            <td className="px-2.5 py-1"><FlowWeek station={st} /></td>
                            <td className="py-2.5 px-2.5 text-right font-mono text-sky-400">
                              {st.level_ft != null ? `${st.level_ft.toFixed(2)} ft` : "—"}
                            </td>
                            <td className="py-2.5 px-2.5 text-right font-mono text-orange-400 font-semibold">
                              {st.weather.t2m_c != null ? `${st.weather.t2m_c.toFixed(1)}°C` : "—"}
                            </td>
                            <td className="py-2.5 px-2.5 text-right font-mono text-cyan-400">
                              {st.weather.rh2m_pct != null ? `${Math.round(st.weather.rh2m_pct)}%` : "—"}
                            </td>
                            <td className="py-2.5 px-2.5 text-right font-mono text-sky-400">
                              {st.weather.rain_mm != null || st.weather.rain_7d_mm != null
                                ? `${(st.weather.rain_mm ?? 0).toFixed(1)} / ${(st.weather.rain_7d_mm ?? 0).toFixed(1)} mm`
                                : "—"}
                            </td>
                            <td className="py-2.5 pl-2.5 pr-4 text-[11px] text-muted-foreground">
                              {st.weather.weather_label || "—"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  ) : (
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-border/80 bg-secondary/30 text-[10px] uppercase tracking-wider text-muted-foreground">
                          <th className="py-2.5 pl-4 pr-2">#</th>
                          <th className="py-2.5 px-2.5">Station</th>
                          <th className="py-2.5 px-2.5">River</th>
                          <th className="py-2.5 px-2.5">Status</th>
                          <th className="py-2.5 px-2.5">+24H</th>
                          <th className="py-2.5 px-2.5 text-right">U/S (cs)</th>
                          <th className="py-2.5 px-2.5 text-right">D/S (cs)</th>
                          <th className="py-2.5 px-2.5 text-right">Level</th>
                          <th className="py-2.5 px-2.5 text-right">Rain (mm)</th>
                          <th className="py-2.5 px-2.5 text-right">7d Rain</th>
                          <th className="py-2.5 px-2.5 text-right">Temp</th>
                          <th className="py-2.5 pl-2.5 pr-4 text-right">RH2M</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border/50">
                        {activeSnapshot.stations.map((st) => (
                          <tr
                            key={st.id}
                            onClick={() => {
                              const base = network.stations.find((x) => x.id === st.id) || null;
                              handleSelectStation(base);
                              setBottomTab("charts");
                            }}
                            className="cursor-pointer hover:bg-secondary/35 transition-colors"
                          >
                            <td className="py-2.5 pl-4 pr-2 font-mono text-muted-foreground">{st.num}</td>
                            <td className="py-2.5 px-2.5">
                              <div className="font-semibold text-foreground flex items-center gap-2">
                                <span
                                  className={cn(
                                    "inline-block h-2 w-2 shrink-0",
                                    st.category === "storage" ? "rotate-45" : "rounded-full"
                                  )}
                                  style={{ backgroundColor: st.flood_status_color }}
                                />
                                {st.name}
                              </div>
                            </td>
                            <td className="py-2.5 px-2.5 text-muted-foreground">{st.river}</td>
                            <td className="py-2.5 px-2.5">
                              <span
                                className="inline-flex rounded-full px-2 py-0.5 text-[10px] font-semibold text-white"
                                style={{ backgroundColor: st.flood_status_color }}
                              >
                                {st.flood_status}
                              </span>
                            </td>
                            <td className="py-2.5 px-2.5 text-[11px] font-medium" style={{ color: st.next_24h_color }}>
                              {st.next_24h_status === "No Data" || st.next_24h_status === "Level Only (CWC)"
                                ? "—"
                                : st.next_24h_status.replace(" Flood", "")}
                            </td>
                            <td className="py-2.5 px-2.5 text-right font-mono">
                              {st.us_cusecs != null ? st.us_cusecs.toLocaleString() : "—"}
                            </td>
                            <td className="py-2.5 px-2.5 text-right font-mono">
                              {st.ds_cusecs != null ? st.ds_cusecs.toLocaleString() : "—"}
                            </td>
                            <td className="py-2.5 px-2.5 text-right font-mono text-sky-400">
                              {st.category === "storage"
                                ? st.country === "Pakistan"
                                  ? st.level_ft != null
                                    ? `${st.level_ft.toFixed(1)} ft`
                                    : "—"
                                  : st.level_m != null
                                  ? `${st.level_m.toFixed(1)} m`
                                  : "—"
                                : "—"}
                            </td>
                            <td className="py-2.5 px-2.5 text-right font-mono">
                              {st.weather.rain_mm != null ? st.weather.rain_mm.toFixed(1) : "—"}
                            </td>
                            <td className="py-2.5 px-2.5 text-right font-mono text-sky-400">
                              {st.weather.rain_7d_mm != null ? st.weather.rain_7d_mm.toFixed(1) : "—"}
                            </td>
                            <td className="py-2.5 px-2.5 text-right font-mono">
                              {st.weather.t2m_c != null ? `${st.weather.t2m_c}°C` : "—"}
                            </td>
                            <td className="py-2.5 pl-2.5 pr-4 text-right font-mono">
                              {st.weather.rh2m_pct != null ? `${st.weather.rh2m_pct}%` : "—"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              </CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="weather">
            <BasinWeatherPanel
              snapshot={activeSnapshot}
              onSelectStation={(stId) => {
                const base = network.stations.find((x) => x.id === stId) || null;
                handleSelectStation(base);
                setChartStationId(stId);
                setBottomTab("charts");
              }}
            />
          </TabsContent>

          <TabsContent value="charts">
            <StationHistoryCharts
              stationId={chartStationId}
              centerDate={selectedDate}
              onJumpToDate={(d) => {
                setSelectedDate(d);
                setMode("historical");
              }}
            />
          </TabsContent>
        </Tabs>
      </div>
    </div>
  );
}
