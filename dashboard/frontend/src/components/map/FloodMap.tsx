import React, { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { Loader } from "@googlemaps/js-api-loader";
import {
  ArrowDownRight,
  ArrowRight,
  BarChart2,
  CloudRain,
  Compass,
  Crosshair,
  Database,
  Droplets,
  Layers,
  Maximize2,
  Minimize2,
  Navigation,
  Search,
  SlidersHorizontal,
  Thermometer,
  X,
} from "lucide-react";
import type {
  BasinNetworkResponse,
  BasinStation,
  HistoricalSnapshotResponse,
  HistoricalStationSnapshot,
  StationTraceResponse,
} from "@/types/api";
import { useAppContext } from "@/context/AppContext";
import { hydroApi } from "@/services/api";
import { cn, formatCoords } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";

type BaseMapType = "river" | "satellite" | "terrain" | "standard";

interface LayerVisibility {
  basin_area: boolean;
  river_flow: boolean;
  storage_points: boolean;
  pass_through_points: boolean;
  station_labels: boolean;
  weather_rain: boolean;
}

interface FloodMapProps {
  network: BasinNetworkResponse;
  snapshot?: HistoricalSnapshotResponse | null;
  selectedStationId?: string | null;
  onSelectStation?: (station: BasinStation | null) => void;
  onInspectStationHistory?: (station: BasinStation) => void;
  heightClass?: string;
  compact?: boolean;
}

const TILE_LAYERS: Record<BaseMapType, { url: string; attribution: string; maxZoom: number; isLight: boolean }> = {
  river: {
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}",
    attribution: "Powered by Esri, HERE, Garmin, FAO, NOAA, USGS",
    maxZoom: 18,
    isLight: true,
  },
  satellite: {
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    attribution: "Tiles &copy; Esri &mdash; Earthstar Geographics",
    maxZoom: 18,
    isLight: false,
  },
  terrain: {
    url: "https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png",
    attribution: "Map data &copy; OpenStreetMap contributors, SRTM | OpenTopoMap",
    maxZoom: 17,
    isLight: true,
  },
  standard: {
    url: "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
    attribution: "&copy; OpenStreetMap contributors",
    maxZoom: 19,
    isLight: true,
  },
};

// Station & river-segment membership per Fly-To region so selecting a region focuses ONLY those points
const FLY_TO_REGION_STATIONS: Record<string, Set<string>> = {
  upper_indus: new Set(["tarbela", "nowshera", "kalabagh", "chashma", "taunsa"]),
  jhelum_chenab: new Set(["mangla", "rasul", "marala", "qadirabad", "trimmu", "panjnad"]),
  ravi_sutlej: new Set([
    "thein_ranjit_sagar",
    "balloki",
    "sidhnai",
    "pong",
    "gobind_sagar_bhakra",
    "sulemanki",
    "islam",
    "panjnad",
  ]),
  lower_indus: new Set(["panjnad", "guddu", "sukkur", "kotri"]),
  india_dams: new Set(["thein_ranjit_sagar", "pong", "gobind_sagar_bhakra"]),
};

const FLY_TO_REGION_SEGMENTS: Record<string, Set<string>> = {
  upper_indus: new Set(["tarbela__kalabagh", "nowshera__kalabagh", "kalabagh__chashma", "chashma__taunsa"]),
  jhelum_chenab: new Set([
    "mangla__rasul",
    "rasul__trimmu",
    "marala__qadirabad",
    "qadirabad__trimmu",
    "trimmu__panjnad",
  ]),
  ravi_sutlej: new Set([
    "thein_ranjit_sagar__balloki",
    "balloki__sidhnai",
    "sidhnai__panjnad",
    "gobind_sagar_bhakra__sulemanki",
    "pong__sulemanki",
    "sulemanki__islam",
    "islam__panjnad",
  ]),
  lower_indus: new Set(["panjnad__guddu", "guddu__sukkur", "sukkur__kotri"]),
  india_dams: new Set([]),
};

// Distinct semantic color dots for Fly-To region pills so every region stands out clearly
const FLY_TO_META: Record<string, { dot: string; activeBg: string }> = {
  basin: { dot: "bg-sky-500", activeBg: "bg-sky-600 text-white border-sky-700 shadow-sm" },
  upper_indus: { dot: "bg-cyan-500", activeBg: "bg-cyan-600 text-white border-cyan-700 shadow-sm" },
  jhelum_chenab: { dot: "bg-teal-500", activeBg: "bg-teal-600 text-white border-teal-700 shadow-sm" },
  ravi_sutlej: { dot: "bg-amber-500", activeBg: "bg-amber-600 text-white border-amber-700 shadow-sm" },
  lower_indus: { dot: "bg-indigo-500", activeBg: "bg-indigo-600 text-white border-indigo-700 shadow-sm" },
  india_dams: { dot: "bg-violet-500", activeBg: "bg-violet-600 text-white border-violet-700 shadow-sm" },
};

// High-contrast label value pill colors matching official PMD/FFD severity tiers
function getStatusBadgeStyle(statusKey: string, isLight: boolean): { bg: string; fg: string } {
  if (isLight) {
    switch (statusKey) {
      case "Normal":
        return { bg: "#dcfce7", fg: "#166534" };
      case "Low Flood":
        return { bg: "#dbeafe", fg: "#1e40af" };
      case "Medium Flood":
        return { bg: "#fef3c7", fg: "#92400e" };
      case "High Flood":
        return { bg: "#ffedd5", fg: "#9a3412" };
      case "Very High Flood":
        return { bg: "#fee2e2", fg: "#991b1b" };
      case "Exceptionally High":
        return { bg: "#991b1b", fg: "#ffffff" };
      case "Level Only (CWC)":
        return { bg: "#ede9fe", fg: "#5b21b6" };
      default:
        return { bg: "#f1f5f9", fg: "#475569" };
    }
  }
  switch (statusKey) {
    case "Normal":
      return { bg: "rgba(22,163,74,0.28)", fg: "#86efac" };
    case "Low Flood":
      return { bg: "rgba(37,99,235,0.32)", fg: "#93c5fd" };
    case "Medium Flood":
      return { bg: "rgba(234,179,8,0.28)", fg: "#fde047" };
    case "High Flood":
      return { bg: "rgba(249,115,22,0.30)", fg: "#fdba74" };
    case "Very High Flood":
      return { bg: "rgba(239,68,68,0.32)", fg: "#fca5a5" };
    case "Exceptionally High":
      return { bg: "#991b1b", fg: "#ffffff" };
    case "Level Only (CWC)":
      return { bg: "rgba(124,58,237,0.34)", fg: "#ddd6fe" };
    default:
      return { bg: "rgba(100,116,139,0.28)", fg: "#cbd5e1" };
  }
}

// Tuned per-station callout placement across all 21 stations so ZERO labels overlap at zoom 6+
const LABEL_PLACEMENT: Record<string, { dir: L.Direction; offset: [number, number] }> = {
  tarbela: { dir: "top", offset: [0, -13] },
  nowshera: { dir: "left", offset: [-12, -3] },
  kalabagh: { dir: "left", offset: [-12, -2] },
  chashma: { dir: "left", offset: [-12, 4] },
  taunsa: { dir: "left", offset: [-12, 0] },
  guddu: { dir: "right", offset: [12, 2] },
  sukkur: { dir: "right", offset: [12, 2] },
  kotri: { dir: "right", offset: [12, 0] },
  mangla: { dir: "top", offset: [8, -12] },
  rasul: { dir: "left", offset: [-11, 4] },
  marala: { dir: "top", offset: [6, -12] },
  qadirabad: { dir: "bottom", offset: [0, 12] },
  trimmu: { dir: "left", offset: [-11, -4] },
  panjnad: { dir: "left", offset: [-11, 0] },
  balloki: { dir: "left", offset: [-11, -2] },
  sidhnai: { dir: "bottom", offset: [0, 11] },
  sulemanki: { dir: "right", offset: [11, 4] },
  islam: { dir: "right", offset: [11, 4] },
  thein_ranjit_sagar: { dir: "right", offset: [12, -4] },
  pong: { dir: "right", offset: [12, 0] },
  gobind_sagar_bhakra: { dir: "right", offset: [12, 4] },
};

