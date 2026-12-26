import { IndiaReservoirs } from "@/components/historical/IndiaReservoirs";
import { FfdTrends } from "@/components/historical/FfdTrends";
import { useLivePakistan } from "@/hooks/useLivePakistan";
import React, { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  ArrowRight,
  BarChart2,
  CloudRain,
  GitBranch,
  Globe2,
  MapPin,
  Search,
  Table as TableIcon,
  TrendingUp,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { hydroApi } from "@/services/api";
import type {
  BasinNetworkResponse,
  BasinStation,
  HistoricalPeaksResponse,
  HistoricalSnapshotResponse,
  HistoricalSummaryResponse,
} from "@/types/api";
import { cn, formatCoords } from "@/lib/utils";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { BasinFlowDiagram } from "@/components/network/BasinFlowDiagram";
import { HistoricalDateBar } from "@/components/historical/HistoricalDateBar";
import { LiveModeBanner } from "@/components/historical/LiveModeBanner";
import { StationHistoryCharts } from "@/components/historical/StationHistoryCharts";
import { BasinWeatherPanel } from "@/components/historical/BasinWeatherPanel";

export function RiverNetworkPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const initialStationParam = searchParams.get("station");
  const initialDateParam = searchParams.get("date");

  const [mode, setMode] = useState<"live" | "historical">(initialDateParam ? "historical" : "live");
  const [network, setNetwork] = useState<BasinNetworkResponse | null>(null);
  const [histSummary, setHistSummary] = useState<HistoricalSummaryResponse | null>(null);
  const [peaks, setPeaks] = useState<HistoricalPeaksResponse | null>(null);
  const { liveSnapshot, liveLoading, liveError, fetchLive } = useLivePakistan();
  const [selectedDate, setSelectedDate] = useState<string>(initialDateParam || "");
  const [snapshot, setSnapshot] = useState<HistoricalSnapshotResponse | null>(null);
  const [snapLoading, setSnapLoading] = useState(false);
  const [playing, setPlaying] = useState(false);

  const [selectedStation, setSelectedStation] = useState<BasinStation | null>(null);
  const [activeTab, setActiveTab] = useState<string>(initialStationParam ? "charts" : "diagram");
  const [filterCat, setFilterCat] = useState<"all" | "storage" | "pass_through">("all");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    Promise.all([
      hydroApi.getNetwork(),
      hydroApi.getHistoricalSummary(),
      hydroApi.getHistoricalPeaks(),
    ])
      .then(async ([n, hSum, pk]) => {
        if (!active) return;
        setNetwork(n);
        setHistSummary(hSum);
        setPeaks(pk);
        const initDate = initialDateParam || hSum.default_date;
        setSelectedDate(initDate);
        const found = initialStationParam
          ? n.stations.find((s) => s.id === initialStationParam) || null
          : null;
        setSelectedStation(found);
        const [liveRes, snap] = await Promise.all([
          fetchLive(false),
          hydroApi.getHistoricalSnapshot(initDate),
        ]);
        if (!active) return;
        setSnapshot(snap);
        if (!liveRes) setMode("historical");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (loading || !selectedDate) return;
    let active = true;
    setSnapLoading(true);
    hydroApi
      .getHistoricalSnapshot(selectedDate)
      .then((snap) => {
        if (active) setSnapshot(snap);
      })
      .catch(() => {})
      .finally(() => {
        if (active) setSnapLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selectedDate, loading]);

  const filteredStations = useMemo(() => {
    if (!network) return [];
    const q = search.trim().toLowerCase();
    return network.stations.filter((st) => {
      if (filterCat !== "all" && st.category !== filterCat) return false;
      if (q) {
        return (
          st.name.toLowerCase().includes(q) ||
          st.river.toLowerCase().includes(q) ||
          st.country.toLowerCase().includes(q) ||
          String(st.num) === q
        );
      }
      return true;
    });
  }, [network, filterCat, search]);

  if (loading || !network) {
    return (
      <div className="space-y-5">
        <Skeleton className="h-14 rounded-xl" />
        <Skeleton className="h-[560px] rounded-xl" />
      </div>
    );
  }

  const ns = network.summary;
  const activeSnap = mode === "live" && liveSnapshot ? liveSnapshot : snapshot;
  const chartStation = activeSnap?.stations.find((s) => s.id === (selectedStation?.id || "tarbela"));
  const isLive = mode === "live" && Boolean(liveSnapshot);

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-xl font-bold tracking-tight">River Flow &amp; Weather Explorer</h2>
          <p className="text-xs text-muted-foreground">
            {ns.total_points} official Indus Basin locations ({ns.pakistan_points} Pakistan FFC + {ns.india_points} India CWC) · {ns.edges_count} natural routing edges
          </p>
        </div>
        <Button size="sm" variant="outline" onClick={() => navigate(isLive ? "/map" : `/map?date=${selectedDate}`)}>
          <Globe2 className="h-4 w-4" />
          Open River Map
        </Button>
      </div>

      <LiveModeBanner
        mode={mode}
        onChangeMode={(next) => {
          setMode(next);
          if (next === "live" && !liveSnapshot) fetchLive(true);
        }}
        liveSnapshot={liveSnapshot}
        selectedDate={selectedDate}
        liveLoading={liveLoading}
        liveError={liveError}
        onRefreshLive={() => fetchLive(true)}
      />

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

      <Tabs value={activeTab} onValueChange={setActiveTab} className="w-full">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <TabsList className="h-auto flex-wrap justify-start">
            <TabsTrigger value="diagram">
              <GitBranch className="h-3.5 w-3.5 mr-1.5" />
              Confluence Flow Diagram
            </TabsTrigger>
            <TabsTrigger value="weather">
              <CloudRain className="h-3.5 w-3.5 mr-1.5" />
              Basin Weather ({ns.total_points})
            </TabsTrigger>
            <TabsTrigger value="charts">
              <BarChart2 className="h-3.5 w-3.5 mr-1.5" />
              Station Hydro &amp; Weather Charts
            </TabsTrigger>
            <TabsTrigger value="extremes">
              <TrendingUp className="h-3.5 w-3.5 mr-1.5" />
              Historical Extremes (1982–2025)
            </TabsTrigger>
            <TabsTrigger value="directory">
              <TableIcon className="h-3.5 w-3.5 mr-1.5" />
              {ns.total_points}-Station Directory
            </TabsTrigger>
          </TabsList>

          {activeTab === "charts" && (
            <select
              value={selectedStation?.id || "tarbela"}
              onChange={(e) => {
                const st = network.stations.find((x) => x.id === e.target.value) || null;
                setSelectedStation(st);
              }}
              className="h-8 rounded-lg border border-border bg-card px-2.5 text-xs text-foreground"
            >
              {network.stations.map((st) => (
                <option key={st.id} value={st.id}>
                  #{st.num} {st.name} ({st.river} · {st.country})
                </option>
              ))}
            </select>
          )}
        </div>

        <TabsContent value="diagram">
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-base">
                Indus Basin Natural River Confluences —{" "}
                <span className="font-mono text-primary">
                  {isLive ? `PMD · ${activeSnap?.updated_pkt}` : selectedDate}
                </span>
              </CardTitle>
              <CardDescription>
                Physical river merges (Attock Kabul–Indus, Harike Beas–Sutlej, Trimmu Jhelum–Chenab, Ahmadpur Sial Ravi–Chenab, Panjnad, and Mithankot). Click any node to trace upstream &amp; downstream flow.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <BasinFlowDiagram
                network={network}
                snapshot={activeSnap}
                selectedStationId={selectedStation?.id || null}
                onSelectStation={setSelectedStation}
              />
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="weather">
          {activeSnap && (
            <BasinWeatherPanel
              snapshot={activeSnap}
              onSelectStation={(stId) => {
                const found = network.stations.find((x) => x.id === stId) || null;
                setSelectedStation(found);
                setActiveTab("charts");
              }}
            />
          )}
        </TabsContent>

        <TabsContent value="charts" className="space-y-4">
          {isLive && chartStation?.country === "India" && (
            <IndiaReservoirs stations={[chartStation]} loading={liveLoading} />
          )}
          {isLive && chartStation?.country === "Pakistan" && (
            <FfdTrends station={chartStation} loading={liveLoading} />
          )}
          <StationHistoryCharts
            stationId={selectedStation?.id || "tarbela"}
            centerDate={selectedDate}
            onJumpToDate={(date) => { setSelectedDate(date); setMode("historical"); }}
          />
        </TabsContent>

        <TabsContent value="extremes" className="space-y-5">
          {peaks && (
            <>
              <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
                <Card className="lg:col-span-7">
                  <CardHeader>
                    <CardTitle className="text-base">
                      All-Time Peak Discharge ({ns.pakistan_points} Pakistan FFC Stations)
                    </CardTitle>
                    <CardDescription>Maximum observed daily flow (1982–2025, cusecs)</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div className="h-72">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart
                          data={peaks.stations.filter((st) => st.peak_cusecs != null)}
                          margin={{ top: 8, right: 16, left: 4, bottom: 32 }}
                        >
                          <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" opacity={0.35} />
                          <XAxis
                            dataKey="name"
                            angle={-32}
                            textAnchor="end"
                            height={62}
                            tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
                          />
                          <YAxis
                            tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
                            tickFormatter={(v: number) => `${Math.round(v / 1000)}k`}
                          />
                          <Tooltip
                            formatter={(val: any) => [`${Number(val).toLocaleString()} cusecs`, "All-Time Peak"]}
                            contentStyle={{
                              backgroundColor: "hsl(var(--card))",
                              borderColor: "hsl(var(--border))",
                              borderRadius: 8,
                              fontSize: 12,
                            }}
                          />
                          <Bar dataKey="peak_cusecs" name="Peak Discharge" fill="#ef4444" radius={[4, 4, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </CardContent>
                </Card>

                <Card className="lg:col-span-5">
                  <CardHeader>
                    <CardTitle className="text-base">Peak 24-Hour Rainfall (Top 10 Stations)</CardTitle>
                    <CardDescription>Highest single-day rainfall (mm/day) across all {ns.total_points} stations</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div className="h-72">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart
                          data={[...peaks.stations]
                            .filter((s) => s.max_rain_mm != null)
                            .sort((a, b) => (b.max_rain_mm || 0) - (a.max_rain_mm || 0))
                            .slice(0, 10)}
                          layout="vertical"
                          margin={{ top: 4, right: 18, left: 8, bottom: 0 }}
                        >
                          <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" opacity={0.35} />
                          <XAxis type="number" unit="mm" tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }} />
                          <YAxis
                            type="category"
                            dataKey="name"
                            width={118}
                            tick={{ fontSize: 10, fill: "hsl(var(--muted-foreground))" }}
                          />
                          <Tooltip
                            formatter={(v: any) => [`${Number(v).toFixed(1)} mm`, "Max 24h Rain"]}
                            contentStyle={{
                              backgroundColor: "hsl(var(--card))",
                              borderColor: "hsl(var(--border))",
                              borderRadius: 8,
                              fontSize: 12,
                            }}
                          />
                          <Bar dataKey="max_rain_mm" fill="#0ea5e9" radius={[0, 4, 4, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </CardContent>
                </Card>
              </div>

              <Card>
                <CardHeader className="pb-3">
                  <CardTitle className="text-base">Long-Term Station Extremes &amp; Climate Baseline</CardTitle>
                  <CardDescription>Computed directly from the ingested {ns.total_points}-station SQLite archive</CardDescription>
                </CardHeader>
                <CardContent className="p-0">
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-y border-border/80 bg-secondary/30 text-[10px] uppercase tracking-wider text-muted-foreground">
                          <th className="py-2.5 pl-4 pr-2">#</th>
                          <th className="py-2.5 px-2.5">Station</th>
                          <th className="py-2.5 px-2.5">River</th>
                          <th className="py-2.5 px-2.5 text-right">Days</th>
                          <th className="py-2.5 px-2.5 text-right">Peak Flow (cs)</th>
                          <th className="py-2.5 px-2.5 text-right">Avg Flow (cs)</th>
                          <th className="py-2.5 px-2.5 text-right">Level Range (m)</th>
                          <th className="py-2.5 px-2.5 text-right">Max Rain (mm)</th>
                          <th className="py-2.5 px-2.5 text-right">Avg Temp</th>
                          <th className="py-2.5 pl-2.5 pr-4 text-right">Avg RH2M</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border/50 font-mono">
                        {peaks.stations.map((st) => (
                          <tr
                            key={st.id}
                            onClick={() => {
                              const found = network.stations.find((x) => x.id === st.id) || null;
                              setSelectedStation(found);
                              setActiveTab("charts");
                            }}
                            className="cursor-pointer hover:bg-secondary/35 transition-colors"
                          >
                            <td className="py-2.5 pl-4 pr-2 text-muted-foreground">{st.num}</td>
                            <td className="py-2.5 px-2.5 font-sans font-semibold text-foreground">{st.name}</td>
                            <td className="py-2.5 px-2.5 font-sans text-muted-foreground">{st.river}</td>
                            <td className="py-2.5 px-2.5 text-right text-muted-foreground">{st.days_recorded.toLocaleString()}</td>
                            <td className="py-2.5 px-2.5 text-right text-red-400 font-semibold">
                              {st.peak_cusecs != null ? Math.round(st.peak_cusecs).toLocaleString() : "—"}
                            </td>
                            <td className="py-2.5 px-2.5 text-right">
                              {st.avg_cusecs != null ? Math.round(st.avg_cusecs).toLocaleString() : "—"}
                            </td>
                            <td className="py-2.5 px-2.5 text-right text-sky-400">
                              {st.min_level_m != null && st.max_level_m != null
                                ? `${st.min_level_m}–${st.max_level_m}m`
                                : "—"}
                            </td>
                            <td className="py-2.5 px-2.5 text-right text-sky-400">
                              {st.max_rain_mm != null ? st.max_rain_mm.toFixed(1) : "—"}
                            </td>
                            <td className="py-2.5 px-2.5 text-right">
                              {st.avg_t2m_c != null ? `${st.avg_t2m_c}°C` : "—"}
                            </td>
                            <td className="py-2.5 pl-2.5 pr-4 text-right">
                              {st.avg_rh2m_pct != null ? `${st.avg_rh2m_pct}%` : "—"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </CardContent>
              </Card>
            </>
          )}
        </TabsContent>

        <TabsContent value="directory">
          <Card>
            <CardHeader className="pb-3">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <CardTitle className="text-base">Official {ns.total_points} Monitoring Locations</CardTitle>
                  <CardDescription>
                    Pakistan FFC ({ns.pakistan_points}) &amp; India CWC ({ns.india_points}) coordinates, reservoir limits, and downstream routing
                  </CardDescription>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <div className="relative">
                    <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
                    <Input
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                      placeholder="Search station or river..."
                      className="h-8 w-44 pl-8 text-xs"
                    />
                  </div>
                  <div className="flex rounded-lg bg-secondary/70 p-0.5 text-[11px]">
                    {(
                      [
                        { id: "all", label: `All (${ns.total_points})` },
                        { id: "storage", label: `Reservoirs (${ns.storage_total})` },
                        { id: "pass_through", label: `Gauges (${ns.pass_through_total})` },
                      ] as const
                    ).map((tab) => (
                      <button
                        key={tab.id}
                        onClick={() => setFilterCat(tab.id)}
                        className={cn(
                          "rounded-md px-2.5 py-1 font-medium transition-colors",
                          filterCat === tab.id
                            ? "bg-card text-foreground shadow-sm"
                            : "text-muted-foreground hover:text-foreground"
                        )}
                      >
                        {tab.label}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            </CardHeader>
            <CardContent className="p-0">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-y border-border/80 bg-secondary/30 text-[10px] uppercase tracking-wider text-muted-foreground">
                      <th className="py-2.5 pl-4 pr-2">#</th>
                      <th className="py-2.5 px-2.5">Station</th>
                      <th className="py-2.5 px-2.5">Type</th>
                      <th className="py-2.5 px-2.5">Source / Period</th>
                      <th className="py-2.5 px-2.5">River</th>
                      <th className="py-2.5 px-2.5">Coordinates</th>
                      <th className="py-2.5 px-2.5">Max Limit / Next Point</th>
                      <th className="py-2.5 pl-2.5 pr-4 text-right">Charts</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/50">
                    {filteredStations.map((st) => {
                      const nextNames = st.immediate_downstream_ids
                        .map((nid) => network.stations.find((x) => x.id === nid)?.name || nid)
                        .join(", ");
                      return (
                        <tr
                          key={st.id}
                          onClick={() => {
                            setSelectedStation(st);
                            setActiveTab("charts");
                          }}
                          className="cursor-pointer transition-colors hover:bg-secondary/35"
                        >
                          <td className="py-2.5 pl-4 pr-2 font-mono text-muted-foreground">{st.num}</td>
                          <td className="py-2.5 px-2.5 font-semibold text-foreground">{st.name}</td>
                          <td className="py-2.5 px-2.5">
                            <Badge variant={st.category === "storage" ? "default" : "secondary"}>
                              {st.category === "storage" ? "Reservoir" : "River Gauge"}
                            </Badge>
                          </td>
                          <td className="py-2.5 px-2.5 text-muted-foreground">
                            {st.source_agency} · <span className="font-mono">{st.data_period}</span>
                          </td>
                          <td className="py-2.5 px-2.5 font-medium">{st.river}</td>
                          <td className="py-2.5 px-2.5 font-mono text-[11px] text-muted-foreground">
                            <span className="inline-flex items-center gap-1">
                              <MapPin className="h-3 w-3 text-primary" />
                              {formatCoords(st.lat, st.lon)}
                            </span>
                          </td>
                          <td className="py-2.5 px-2.5 text-muted-foreground">
                            {st.category === "storage" && (
                              <span className="font-mono text-[10px] text-sky-400 mr-2">
                                Max {st.country === "Pakistan" ? `${st.max_level_ft} ft` : `${st.max_level_m} m`}
                              </span>
                            )}
                            {nextNames ? (
                              <span className="inline-flex items-center gap-1 text-[11px]">
                                <ArrowRight className="h-3 w-3 text-muted-foreground" />
                                {nextNames}
                              </span>
                            ) : (
                              <span className="text-sky-400 text-[11px]">Indus Delta</span>
                            )}
                          </td>
                          <td className="py-2.5 pl-2.5 pr-4 text-right" onClick={(e) => e.stopPropagation()}>
                            <Button
                              variant="outline"
                              size="sm"
                              className="h-7 px-2 text-[11px]"
                              onClick={() => {
                                setSelectedStation(st);
                                setActiveTab("charts");
                              }}
                            >
                              View Charts
                            </Button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
