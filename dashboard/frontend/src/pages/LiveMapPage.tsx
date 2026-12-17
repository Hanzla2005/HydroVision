import React, { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  CloudRain,
  Database,
  Navigation,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Thermometer,
} from "lucide-react";
import { hydroApi } from "@/services/api";
import type {
  BasinNetworkResponse,
  BasinStation,
  HistoricalSnapshotResponse,
  HistoricalSummaryResponse,
} from "@/types/api";
import { cn } from "@/lib/utils";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { FloodMap } from "@/components/map/FloodMap";
import { HistoricalDateBar } from "@/components/historical/HistoricalDateBar";
import { LiveModeBanner } from "@/components/historical/LiveModeBanner";

export function LiveMapPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const dateParam = searchParams.get("date");

  const [mode, setMode] = useState<"live" | "historical">(dateParam ? "historical" : "live");
  const [network, setNetwork] = useState<BasinNetworkResponse | null>(null);
  const [histSummary, setHistSummary] = useState<HistoricalSummaryResponse | null>(null);

  const [liveSnapshot, setLiveSnapshot] = useState<HistoricalSnapshotResponse | null>(null);
  const [liveLoading, setLiveLoading] = useState(false);
  const [liveError, setLiveError] = useState<string | null>(null);

  const [selectedDate, setSelectedDate] = useState<string>(dateParam || "");
  const [histSnapshot, setHistSnapshot] = useState<HistoricalSnapshotResponse | null>(null);
  const [snapLoading, setSnapLoading] = useState(false);
  const [playing, setPlaying] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [pointFilter, setPointFilter] = useState<"all" | "flooded" | "storage" | "pass_through">("all");
  const [query, setQuery] = useState("");
  const [selectedStation, setSelectedStation] = useState<BasinStation | null>(null);

  const fetchLive = async (forceRefresh = false) => {
    setLiveLoading(true);
    setLiveError(null);
    try {
      const res = await hydroApi.getLivePakistan(forceRefresh);
      setLiveSnapshot(res);
      return res;
    } catch (err: any) {
      setLiveError(err?.response?.data?.detail || err?.message || "PMD FFD live feed unavailable.");
      return null;
    } finally {
      setLiveLoading(false);
    }
  };

  useEffect(() => {
    setLoading(true);
    Promise.all([hydroApi.getNetwork(), hydroApi.getHistoricalSummary()])
      .then(async ([nData, hSum]) => {
        setNetwork(nData);
        setHistSummary(hSum);
        const initDate = dateParam || hSum.default_date;
        setSelectedDate(initDate);

        const [liveRes, snap] = await Promise.all([
          fetchLive(false),
          hydroApi.getHistoricalSnapshot(initDate),
        ]);
        setHistSnapshot(snap);
        if (!dateParam && liveRes) {
          setMode("live");
        } else if (!liveRes) {
          setMode("historical");
        }
      })
      .catch((err: any) => {
        setError(err?.response?.data?.detail || err?.message || "Failed to load basin map data.");
      })
      .finally(() => setLoading(false));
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

  const snapMap = useMemo(() => {
    const m = new Map<string, HistoricalSnapshotResponse["stations"][number]>();
    for (const st of activeSnapshot?.stations || []) m.set(st.id, st);
    return m;
  }, [activeSnapshot]);

  const filteredStations = useMemo(() => {
    if (!network) return [];
    const q = query.trim().toLowerCase();
    return network.stations.filter((st) => {
      const sn = snapMap.get(st.id);
      if (pointFilter === "storage" && st.category !== "storage") return false;
      if (pointFilter === "pass_through" && st.category !== "pass_through") return false;
      if (
        pointFilter === "flooded" &&
        (!sn ||
          sn.flood_status === "Normal" ||
          sn.flood_status === "No Data" ||
          sn.flood_status === "No Record" ||
          sn.flood_status === "No Live Feed" ||
          sn.flood_status === "Level Only (CWC)")
      ) {
        return false;
      }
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
  }, [network, pointFilter, query, snapMap]);

  const selectStation = (station: BasinStation | null) => {
    setSelectedStation(station);
    if (station && mode === "historical" && selectedDate) {
      setSearchParams({ date: selectedDate }, { replace: true });
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3">
        <LiveModeBanner
          mode={mode}
          onChangeMode={(next) => {
            setMode(next);
            if (next === "live") {
              setSearchParams({}, { replace: true });
              if (!liveSnapshot) fetchLive(true);
            }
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

        <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground px-1">
          <span>
            {isLive ? (
              <>
                Live Pakistan readings fetched from{" "}
                <strong className="text-foreground">PMD Flood Forecasting Division</strong> (
                <span className="font-mono text-emerald-400">{activeSnapshot?.updated_pkt}</span>).
              </>
            ) : (
              <>
                Historical archive for <strong className="font-mono text-foreground">{selectedDate}</strong>{" "}
                (official FFC, CWC &amp; NASA POWER observations).
              </>
            )}
          </span>
          <Button
            variant="outline"
            size="sm"
            className="h-7 text-xs shrink-0"
            onClick={() => setSidebarOpen((v) => !v)}
          >
            {sidebarOpen ? <PanelLeftClose className="h-3.5 w-3.5" /> : <PanelLeftOpen className="h-3.5 w-3.5" />}
            Stations ({network?.summary.total_points || 0})
          </Button>
        </div>
      </div>

      {error && (
        <Card className="border-red-500/40 bg-red-500/10">
          <CardContent className="p-4 text-sm text-red-400">{error}</CardContent>
        </Card>
      )}

      {loading || !network ? (
        <Skeleton className="h-[calc(100vh-11.5rem)] min-h-[640px] rounded-xl" />
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          {sidebarOpen && (
            <Card className="lg:col-span-3 flex flex-col h-[calc(100vh-11.5rem)] min-h-[640px]">
              <div className="p-3 border-b border-border/80 space-y-2.5">
                <div className="relative">
                  <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
                  <Input
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="Search station or river..."
                    className="h-8 pl-8 text-xs"
                  />
                </div>

                <div className="grid grid-cols-4 gap-1 rounded-lg bg-secondary/70 p-0.5 text-[10px]">
                  {(
                    [
                      { id: "all", label: `All (${network.summary.total_points})` },
                      { id: "flooded", label: "Flood" },
                      { id: "storage", label: `Dams (${network.summary.storage_total})` },
                      { id: "pass_through", label: `Flow (${network.summary.pass_through_total})` },
                    ] as const
                  ).map((f) => (
                    <button
                      key={f.id}
                      onClick={() => setPointFilter(f.id)}
                      className={cn(
                        "rounded-md py-1 font-medium transition-colors truncate px-1",
                        pointFilter === f.id
                          ? "bg-card text-foreground shadow-sm"
                          : "text-muted-foreground hover:text-foreground"
                      )}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="flex-1 overflow-y-auto divide-y divide-border/60">
                {filteredStations.length === 0 ? (
                  <div className="p-4 text-center text-xs text-muted-foreground">
                    No stations match this filter{isLive ? " right now" : ` on ${selectedDate}`}.
                  </div>
                ) : (
                  filteredStations.map((st) => {
                    const sn = snapMap.get(st.id);
                    const tr = sn?.trend === "up" ? "▲" : sn?.trend === "down" ? "▼" : sn?.trend === "right" ? "▬" : "";
                    return (
                      <button
                        key={st.id}
                        onClick={() => selectStation(selectedStation?.id === st.id ? null : st)}
                        className={cn(
                          "w-full text-left p-3 transition-colors hover:bg-secondary/50",
                          selectedStation?.id === st.id && "bg-sky-500/15 border-l-2 border-l-sky-400"
                        )}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <span className="text-xs font-semibold leading-snug flex items-center gap-1.5">
                            <span
                              className={cn(
                                "inline-block h-2.5 w-2.5 shrink-0",
                                st.category === "storage" ? "rotate-45" : "rounded-full"
                              )}
                              style={{ backgroundColor: sn?.flood_status_color || "#64748b" }}
                            />
                            <span>
                              <span className="font-mono text-muted-foreground mr-1">#{st.num}</span>
                              {st.name}
                            </span>
                          </span>
                          <span className="font-mono text-[11px] font-bold text-foreground shrink-0">
                            {sn?.map_badge_text || "—"} {tr}
                          </span>
                        </div>
                        <div className="mt-1 flex items-center justify-between gap-2 text-[10px]">
                          <span className="text-muted-foreground flex items-center gap-1 truncate">
                            {st.category === "storage" ? (
                              <Database className="h-2.5 w-2.5 text-sky-400 shrink-0" />
                            ) : (
                              <Navigation className="h-2.5 w-2.5 text-muted-foreground shrink-0" />
                            )}
                            <span className="truncate">
                              {st.river} · {sn?.flood_status || "No Data"}
                            </span>
                          </span>
                          <span className="font-mono flex items-center gap-1.5 shrink-0">
                            {sn?.weather.t2m_c != null && (
                              <span className="text-orange-400 flex items-center gap-0.5">
                                <Thermometer className="h-2.5 w-2.5" />
                                {Math.round(sn.weather.t2m_c)}°
                              </span>
                            )}
                            {sn?.weather.rain_mm != null && sn.weather.rain_mm > 0 ? (
                              <span className="text-sky-400 flex items-center gap-0.5">
                                <CloudRain className="h-2.5 w-2.5" />
                                {sn.weather.rain_mm.toFixed(1)}mm
                              </span>
                            ) : sn?.weather.rain_7d_mm != null && sn.weather.rain_7d_mm >= 1 ? (
                              <span className="text-blue-400">7d:{Math.round(sn.weather.rain_7d_mm)}mm</span>
                            ) : isLive && sn?.level_ft != null ? (
                              <span className="text-sky-400">{sn.level_ft.toFixed(0)}ft</span>
                            ) : null}
                          </span>
                        </div>
                      </button>
                    );
                  })
                )}
              </div>
            </Card>
          )}

          <div className={sidebarOpen ? "lg:col-span-9" : "lg:col-span-12"}>
            <FloodMap
              network={network}
              snapshot={activeSnapshot}
              selectedStationId={selectedStation?.id || null}
              onSelectStation={selectStation}
              heightClass="h-[calc(100vh-11.5rem)] min-h-[640px]"
            />
          </div>
        </div>
      )}
    </div>
  );
}