function formatCompactBadge(snap: HistoricalStationSnapshot | undefined, zoom: number): string {
  if (!snap || snap.map_badge_text === "—") return "";
  if (snap.map_badge_text === "No record") return "No record";
  if (zoom >= 7 || snap.country === "India") return snap.map_badge_text;
  if (snap.peak_cusecs != null) {
    const q = snap.peak_cusecs;
    if (q >= 1_000_000) return `${(q / 1_000_000).toFixed(2)}M`;
    if (q >= 10_000) return `${Math.round(q / 1_000)}k`;
    if (q >= 1_000) return `${(q / 1_000).toFixed(1)}k`;
    return String(Math.round(q));
  }
  return snap.map_badge_text;
}

function computeArrowMarker(
  coordsLonLat: Array<[number, number]>,
  color: string,
  size = 12
): { lat: number; lon: number; angleDeg: number; color: string; size: number } | null {
  if (coordsLonLat.length < 2) return null;
  const midIdx = Math.floor((coordsLonLat.length - 1) / 2);
  const [lon1, lat1] = coordsLonLat[midIdx];
  const [lon2, lat2] = coordsLonLat[Math.min(midIdx + 1, coordsLonLat.length - 1)];
  const lat = (lat1 + lat2) / 2;
  const lon = (lon1 + lon2) / 2;
  const dx = (lon2 - lon1) * Math.cos((lat * Math.PI) / 180);
  const dy = -(lat2 - lat1);
  const angleDeg = (Math.atan2(dy, dx) * 180) / Math.PI;
  return { lat, lon, angleDeg, color, size };
}

function trendGlyph(trend?: "up" | "down" | "right" | null): string {
  if (trend === "up") return "▲";
  if (trend === "down") return "▼";
  if (trend === "right") return "▬";
  return "";
}

function createStationIcon(
  station: BasinStation,
  snap: HistoricalStationSnapshot | undefined,
  roleState: "selected" | "downstream" | "upstream" | "dimmed" | "inactive" | "normal"
): L.DivIcon {
  const isStorage = station.category === "storage";
  const statusColor =
    roleState === "inactive"
      ? "#94a3b8"
      : snap
      ? snap.flood_status_color
      : isStorage
      ? "#7c3aed"
      : "#16a34a";
  const hasDischargeNext24h =
    roleState !== "inactive" &&
    snap &&
    snap.next_24h_status !== "No Data" &&
    snap.next_24h_status !== "Level Only (CWC)";
  const next24hColor = hasDischargeNext24h ? snap.next_24h_color : "#ffffff";

  let outerRing = `0 0 0 2.5px ${next24hColor}, 0 2px 6px rgba(15,23,42,0.35)`;
  let scale = 1;
  let opacity = 1;

  if (roleState === "selected") {
    outerRing = `0 0 0 3px #ffffff, 0 0 0 6px #0ea5e9, 0 0 16px rgba(14,165,233,0.75)`;
    scale = 1.22;
  } else if (roleState === "downstream") {
    outerRing = `0 0 0 3px #fecaca, 0 0 10px rgba(239,68,68,0.6)`;
    scale = 1.1;
  } else if (roleState === "upstream") {
    outerRing = `0 0 0 3px #fde68a, 0 0 8px rgba(245,158,11,0.5)`;
  } else if (roleState === "dimmed") {
    opacity = 0.25;
  } else if (roleState === "inactive") {
    outerRing = `0 0 0 1px rgba(255,255,255,0.5)`;
    scale = 0.65;
    opacity = 0.14;
  }

  const size = isStorage ? 19 : 16;
  const radius = isStorage ? "3px" : "9999px";
  const transform = isStorage ? `rotate(45deg) scale(${scale})` : `scale(${scale})`;

  return L.divIcon({
    className: "custom-basin-marker",
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
    html: `<div style="
      width:${size}px;height:${size}px;
      background:${statusColor};
      border:2px solid #ffffff;
      border-radius:${radius};
      transform:${transform};
      box-shadow:${outerRing};
      opacity:${opacity};
      transition:transform 150ms ease, opacity 150ms ease;
    "></div>`,
  });
}

export function FloodMap({
  network,
  snapshot = null,
  selectedStationId = null,
  onSelectStation,
  onInspectStationHistory,
  heightClass = "h-[560px]",
  compact = false,
}: FloodMapProps) {
  const navigate = useNavigate();
  const { effectiveGoogleMapsKey } = useAppContext();

  const wrapperRef = useRef<HTMLDivElement>(null);
  const mapContainerRef = useRef<HTMLDivElement>(null);

  const leafletMapRef = useRef<L.Map | null>(null);
  const leafletTileRef = useRef<L.TileLayer | null>(null);
  const leafletOverlayGroupRef = useRef<L.LayerGroup | null>(null);
  const initialFitDoneRef = useRef<boolean>(false);

  const googleMapRef = useRef<google.maps.Map | null>(null);
  const googleDataLayerRef = useRef<google.maps.Data | null>(null);
  const googleMarkersRef = useRef<google.maps.Marker[]>([]);
  const googlePolylinesRef = useRef<google.maps.Polyline[]>([]);

  const [engine, setEngine] = useState<"google" | "leaflet">(
    effectiveGoogleMapsKey ? "google" : "leaflet"
  );
  const [googleFailed, setGoogleFailed] = useState(false);

  const [baseMap, setBaseMap] = useState<BaseMapType>("river");
  const [showControlsPanel, setShowControlsPanel] = useState(false);
  const [showLegend, setShowLegend] = useState(!compact);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchError, setSearchError] = useState<string | null>(null);
  const [cursorCoords, setCursorCoords] = useState<{ lat: number; lon: number } | null>(null);
  const [activeStation, setActiveStation] = useState<BasinStation | null>(null);
  const [stationTrace, setStationTrace] = useState<StationTraceResponse | null>(null);
  const [activeFlyTo, setActiveFlyTo] = useState<string>("basin");
  const [mapZoom, setMapZoom] = useState<number>(6);

  const [layers, setLayers] = useState<LayerVisibility>({
    basin_area: false,
    river_flow: true,
    storage_points: true,
    pass_through_points: true,
    station_labels: true,
    weather_rain: false,
  });

  const stationById = useMemo(() => {
    const map = new Map<string, BasinStation>();
    for (const s of network.stations) map.set(s.id, s);
    return map;
  }, [network]);

  const snapByStationId = useMemo(() => {
    const map = new Map<string, HistoricalStationSnapshot>();
    for (const st of snapshot?.stations || []) map.set(st.id, st);
    return map;
  }, [snapshot]);

  useEffect(() => {
    if (!selectedStationId) {
      setActiveStation(null);
      setStationTrace(null);
      return;
    }
    const st = stationById.get(selectedStationId) || null;
    if (st) {
      setActiveFlyTo((prev) => {
        if (prev === "basin") return prev;
        const allowed = FLY_TO_REGION_STATIONS[prev];
        return allowed && allowed.has(st.id) ? prev : "basin";
      });
      setActiveStation(st);
      hydroApi
        .getStationTrace(st.id)
        .then(setStationTrace)
        .catch(() => setStationTrace(null));
      if (engine === "leaflet" && leafletMapRef.current) {
        const curZoom = leafletMapRef.current.getZoom();
        leafletMapRef.current.flyTo([st.lat, st.lon], Math.max(curZoom, 7.25), {
          animate: true,
          duration: 0.55,
        });
      }
    }
  }, [selectedStationId, stationById, engine]);

  const handleSelectStation = (station: BasinStation | null) => {
    setActiveStation(station);
    onSelectStation?.(station);
    if (!station) {
      setStationTrace(null);
      return;
    }
    hydroApi
      .getStationTrace(station.id)
      .then(setStationTrace)
      .catch(() => setStationTrace(null));
  };

  useEffect(() => {
    if (effectiveGoogleMapsKey && !googleFailed) setEngine("google");
    else setEngine("leaflet");
  }, [effectiveGoogleMapsKey, googleFailed]);

  const syncLeafletSize = () => {
    const map = leafletMapRef.current;
    if (!map) return;
    map.invalidateSize({ animate: false, pan: false });
  };

  useEffect(() => {
    const onFs = () => {
      const fs = Boolean(document.fullscreenElement);
      setIsFullscreen(fs);
      window.requestAnimationFrame(syncLeafletSize);
      window.setTimeout(syncLeafletSize, 120);
      window.setTimeout(syncLeafletSize, 320);
    };
    document.addEventListener("fullscreenchange", onFs);
    return () => document.removeEventListener("fullscreenchange", onFs);
  }, []);

  useEffect(() => {
    const el = mapContainerRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(() => {
      window.requestAnimationFrame(syncLeafletSize);
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [engine]);

  const toggleFullscreen = async () => {
    if (!wrapperRef.current) return;
    if (!document.fullscreenElement) await wrapperRef.current.requestFullscreen?.();
    else await document.exitFullscreen?.();
  };

  const fitBoundsBox = (
    box: [number, number, number, number],
    maxZoom = 8.5,
    animate = true,
    isSubRegion = false
  ) => {
    const [minLon, minLat, maxLon, maxLat] = box;
    if (engine === "leaflet" && leafletMapRef.current) {
      leafletMapRef.current.invalidateSize({ animate: false, pan: false });
      const opts: L.FitBoundsOptions = {
        paddingTopLeft: isSubRegion ? [28, 120] : [20, 42],
        paddingBottomRight: isSubRegion ? [28, 36] : [20, 26],
        maxZoom,
        animate,
      };
      if (animate) {
        leafletMapRef.current.flyToBounds(
          [
            [minLat, minLon],
            [maxLat, maxLon],
          ],
          { ...opts, duration: 0.55 }
        );
      } else {
        leafletMapRef.current.fitBounds(
          [
            [minLat, minLon],
            [maxLat, maxLon],
          ],
          opts
        );
      }
    } else if (engine === "google" && googleMapRef.current) {
      const gb = new google.maps.LatLngBounds(
        { lat: minLat, lng: minLon },
        { lat: maxLat, lng: maxLon }
      );
      googleMapRef.current.fitBounds(gb, 36);
    }
  };

  const flyToPoint = (lat: number, lon: number, zoom = 8) => {
    if (engine === "leaflet" && leafletMapRef.current) {
      leafletMapRef.current.flyTo([lat, lon], zoom, { animate: true, duration: 0.55 });
    } else if (engine === "google" && googleMapRef.current) {
      googleMapRef.current.setCenter({ lat, lng: lon });
      googleMapRef.current.setZoom(zoom);
    }
  };

  const fitAllRegions = (animate = true) => {
    setActiveFlyTo("basin");
    fitBoundsBox(network.bounds, 6.75, animate);
  };

  // Initialize Leaflet with fractional zoomSnap (0.25) so the 21-station Indus Basin fills the viewport crisply on open
  useEffect(() => {
    if (engine !== "leaflet" || !mapContainerRef.current) return;
    googleMapRef.current = null;
    initialFitDoneRef.current = false;

    const map = L.map(mapContainerRef.current, {
      center: [30.15, 72.35],
      zoom: 6.25,
      minZoom: 5.75,
      zoomSnap: 0.25,
      zoomDelta: 0.5,
      wheelPxPerZoomLevel: 100,
      zoomControl: false,
      worldCopyJump: true,
      renderer: L.svg({ padding: 2.0 }),
    });

    L.control.zoom({ position: "bottomright" }).addTo(map);
    const tileSpec = TILE_LAYERS[baseMap];
    leafletTileRef.current = L.tileLayer(tileSpec.url, {
      attribution: tileSpec.attribution,
      maxZoom: tileSpec.maxZoom,
    }).addTo(map);

    leafletOverlayGroupRef.current = L.layerGroup().addTo(map);
    map.on("mousemove", (e: L.LeafletMouseEvent) => {
      setCursorCoords({ lat: e.latlng.lat, lon: e.latlng.lng });
    });
    map.on("zoomend", () => {
      setMapZoom(map.getZoom());
    });

    leafletMapRef.current = map;
    const t1 = window.setTimeout(() => map.invalidateSize({ animate: false }), 120);
    const t2 = window.setTimeout(() => map.invalidateSize({ animate: false }), 350);

    return () => {
      window.clearTimeout(t1);
      window.clearTimeout(t2);
      map.remove();
      leafletMapRef.current = null;
      leafletTileRef.current = null;
      leafletOverlayGroupRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [engine]);

  useEffect(() => {
    if (engine !== "leaflet" || !leafletMapRef.current) return;
    if (leafletTileRef.current) leafletMapRef.current.removeLayer(leafletTileRef.current);
    const spec = TILE_LAYERS[baseMap];
    leafletTileRef.current = L.tileLayer(spec.url, {
      attribution: spec.attribution,
      maxZoom: spec.maxZoom,
    }).addTo(leafletMapRef.current);
    leafletTileRef.current.bringToBack();
  }, [baseMap, engine]);

  useEffect(() => {
    if (engine !== "leaflet" || !leafletMapRef.current || !leafletOverlayGroupRef.current) return;
    const group = leafletOverlayGroupRef.current;
    group.clearLayers();

    const hasTrace = Boolean(activeStation && stationTrace);
    const upSegs = new Set(stationTrace?.upstream_segment_ids || []);
    const dnSegs = new Set(stationTrace?.downstream_segment_ids || []);
    const upIds = new Set(stationTrace?.upstream_ids || []);
    const dnIds = new Set(stationTrace?.downstream_ids || []);
    const regionStationSet = activeFlyTo !== "basin" ? FLY_TO_REGION_STATIONS[activeFlyTo] || null : null;
    const regionSegSet = activeFlyTo !== "basin" ? FLY_TO_REGION_SEGMENTS[activeFlyTo] || null : null;

    if (layers.basin_area && network.basin_area_geojson) {
      L.geoJSON(network.basin_area_geojson as any, {
        style: () => ({
          color: "#0284c7",
          fillColor: "#0ea5e9",
          weight: 1.5,
          dashArray: "6 5",
          fillOpacity: 0.05,
        }),
        interactive: false,
      }).addTo(group);
    }

    if (snapshot && layers.weather_rain) {
      for (const snapSt of snapshot.stations) {
        if (regionStationSet && !regionStationSet.has(snapSt.id)) continue;
        const rainToday = snapSt.weather.rain_mm ?? 0;
        const rain7d = snapSt.weather.rain_7d_mm ?? 0;
        if (rainToday >= 0.5) {
          const radiusMeters = Math.min(68000, 14000 + Math.sqrt(rainToday) * 6800);
          const fillOpacity = Math.min(0.42, 0.14 + rainToday / 120);
          L.circle([snapSt.lat, snapSt.lon], {
            radius: radiusMeters,
            color: "#0284c7",
            weight: 1.2,
            fillColor: rainToday >= 35 ? "#1d4ed8" : "#0ea5e9",
            fillOpacity,
            interactive: false,
          }).addTo(group);
        } else if (rain7d >= 2.0) {
          const radiusMeters = Math.min(58000, 12000 + Math.sqrt(rain7d) * 4200);
          const fillOpacity = Math.min(0.28, 0.08 + rain7d / 200);
          L.circle([snapSt.lat, snapSt.lon], {
            radius: radiusMeters,
            color: "#38bdf8",
            weight: 1,
            dashArray: "4 4",
            fillColor: "#38bdf8",
            fillOpacity,
            interactive: false,
          }).addTo(group);
        }
      }
    }

    if (layers.river_flow) {
      for (const seg of network.segments) {
        const latLngs: L.LatLngExpression[] = seg.coordinates.map(([lon, lat]) => [lat, lon]);
        const isDn = hasTrace && dnSegs.has(seg.id);
        const isUp = hasTrace && upSegs.has(seg.id);
        const outOfRegion = Boolean(regionSegSet && !regionSegSet.has(seg.id) && !isDn && !isUp);
        const dimmed = outOfRegion || (hasTrace && !isDn && !isUp);

        const segSnap = snapshot?.segment_statuses?.[seg.id];
        const statusColor = segSnap ? segSnap.color : seg.color;
        const baseColor = outOfRegion ? "#94a3b8" : isDn ? "#ef4444" : isUp ? "#f59e0b" : statusColor;
        const isFloodSeg = !outOfRegion && segSnap && segSnap.status !== "Normal" && segSnap.status !== "No Data";
        const baseWeight = outOfRegion ? 1.5 : isDn ? 5 : isUp ? 4.5 : isFloodSeg ? 3.8 : 2.8;
        const baseOpacity = outOfRegion ? 0.1 : dimmed ? 0.16 : 0.92;

        if (!dimmed) {
          L.polyline(latLngs, {
            color: "#ffffff",
            weight: baseWeight + 2.2,
            opacity: 0.55,
            lineCap: "round",
            lineJoin: "round",
            interactive: false,
          }).addTo(group);
        }

        const segPoly = L.polyline(latLngs, {
          color: baseColor,
          weight: baseWeight,
          opacity: baseOpacity,
          lineCap: "round",
          lineJoin: "round",
          interactive: !outOfRegion,
        });
        if (!outOfRegion) {
          segPoly.bindTooltip(
            `<div style="font-weight:700">${seg.river} River · ${segSnap?.status || "Flow"}</div>
             <div style="font-size:11px">${seg.from_name} → ${seg.to_name}</div>`,
            { sticky: true }
          );
        }
        segPoly.addTo(group);

        if (isDn || isUp) {
          L.polyline(latLngs, {
            color: isDn ? "#fef08a" : "#fffbeb",
            weight: 2.2,
            opacity: 0.95,
            dashArray: "7 12",
            className: isDn ? "river-flow-trace-downstream" : "river-flow-trace-upstream",
            interactive: false,
          }).addTo(group);
        }

        if (!dimmed) {
          const arrow = computeArrowMarker(
            seg.coordinates,
            isDn ? "#ef4444" : isUp ? "#f59e0b" : baseColor,
            isDn || isUp ? 15 : 11
          );
          if (arrow) {
            L.marker([arrow.lat, arrow.lon], {
              interactive: false,
              icon: L.divIcon({
                className: "river-arrow-icon",
                iconSize: [arrow.size, arrow.size],
                iconAnchor: [arrow.size / 2, arrow.size / 2],
                html: `<div style="transform:rotate(${arrow.angleDeg}deg);display:flex;align-items:center;justify-content:center;width:${arrow.size}px;height:${arrow.size}px;">
                  <svg width="${arrow.size}" height="${arrow.size}" viewBox="0 0 16 16" fill="${arrow.color}">
                    <path d="M2 2 L14 8 L2 14 L5.5 8 Z" stroke="#ffffff" stroke-width="1.4"/>
                  </svg>
                </div>`,
              }),
            }).addTo(group);
          }
        }
      }
    }

    for (const st of network.stations) {
      if (st.category === "storage" && !layers.storage_points) continue;
      if (st.category === "pass_through" && !layers.pass_through_points) continue;

      const snapSt = snapByStationId.get(st.id);
      const outOfRegion = Boolean(regionStationSet && !regionStationSet.has(st.id));
      let roleState: "selected" | "downstream" | "upstream" | "dimmed" | "inactive" | "normal" = "normal";
      if (activeStation?.id === st.id) roleState = "selected";
      else if (hasTrace && dnIds.has(st.id)) roleState = "downstream";
      else if (hasTrace && upIds.has(st.id)) roleState = "upstream";
      else if (outOfRegion) roleState = "inactive";
      else if (hasTrace) roleState = "dimmed";

      const marker = L.marker([st.lat, st.lon], {
        icon: createStationIcon(st, snapSt, roleState),
        zIndexOffset:
          roleState === "inactive"
            ? 10
            : roleState === "selected"
            ? 800
            : st.category === "storage"
            ? 450
            : 250,
      });

      const shortName = st.name.replace("Gobind Sagar-", "").replace("Thein-", "");
      const placement = LABEL_PLACEMENT[st.id] || { dir: "right", offset: [11, 0] };

      if (layers.station_labels && roleState !== "dimmed" && roleState !== "inactive") {
        const isLightNow = TILE_LAYERS[baseMap].isLight;
        const badgeStr = formatCompactBadge(snapSt, mapZoom);
        const trGlyph = snapshot?.mode === "live" && snapSt?.trend ? ` ${trendGlyph(snapSt.trend)}` : "";
        const statusKey = snapSt?.flood_status || (st.country === "India" ? "Level Only (CWC)" : "Normal");
        const pillColors = getStatusBadgeStyle(statusKey, isLightNow);
        const dotColor = snapSt?.flood_status_color || (st.category === "storage" ? "#7c3aed" : "#16a34a");
        const dotCls = st.category === "storage" ? "basin-label-dot basin-label-dot--dam" : "basin-label-dot";

        const valPart = badgeStr
          ? `<span class="basin-label-val" style="background:${pillColors.bg};color:${pillColors.fg}">${badgeStr}${badgeStr === "No record" ? "" : trGlyph}</span>`
          : "";

        const weatherPart =
          layers.weather_rain && snapSt
            ? (() => {
                const parts: string[] = [];
                if (snapSt.weather.t2m_c != null) {
                  parts.push(
                    `<span style="color:${isLightNow ? "#c2410c" : "#fb923c"};font-weight:700">${Math.round(
                      snapSt.weather.t2m_c
                    )}°C</span>`
                  );
                }
                if (snapSt.weather.rain_mm != null && snapSt.weather.rain_mm >= 0.5) {
                  parts.push(
                    `<span style="color:${isLightNow ? "#0369a1" : "#38bdf8"};font-weight:700">${snapSt.weather.rain_mm.toFixed(
                      1
                    )}mm</span>`
                  );
                } else if (snapSt.weather.rain_7d_mm != null && snapSt.weather.rain_7d_mm >= 2) {
                  parts.push(
                    `<span style="color:${isLightNow ? "#0369a1" : "#38bdf8"};font-weight:700">${Math.round(
                      snapSt.weather.rain_7d_mm
                    )}mm/7d</span>`
                  );
                }
                return parts.length ? `<span>${parts.join(" ")}</span>` : "";
              })()
            : "";

        marker.bindTooltip(
          `<span class="basin-station-label-inner"><span class="${dotCls}" style="background:${dotColor}"></span><span>${shortName}</span>${valPart}${weatherPart}</span>`,
          {
            permanent: true,
            direction: placement.dir,
            offset: placement.offset,
            className: "basin-station-label",
          }
        );
      } else {
        marker.bindTooltip(
          `<div style="font-weight:700">${st.name} (${st.river})</div>
           <div style="font-size:11px">${snapSt ? `${snapSt.flood_status} · ${snapSt.map_badge_text}` : st.short_role}</div>`,
          { direction: "top", offset: [0, -10] }
        );
      }

      marker.on("click", () => {
        if (roleState === "inactive") setActiveFlyTo("basin");
        handleSelectStation(st);
      });
      marker.addTo(group);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [engine, network, snapshot, layers, activeStation?.id, stationTrace, mapZoom, baseMap, activeFlyTo]);

  // Optional Google Maps engine when VITE_GOOGLE_MAPS_API_KEY is configured
  useEffect(() => {
    if (engine !== "google" || !effectiveGoogleMapsKey || !mapContainerRef.current) return;
    let cancelled = false;

    const loader = new Loader({ apiKey: effectiveGoogleMapsKey, version: "weekly", libraries: ["places"] });
    loader
      .load()
      .then(() => {
        if (cancelled || !mapContainerRef.current) return;
        const mapTypeId =
          baseMap === "satellite"
            ? google.maps.MapTypeId.HYBRID
            : baseMap === "terrain" || baseMap === "river"
            ? google.maps.MapTypeId.TERRAIN
            : google.maps.MapTypeId.ROADMAP;

        const gmap = new google.maps.Map(mapContainerRef.current, {
          center: { lat: 30.1, lng: 72.1 },
          zoom: 6,
          mapTypeId,
          mapTypeControl: false,
          fullscreenControl: false,
          streetViewControl: false,
          zoomControl: true,
        });
        gmap.addListener("mousemove", (e: google.maps.MapMouseEvent) => {
          if (e.latLng) setCursorCoords({ lat: e.latLng.lat(), lon: e.latLng.lng() });
        });
        googleMapRef.current = gmap;
        googleDataLayerRef.current = new google.maps.Data({ map: gmap });
      })
      .catch(() => {
        if (!cancelled) {
          setGoogleFailed(true);
          setEngine("leaflet");
        }
      });

    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [engine, effectiveGoogleMapsKey]);

  useEffect(() => {
    if (engine !== "google" || !googleMapRef.current) return;
    const mapTypeId =
      baseMap === "satellite"
        ? google.maps.MapTypeId.HYBRID
        : baseMap === "terrain" || baseMap === "river"
        ? google.maps.MapTypeId.TERRAIN
        : google.maps.MapTypeId.ROADMAP;
    googleMapRef.current.setMapTypeId(mapTypeId);
  }, [baseMap, engine]);

  useEffect(() => {
    if (engine !== "google" || !googleMapRef.current || !googleDataLayerRef.current) return;
    const gmap = googleMapRef.current;
    const dataLayer = googleDataLayerRef.current;

    dataLayer.forEach((f) => dataLayer.remove(f));
    googleMarkersRef.current.forEach((m) => m.setMap(null));
    googleMarkersRef.current = [];
    googlePolylinesRef.current.forEach((p) => p.setMap(null));
    googlePolylinesRef.current = [];

    if (layers.basin_area) {
      dataLayer.addGeoJson(network.basin_area_geojson);
      dataLayer.setStyle(() => ({ strokeColor: "#0284c7", strokeWeight: 1.5, fillColor: "#0ea5e9", fillOpacity: 0.06 }));
    }

    const regionStationSet = activeFlyTo !== "basin" ? FLY_TO_REGION_STATIONS[activeFlyTo] || null : null;
    const regionSegSet = activeFlyTo !== "basin" ? FLY_TO_REGION_SEGMENTS[activeFlyTo] || null : null;

    if (layers.river_flow) {
      for (const seg of network.segments) {
        const outOfRegion = Boolean(regionSegSet && !regionSegSet.has(seg.id));
        const segSnap = snapshot?.segment_statuses?.[seg.id];
        const poly = new google.maps.Polyline({
          path: seg.coordinates.map(([lng, lat]) => ({ lat, lng })),
          map: gmap,
          strokeColor: outOfRegion ? "#94a3b8" : segSnap ? segSnap.color : seg.color,
          strokeWeight: outOfRegion ? 1.5 : 3.5,
          strokeOpacity: outOfRegion ? 0.12 : 0.9,
          icons: outOfRegion
            ? []
            : [{ icon: { path: google.maps.SymbolPath.FORWARD_CLOSED_ARROW, scale: 3, fillColor: "#fff", fillOpacity: 1 }, offset: "50%" }],
        });
        googlePolylinesRef.current.push(poly);
      }
    }

    for (const st of network.stations) {
      const outOfRegion = Boolean(regionStationSet && !regionStationSet.has(st.id));
      const snapSt = snapByStationId.get(st.id);
      const m = new google.maps.Marker({
        position: { lat: st.lat, lng: st.lon },
        map: gmap,
        opacity: outOfRegion ? 0.14 : 1,
        title: `${st.name} — ${snapSt?.flood_status || st.short_role} (${snapSt?.map_badge_text || ""})`,
        icon: {
          path: google.maps.SymbolPath.CIRCLE,
          scale: outOfRegion ? 4.5 : st.category === "storage" ? 9 : 7,
          fillColor: outOfRegion ? "#94a3b8" : snapSt ? snapSt.flood_status_color : "#16a34a",
          fillOpacity: 0.95,
          strokeColor: outOfRegion ? "#ffffff" : snapSt?.next_24h_color || "#ffffff",
          strokeWeight: outOfRegion ? 1 : 2.5,
        },
      });
      m.addListener("click", () => {
        if (outOfRegion) setActiveFlyTo("basin");
        handleSelectStation(st);
      });
      googleMarkersRef.current.push(m);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [engine, network, snapshot, layers, activeStation?.id, stationTrace, mapZoom, baseMap, activeFlyTo]);

  useEffect(() => {
    if (!initialFitDoneRef.current) {
      initialFitDoneRef.current = true;
      const t = window.setTimeout(() => fitAllRegions(false), 180);
      return () => window.clearTimeout(t);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [network.bounds, engine]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setSearchError(null);
    const q = searchQuery.trim();
    if (!q) return;

    const coordMatch = q.match(/^(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)$/);
    if (coordMatch) {
      const lat = parseFloat(coordMatch[1]);
      const lon = parseFloat(coordMatch[2]);
      if (lat >= -90 && lat <= 90 && lon >= -180 && lon <= 180) {
        flyToPoint(lat, lon, 10);
        return;
      }
    }

    const lower = q.toLowerCase();
    const matchedStation = network.stations.find(
      (s) =>
        s.name.toLowerCase().includes(lower) ||
        String(s.num) === lower ||
        s.river.toLowerCase().includes(lower)
    );
    if (matchedStation) {
      setActiveFlyTo("basin");
      handleSelectStation(matchedStation);
      flyToPoint(matchedStation.lat, matchedStation.lon, 8);
      return;
    }

    setSearchError(`No station matched "${q}". Try "Tarbela", "Nowshera", "Guddu", or "Bhakra".`);
  };

  const activeSnap = activeStation ? snapByStationId.get(activeStation.id) : undefined;
  const isLightTiles = TILE_LAYERS[baseMap].isLight;
  const ns = network.summary;

  return (
    <div
      ref={wrapperRef}
      style={isFullscreen ? { width: "100vw", height: "100vh" } : undefined}
      className={cn(
        "relative w-full overflow-hidden bg-background",
        isLightTiles && "ffd-light-map",
        isFullscreen ? "fixed inset-0 z-50 rounded-none border-0" : cn("rounded-xl border border-border/80", heightClass)
      )}
    >
      <div ref={mapContainerRef} className="absolute inset-0 h-full w-full z-0" />

      {/* Unified Non-Overlapping Top Map Overlay Bar */}
      <div className="pointer-events-none absolute top-3 left-3 right-3 z-[400] flex flex-col gap-2">
        {/* Row 1: Search (left) + Base Map & Utility Controls (right) — never overlaps */}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <form
            onSubmit={handleSearch}
            className="pointer-events-auto flex items-center gap-1 rounded-xl border border-slate-300/90 dark:border-slate-700 bg-white/95 dark:bg-slate-900/95 p-1 shadow-lg backdrop-blur-md max-w-full"
          >
            <Search className="ml-2 h-3.5 w-3.5 text-slate-500 dark:text-slate-400 shrink-0" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                if (searchError) setSearchError(null);
              }}
              placeholder="Find station (Tarbela, Guddu...)"
              className="w-36 sm:w-44 xl:w-52 min-w-0 bg-transparent px-1.5 py-0.5 text-xs text-slate-900 dark:text-slate-100 placeholder:text-slate-500 focus:outline-none"
            />
            <Button type="submit" size="sm" className="h-6 px-2.5 text-[11px] shrink-0">
              Go
            </Button>
          </form>

          <div className="pointer-events-auto flex flex-wrap items-center gap-1.5">
            <div className="flex items-center rounded-xl border border-slate-300/90 dark:border-slate-700 bg-white/95 dark:bg-slate-900/95 p-0.5 shadow-lg backdrop-blur-md">
              {(
                [
                  { id: "river", label: "River" },
                  { id: "satellite", label: "Satellite" },
                  { id: "terrain", label: "Terrain" },
                  { id: "standard", label: "Streets" },
                ] as Array<{ id: BaseMapType; label: string }>
              ).map((mode) => (
                <button
                  key={mode.id}
                  onClick={() => setBaseMap(mode.id)}
                  className={cn(
                    "rounded-lg px-2 py-1 text-[11px] font-semibold whitespace-nowrap transition-colors",
                    baseMap === mode.id
                      ? "bg-sky-600 text-white shadow-sm"
                      : "text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-950 dark:hover:text-white"
                  )}
                >
                  {mode.label}
                </button>
              ))}
            </div>

            {snapshot && (
              <Button
                variant="outline"
                size="sm"
                className={cn(
                  "h-8 px-2.5 text-[11px] rounded-xl border-slate-300/90 dark:border-slate-700 bg-white/95 dark:bg-slate-900/95 shadow-lg backdrop-blur-md",
                  layers.weather_rain && "border-sky-500 text-sky-600 dark:text-sky-400 bg-sky-50 dark:bg-sky-500/20"
                )}
                onClick={() => setLayers((prev) => ({ ...prev, weather_rain: !prev.weather_rain }))}
                title="Toggle temperature & rainfall weather overlay"
              >
                <CloudRain className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Weather</span>
              </Button>
            )}

            <Button
              variant="outline"
              size="icon"
              className="h-8 w-8 rounded-xl border-slate-300/90 dark:border-slate-700 bg-white/95 dark:bg-slate-900/95 shadow-lg backdrop-blur-md"
              onClick={() => {
                handleSelectStation(null);
                fitAllRegions(true);
              }}
              title="Fit full basin"
            >
              <Crosshair className="h-4 w-4" />
            </Button>

            <Button
              variant="outline"
              size="icon"
              className={cn(
                "h-8 w-8 rounded-xl border-slate-300/90 dark:border-slate-700 bg-white/95 dark:bg-slate-900/95 shadow-lg backdrop-blur-md",
                showControlsPanel && "border-sky-500 text-sky-600 dark:text-sky-400"
              )}
              onClick={() => setShowControlsPanel((v) => !v)}
              title="Map layers"
            >
              <Layers className="h-4 w-4" />
            </Button>

            <Button
              variant="outline"
              size="icon"
              className="h-8 w-8 rounded-xl border-slate-300/90 dark:border-slate-700 bg-white/95 dark:bg-slate-900/95 shadow-lg backdrop-blur-md"
              onClick={toggleFullscreen}
              title={isFullscreen ? "Exit fullscreen" : "Fullscreen"}
            >
              {isFullscreen ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}
            </Button>
          </div>
        </div>

        {/* Row 2: Single-line Scrollable Fly-To Region Pills (zero multi-row clutter) */}
        {network.fly_to_regions.length > 0 && (
          <div className="pointer-events-auto flex items-center gap-1 overflow-x-auto max-w-full w-fit rounded-xl border border-slate-300/90 dark:border-slate-700 bg-white/95 dark:bg-slate-900/95 p-1 shadow-lg backdrop-blur-md">
            {network.fly_to_regions.map((reg) => {
              const meta = FLY_TO_META[reg.id] || FLY_TO_META.basin;
              const isActive = activeFlyTo === reg.id;
              return (
                <button
                  key={reg.id}
                  onClick={() => {
                    if (isActive && reg.id !== "basin") {
                      handleSelectStation(null);
                      fitAllRegions(true);
                      return;
                    }
                    handleSelectStation(null);
                    setActiveFlyTo(reg.id);
                    fitBoundsBox(
                      reg.bounds,
                      reg.id === "basin" ? 6.75 : 8.25,
                      true,
                      reg.id !== "basin"
                    );
                  }}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[11px] font-semibold whitespace-nowrap shrink-0 transition-all",
                    isActive
                      ? meta.activeBg
                      : activeFlyTo !== "basin"
                      ? "border-transparent text-slate-500 dark:text-slate-400 opacity-65 hover:opacity-100 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-950 dark:hover:text-white"
                      : "border-transparent text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-950 dark:hover:text-white"
                  )}
                >
                  <span
                    className={cn(
                      "h-2 w-2 rounded-full shrink-0",
                      isActive ? "bg-white" : meta.dot
                    )}
                  />
                  {reg.label}
                </button>
              );
            })}
          </div>
        )}

        {searchError && (
          <div className="pointer-events-auto w-fit rounded-lg border border-red-500/40 bg-card/95 px-2.5 py-1.5 text-[11px] text-red-500 dark:text-red-400 shadow">
            {searchError}
          </div>
        )}

        {/* Collapsible Layer Controls Panel (anchored cleanly in flow on the right) */}
        {showControlsPanel && (
          <div className="pointer-events-auto self-end w-64 rounded-xl border border-slate-300/90 dark:border-slate-700 bg-white/95 dark:bg-slate-900/95 p-3.5 shadow-xl backdrop-blur-md text-xs space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="font-semibold flex items-center gap-1.5">
                <SlidersHorizontal className="h-3.5 w-3.5 text-sky-500" />
                Map Layers
              </span>
              <span className="rounded bg-secondary px-1.5 py-0.5 text-[10px] font-mono text-muted-foreground">
                {engine === "google" ? "Google Maps" : "Esri / OSM"}
              </span>
            </div>

            <div className="space-y-1.5">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-sky-600 dark:text-sky-400">
                {ns.total_points}-Point Basin &amp; Weather
              </div>
              {[
                { key: "river_flow" as const, label: `River Corridors (${ns.edges_count} edges)`, swatch: "bg-emerald-500" },
                { key: "storage_points" as const, label: `${ns.storage_total} Storage Reservoirs (◆)`, swatch: "bg-sky-500 rotate-45" },
                { key: "pass_through_points" as const, label: `${ns.pass_through_total} River Gauges (●)`, swatch: "rounded-full bg-emerald-500" },
                { key: "station_labels" as const, label: "Discharge / Level Labels", swatch: "bg-slate-600" },
                { key: "weather_rain" as const, label: "Weather & Rainfall Overlay", swatch: "rounded-full bg-sky-500/60 border border-sky-300" },
                { key: "basin_area" as const, label: "Basin Catchment Outline", swatch: "border border-dashed border-sky-400 bg-sky-500/15" },
              ].map((item) => (
                <label
                  key={item.key}
                  className="flex items-center justify-between gap-2 cursor-pointer py-0.5 hover:text-foreground text-muted-foreground"
                >
                  <span className="flex items-center gap-2">
                    <span className={cn("h-2.5 w-2.5 shrink-0", item.swatch)} />
                    <span>{item.label}</span>
                  </span>
                  <input
                    type="checkbox"
                    checked={layers[item.key]}
                    onChange={(e) => setLayers((prev) => ({ ...prev, [item.key]: e.target.checked }))}
                    className="accent-sky-500 h-3.5 w-3.5 rounded"
                  />
                </label>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* PMD/FFD Flood Status Legend */}
      {showLegend && !showControlsPanel && (
        <div className="hidden sm:block absolute bottom-12 right-12 z-[395] w-60 rounded-xl border border-border/80 bg-card/95 p-3 shadow-lg backdrop-blur text-[11px] space-y-2">
          <div className="flex items-center justify-between border-b border-border/70 pb-1.5">
            <span className="font-bold tracking-wider uppercase text-[10px] text-primary">
              PMD / FFD Flood Limits
            </span>
            <button
              onClick={() => setShowLegend(false)}
              className="text-muted-foreground hover:text-foreground"
              aria-label="Hide legend"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
          <div className="grid grid-cols-[1fr_auto_auto] items-center gap-x-2.5 gap-y-1 text-[10px]">
            <span className="font-semibold text-muted-foreground">DISCHARGE (18 PK)</span>
            <span className="font-semibold text-muted-foreground text-center">NOW</span>
            <span className="font-semibold text-muted-foreground text-center">+1D</span>
            {network.flood_status_legend.map((item) => (
              <React.Fragment key={item.key}>
                <span className="text-foreground font-medium">{item.label}</span>
                <span className="mx-auto h-2.5 w-2.5 rounded-full" style={{ backgroundColor: item.color }} />
                <span className="mx-auto h-2.5 w-2.5 rounded-full border-2" style={{ borderColor: item.color }} />
              </React.Fragment>
            ))}
          </div>
          <div className="border-t border-border/70 pt-1.5 space-y-1 text-[10px] text-muted-foreground">
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-foreground font-medium">
                <span className="inline-block h-2.5 w-2.5 rotate-45 bg-violet-600" />
                India CWC reservoirs ({ns.india_points})
              </span>
              <span className="font-mono text-[9.5px]">m (no cs)</span>
            </div>
            <div className="flex items-center justify-between pt-0.5">
              <span className="flex items-center gap-1">
                <span className="inline-block h-2 w-2 rotate-45 bg-sky-500" /> Reservoir ({ns.storage_total})
              </span>
              <span className="flex items-center gap-1">
                <span className="inline-block h-2 w-2 rounded-full bg-emerald-500" /> Gauge ({ns.pass_through_total})
              </span>
            </div>
          </div>
          {snapshot && (
            <div className="border-t border-border/70 pt-1.5 flex items-center justify-between gap-1 text-[10px] text-muted-foreground">
              {snapshot.mode === "live" ? (
                <span className="flex items-center gap-1.5 text-emerald-400 font-semibold truncate">
                  <span className="h-2 w-2 shrink-0 rounded-full bg-emerald-400 animate-pulse" />
                  PMD · {snapshot.updated_pkt || snapshot.date}
                </span>
              ) : (
                <>
                  <span>
                    Date: <span className="font-mono font-semibold text-foreground">{snapshot.date}</span>
                  </span>
                  <span className="text-[9px]">Ring = next day obs</span>
                </>
              )}
            </div>
          )}
        </div>
      )}

      {!showLegend && !showControlsPanel && (
        <button
          onClick={() => setShowLegend(true)}
          className="hidden sm:inline-flex items-center gap-1.5 absolute bottom-12 right-12 z-[395] rounded-lg border border-border bg-card/95 px-2.5 py-1 text-[11px] font-semibold shadow backdrop-blur hover:border-sky-400"
        >
          <span className="h-2 w-2 rounded-full bg-emerald-500" />
          Flood Legend
        </button>
      )}

      {/* Clicked Station Inspector Card */}
      {activeStation && (
        <div className="absolute bottom-10 left-3 z-[410] w-[345px] max-w-[calc(100%-1.5rem)] max-h-[calc(100%-6rem)] overflow-y-auto rounded-xl border border-border bg-card/95 p-4 shadow-2xl backdrop-blur space-y-3">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-1.5">
                <Badge variant={activeStation.category === "storage" ? "default" : "secondary"}>
                  {activeStation.category === "storage" ? (
                    <Database className="h-3 w-3" />
                  ) : (
                    <Navigation className="h-3 w-3" />
                  )}
                  {activeStation.category === "storage"
                    ? `Reservoir (${activeStation.country})`
                    : activeStation.short_role}
                </Badge>
                {activeSnap && (
                  <span
                    className="inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-bold text-white"
                    style={{ backgroundColor: activeSnap.flood_status_color }}
                  >
                    {activeSnap.weekly ? "CWC reservoir" : activeSnap.flood_status}
                  </span>
                )}
              </div>
              <h4 className="mt-1.5 text-sm font-bold leading-snug">
                {activeStation.name}{" "}
                <span className="font-normal text-xs text-muted-foreground">({activeStation.river})</span>
              </h4>
              <p className="text-[10px] font-mono text-muted-foreground">
                {formatCoords(activeStation.lat, activeStation.lon)} · {activeStation.source_agency}
              </p>
            </div>
            <button
              onClick={() => handleSelectStation(null)}
              className="rounded-md p-1 text-muted-foreground hover:bg-secondary hover:text-foreground"
              aria-label="Close station card"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          {activeSnap && (
            <div className="space-y-2 rounded-lg border border-border/70 bg-secondary/35 p-2.5 text-[11px]">
              <div className="flex items-center justify-between text-[10px] uppercase tracking-wider text-muted-foreground font-semibold">
                <span>
                  {snapshot?.mode !== "live" ? `Date: ${snapshot?.date}` : activeStation.country === "India" ? "CWC weekly bulletin" : "Live PMD FFD Reading"}
                </span>
                {activeSnap.obs_time && <span className="font-mono">{activeSnap.obs_time}</span>}
              </div>

              <div className="grid grid-cols-2 gap-2 font-mono">
                {activeStation.country === "Pakistan" && (
                  snapshot?.mode === "live" ? (
                    <>
                      {activeSnap.us_cusecs != null && (
                        <div>
                          <span className="text-muted-foreground font-sans block text-[10px]">Inflow</span>
                          <span className="font-bold">{activeSnap.us_cusecs.toLocaleString()} cs</span>
                        </div>
                      )}
                      <div>
                        <span className="text-muted-foreground font-sans block text-[10px]">
                          {activeSnap.flow_kind === "discharge" ? "Discharge" : "Outflow"}
                        </span>
                        <span className="font-bold text-foreground">
                          {activeSnap.flow_kind === "discharge" && activeSnap.peak_cusecs != null
                            ? `${activeSnap.peak_cusecs.toLocaleString()} cs`
                            : activeSnap.ds_cusecs != null ? `${activeSnap.ds_cusecs.toLocaleString()} cs` : "No record"}
                        </span>
                      </div>
                      <div>
                        <span className="text-muted-foreground font-sans block text-[10px]">Flow Trend</span>
                        <span className="font-bold text-foreground">
                          {activeSnap.trend_label
                            ? `${trendGlyph(activeSnap.trend)} ${activeSnap.trend_label}`
                            : "—"}
                        </span>
                      </div>
                    </>
                  ) : (
                    <>
                      <div>
                        <span className="text-muted-foreground font-sans block text-[10px]">Upstream (U/S)</span>
                        <span className="font-bold text-foreground">
                          {activeSnap.us_cusecs != null
                            ? `${activeSnap.us_cusecs.toLocaleString()} cs`
                            : activeStation.has_upstream
                            ? "—"
                            : "N/A (D/S only)"}
                        </span>
                      </div>
                      <div>
                        <span className="text-muted-foreground font-sans block text-[10px]">Downstream (D/S)</span>
                        <span className="font-bold text-foreground">
                          {activeSnap.ds_cusecs != null ? `${activeSnap.ds_cusecs.toLocaleString()} cs` : "No record"}
                        </span>
                      </div>
                    </>
                  )
                )}

                {activeStation.category === "storage" && (
                  <>
                    <div>
                      <span className="text-muted-foreground font-sans block text-[10px]">Reservoir Level</span>
                      <span className="font-bold text-sky-400">
                        {activeStation.country === "Pakistan"
                          ? activeSnap.level_ft != null
                            ? `${activeSnap.level_ft.toFixed(2)} ft`
                            : "—"
                          : activeSnap.level_m != null
                          ? `${activeSnap.level_m.toFixed(activeSnap.weekly ? 3 : 2)} m`
                          : "—"}
                      </span>
                    </div>
                    <div>
                      <span className="text-muted-foreground font-sans block text-[10px]">Max / FRL</span>
                      <span className="font-semibold text-foreground">
                        {activeStation.country === "Pakistan"
                          ? activeSnap.max_level_ft != null
                            ? `${activeSnap.max_level_ft.toFixed(0)} ft`
                            : "—"
                          : activeSnap.max_level_m != null
                          ? `${activeSnap.max_level_m.toFixed(2)} m`
                          : "—"}
                        {!activeSnap.weekly && activeSnap.fill_pct != null ? ` (${activeSnap.fill_pct}%)` : ""}
                      </span>
                    </div>
                  </>
                )}
                {activeSnap.weekly && (
                  <>
                    <div>
                      <span className="text-muted-foreground font-sans block text-[10px]">Live storage</span>
                      <strong>{activeSnap.storage_bcm != null ? `${activeSnap.storage_bcm.toFixed(3)} BCM` : "—"}</strong>
                    </div>
                    <div>
                      <span className="text-muted-foreground font-sans block text-[10px]">Capacity filled</span>
                      <strong>{activeSnap.fill_pct != null ? `${activeSnap.fill_pct.toFixed(1)}%` : "—"}</strong>
                    </div>
                  </>
                )}
              </div>

              {activeStation.flood_thresholds ? (
                <div className="border-t border-border/60 pt-2 space-y-1">
                  <div className="text-[9.5px] font-semibold uppercase tracking-wider text-muted-foreground">
                    Official PMD / FFD Limits (cusecs)
                  </div>
                  <div className="grid grid-cols-5 gap-1 text-center font-mono text-[9.5px]">
                    {[
                      { lbl: "Low", v: activeStation.flood_thresholds.low, cls: "text-blue-400" },
                      { lbl: "Med", v: activeStation.flood_thresholds.medium, cls: "text-yellow-400" },
                      { lbl: "High", v: activeStation.flood_thresholds.high, cls: "text-orange-400" },
                      { lbl: "V.Hi", v: activeStation.flood_thresholds.very_high, cls: "text-red-400" },
                      { lbl: "Ex.Hi", v: activeStation.flood_thresholds.exceptionally_high, cls: "text-red-600" },
                    ].map((t) => (
                      <div key={t.lbl} className="rounded bg-background/70 py-1 px-0.5">
                        <div className={cn("font-sans font-bold text-[9px]", t.cls)}>{t.lbl}</div>
                        <div className="font-semibold">{Math.round(t.v / 1000)}k</div>
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="border-t border-border/60 pt-1.5 text-[10px] text-muted-foreground">
                  {snapshot?.mode !== "live" ? "CWC historical water level" : activeSnap.weekly
                    ? `CWC via wrislib${activeSnap.stale ? " · Older reading" : ""}`
                    : snapshot.station_pages_loaded ? "No recent CWC reading" : "Checking CWC bulletins…"}
                  {activeSnap.level_margin_m != null && ` · ${Math.abs(activeSnap.level_margin_m).toFixed(2)} m ${activeSnap.level_margin_m >= 0 ? "below" : "above"} FRL`}
                </div>
              )}

              {(activeSnap.weather.t2m_c != null ||
                activeSnap.weather.rh2m_pct != null ||
                activeSnap.weather.rain_mm != null ||
                activeSnap.weather.rain_7d_mm != null) && (
                <div className="border-t border-border/60 pt-2 space-y-1.5">
                  <div className="flex items-center justify-between text-[9.5px] text-muted-foreground">
                    <span className="font-semibold uppercase tracking-wider">
                      {snapshot?.mode === "live" ? "Live Weather (Open-Meteo)" : "Daily Weather (NASA POWER)"}
                    </span>
                    {activeSnap.weather.weather_label && (
                      <span className="font-medium text-sky-400">{activeSnap.weather.weather_label}</span>
                    )}
                  </div>
                  <div className="grid grid-cols-4 gap-1 text-[10px]">
                    <div className="rounded bg-background/70 px-1.5 py-1">
                      <div className="flex items-center gap-0.5 text-muted-foreground">
                        <Thermometer className="h-2.5 w-2.5 text-orange-400" />
                        Temp
                      </div>
                      <div className="font-mono font-bold mt-0.5 text-orange-400">
                        {activeSnap.weather.t2m_c != null ? `${activeSnap.weather.t2m_c.toFixed(1)}°` : "—"}
                      </div>
                    </div>
                    <div className="rounded bg-background/70 px-1.5 py-1">
                      <div className="flex items-center gap-0.5 text-muted-foreground">
                        <Droplets className="h-2.5 w-2.5 text-cyan-400" />
                        RH2M
                      </div>
                      <div className="font-mono font-bold mt-0.5 text-cyan-400">
                        {activeSnap.weather.rh2m_pct != null ? `${Math.round(activeSnap.weather.rh2m_pct)}%` : "—"}
                      </div>
                    </div>
                    <div className="rounded bg-background/70 px-1.5 py-1">
                      <div className="flex items-center gap-0.5 text-muted-foreground">
                        <CloudRain className="h-2.5 w-2.5 text-sky-400" />
                        Rain
                      </div>
                      <div className="font-mono font-bold mt-0.5">
                        {activeSnap.weather.rain_mm != null ? `${activeSnap.weather.rain_mm.toFixed(1)}mm` : "—"}
                      </div>
                    </div>
                    <div className="rounded bg-background/70 px-1.5 py-1">
                      <div className="flex items-center gap-0.5 text-muted-foreground">
                        <CloudRain className="h-2.5 w-2.5 text-blue-400" />
                        7d
                      </div>
                      <div className="font-mono font-bold mt-0.5 text-blue-400">
                        {activeSnap.weather.rain_7d_mm != null ? `${activeSnap.weather.rain_7d_mm.toFixed(1)}mm` : "—"}
                      </div>
                    </div>
                  </div>
                  {activeSnap.weather.wind_kmh != null && (
                    <div className="flex items-center justify-between text-[9.5px] text-muted-foreground font-mono">
                      <span>Wind: {activeSnap.weather.wind_kmh.toFixed(1)} km/h</span>
                      {activeSnap.weather.temp_min_c != null && activeSnap.weather.temp_max_c != null && (
                        <span>
                          Range: {activeSnap.weather.temp_min_c.toFixed(0)}°–{activeSnap.weather.temp_max_c.toFixed(0)}°C
                        </span>
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {stationTrace && stationTrace.downstream_chain.length > 0 && (
            <div className="space-y-1">
              <div className="flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                <ArrowDownRight className="h-3 w-3 text-red-400" />
                Downstream Flow Route:
              </div>
              <div className="flex flex-wrap items-center gap-1">
                {stationTrace.downstream_chain.map((step, idx) => (
                  <React.Fragment key={step.id}>
                    <button
                      onClick={() => {
                        const target = stationById.get(step.id);
                        if (target) {
                          handleSelectStation(target);
                          flyToPoint(target.lat, target.lon, 7);
                        }
                      }}
                      className="rounded border border-border bg-secondary/60 px-1.5 py-0.5 text-[10px] font-medium hover:border-sky-400"
                    >
                      {step.name}
                    </button>
                    {idx < stationTrace.downstream_chain.length - 1 && (
                      <ArrowRight className="h-2.5 w-2.5 text-muted-foreground" />
                    )}
                  </React.Fragment>
                ))}
              </div>
            </div>
          )}

          <div className="flex items-center justify-between gap-2">
            {onInspectStationHistory ? (
              <Button size="sm" className="h-7 text-[11px] flex-1" onClick={() => onInspectStationHistory(activeStation)}>
                <BarChart2 className="h-3.5 w-3.5" />
                {snapshot?.mode !== "live" ? "Hydro & Weather Chart" : activeStation.country === "India" ? "Weekly storage" : "Daily flow trends"}
              </Button>
            ) : (
              <Button
                size="sm"
                className="h-7 text-[11px] flex-1"
                onClick={() =>
                  navigate(
                    `/network?station=${encodeURIComponent(activeStation.id)}${
                      snapshot && snapshot.mode !== "live" ? `&date=${encodeURIComponent(snapshot.date)}` : ""
                    }`
                  )
                }
              >
                <BarChart2 className="h-3.5 w-3.5" />
                {snapshot?.mode !== "live" ? "Station History" : activeStation.country === "India" ? "Weekly storage" : "Daily flow trends"}
              </Button>
            )}
            <Button
              variant="outline"
              size="sm"
              className="h-7 text-[11px]"
              onClick={() => {
                handleSelectStation(null);
                fitAllRegions();
              }}
            >
              Reset
            </Button>
          </div>
        </div>
      )}

      {/* Bottom Left Coordinates Bar */}
      <div className="absolute bottom-2.5 left-3 z-[390] flex items-center gap-2 rounded-md border border-border/80 bg-card/92 px-2.5 py-1 text-[11px] font-mono text-muted-foreground backdrop-blur">
        <Compass className="h-3.5 w-3.5 text-sky-400" />
        {cursorCoords
          ? `${cursorCoords.lat.toFixed(4)}°N, ${cursorCoords.lon.toFixed(4)}°E`
          : `Click any of the ${ns.total_points} stations to inspect telemetry & trace flow`}
      </div>
    </div>
  );
}
