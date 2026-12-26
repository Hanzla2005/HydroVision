import React, { useEffect, useMemo, useState } from "react";
import { ArrowDown, ArrowRight, Database, Navigation, RotateCcw, Sparkles } from "lucide-react";
import type {
  BasinNetworkResponse,
  BasinStation,
  HistoricalSnapshotResponse,
  HistoricalStationSnapshot,
  StationTraceResponse,
} from "@/types/api";
import { hydroApi } from "@/services/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

interface BasinFlowDiagramProps {
  network: BasinNetworkResponse;
  snapshot?: HistoricalSnapshotResponse | null;
  selectedStationId?: string | null;
  onSelectStation?: (station: BasinStation | null) => void;
}

// Crisp 21-station architectural basin layout (viewBox 0 0 1230 820)
const NODE_POS: Record<string, { x: number; y: number }> = {
  // Indus Main Stem & Kabul Tributary (Nowshera enters at Attock between Tarbela & Kalabagh)
  tarbela: { x: 280, y: 120 },
  nowshera: { x: 106, y: 204 },
  kalabagh: { x: 280, y: 274 },
  chashma: { x: 280, y: 364 },
  taunsa: { x: 280, y: 454 },

  // Jhelum & Chenab
  mangla: { x: 460, y: 120 },
  rasul: { x: 460, y: 274 },
  marala: { x: 636, y: 120 },
  qadirabad: { x: 636, y: 274 },
  trimmu: { x: 548, y: 374 },

  // Ravi (India CWC headwater Thein-Ranjit Sagar -> Balloki -> Sidhnai)
  thein_ranjit_sagar: { x: 814, y: 120 },
  balloki: { x: 814, y: 274 },
  sidhnai: { x: 814, y: 374 },

  // Beas & Sutlej (India CWC headwaters Pong + Bhakra -> Harike -> Sulemanki -> Islam)
  pong: { x: 980, y: 120 },
  gobind_sagar_bhakra: { x: 1138, y: 120 },
  sulemanki: { x: 1059, y: 274 },
  islam: { x: 1059, y: 374 },

  // Five Eastern Rivers Confluence
  panjnad: { x: 770, y: 510 },

  // Lower Indus Combined Stem (all 6 rivers united below Mithankot)
  guddu: { x: 492, y: 622 },
  sukkur: { x: 492, y: 696 },
  kotri: { x: 492, y: 770 },
};

const CONFLUENCES = {
  attock: { x: 280, y: 204, label: "Attock", sub: "Indus + Kabul" },
  harike: { x: 1059, y: 200, label: "Harike", sub: "Beas + Sutlej" },
  ahmadpur_sial: { x: 682, y: 446, label: "Ahmadpur Sial", sub: "Chenab + Ravi" },
  mithankot: { x: 492, y: 556, label: "Mithankot", sub: "Indus + Panjnad" },
} as const;

const RIVER_HEADERS = [
  { x: 280, label: "INDUS", fill: "#e0f2fe", stroke: "#0284c7", text: "#0369a1" },
  { x: 460, label: "JHELUM", fill: "#f3e8ff", stroke: "#9333ea", text: "#6b21a8" },
  { x: 636, label: "CHENAB", fill: "#ccfbf1", stroke: "#0d9488", text: "#115e59" },
  { x: 814, label: "RAVI", fill: "#fef3c7", stroke: "#d97706", text: "#92400e" },
  { x: 980, label: "BEAS", fill: "#ffe4e6", stroke: "#e11d48", text: "#9f1239" },
  { x: 1138, label: "SUTLEJ", fill: "#fee2e2", stroke: "#dc2626", text: "#991b1b" },
];

// Explicit directional arrowheads along the river corridors (pointing downstream)
const FLOW_ARROWS: Array<{ x: number; y: number; deg: number; segId: string }> = [
  { x: 280, y: 170, deg: 90, segId: "tarbela__kalabagh" },
  { x: 215, y: 204, deg: 0, segId: "nowshera__kalabagh" },
  { x: 280, y: 236, deg: 90, segId: "tarbela__kalabagh" },
  { x: 280, y: 318, deg: 90, segId: "kalabagh__chashma" },
  { x: 280, y: 408, deg: 90, segId: "chashma__taunsa" },
  { x: 378, y: 506, deg: 26, segId: "taunsa__guddu" },
  { x: 492, y: 586, deg: 90, segId: "taunsa__guddu" },
  { x: 492, y: 658, deg: 90, segId: "guddu__sukkur" },
  { x: 492, y: 732, deg: 90, segId: "sukkur__kotri" },
  { x: 460, y: 198, deg: 90, segId: "mangla__rasul" },
  { x: 636, y: 198, deg: 90, segId: "marala__qadirabad" },
  { x: 814, y: 198, deg: 90, segId: "thein_ranjit_sagar__balloki" },
  { x: 814, y: 322, deg: 90, segId: "balloki__sidhnai" },
  { x: 1059, y: 236, deg: 90, segId: "gobind_sagar_bhakra__sulemanki" },
  { x: 1059, y: 322, deg: 90, segId: "sulemanki__islam" },
  { x: 726, y: 478, deg: 38, segId: "trimmu__panjnad" },
  { x: 922, y: 444, deg: 150, segId: "islam__panjnad" },
  { x: 630, y: 534, deg: 170, segId: "panjnad__guddu" },
];

function curve(a: { x: number; y: number }, b: { x: number; y: number }): string {
  const midY = (a.y + b.y) / 2;
  return `M ${a.x} ${a.y} C ${a.x} ${midY}, ${b.x} ${midY}, ${b.x} ${b.y}`;
}

function getSegmentSvgPath(segId: string): string | null {
  switch (segId) {
    case "tarbela__kalabagh":
      return `M ${NODE_POS.tarbela.x} ${NODE_POS.tarbela.y} L ${CONFLUENCES.attock.x} ${CONFLUENCES.attock.y} L ${NODE_POS.kalabagh.x} ${NODE_POS.kalabagh.y}`;
    case "nowshera__kalabagh":
      return `M ${NODE_POS.nowshera.x} ${NODE_POS.nowshera.y} L ${CONFLUENCES.attock.x} ${CONFLUENCES.attock.y} L ${NODE_POS.kalabagh.x} ${NODE_POS.kalabagh.y}`;
    case "kalabagh__chashma":
      return `M ${NODE_POS.kalabagh.x} ${NODE_POS.kalabagh.y} L ${NODE_POS.chashma.x} ${NODE_POS.chashma.y}`;
    case "chashma__taunsa":
      return `M ${NODE_POS.chashma.x} ${NODE_POS.chashma.y} L ${NODE_POS.taunsa.x} ${NODE_POS.taunsa.y}`;
    case "taunsa__guddu":
      return `${curve(NODE_POS.taunsa, CONFLUENCES.mithankot)} L ${NODE_POS.guddu.x} ${NODE_POS.guddu.y}`;
    case "guddu__sukkur":
      return `M ${NODE_POS.guddu.x} ${NODE_POS.guddu.y} L ${NODE_POS.sukkur.x} ${NODE_POS.sukkur.y}`;
    case "sukkur__kotri":
      return `M ${NODE_POS.sukkur.x} ${NODE_POS.sukkur.y} L ${NODE_POS.kotri.x} ${NODE_POS.kotri.y}`;

    case "mangla__rasul":
      return `M ${NODE_POS.mangla.x} ${NODE_POS.mangla.y} L ${NODE_POS.rasul.x} ${NODE_POS.rasul.y}`;
    case "rasul__trimmu":
      return curve(NODE_POS.rasul, NODE_POS.trimmu);

    case "marala__qadirabad":
      return `M ${NODE_POS.marala.x} ${NODE_POS.marala.y} L ${NODE_POS.qadirabad.x} ${NODE_POS.qadirabad.y}`;
    case "qadirabad__trimmu":
      return curve(NODE_POS.qadirabad, NODE_POS.trimmu);
    case "trimmu__panjnad":
      return `${curve(NODE_POS.trimmu, CONFLUENCES.ahmadpur_sial)} ${curve(
        CONFLUENCES.ahmadpur_sial,
        NODE_POS.panjnad
      ).replace(/^M [^ ]+ [^ ]+/, "")}`;
    case "panjnad__guddu":
      return `${curve(NODE_POS.panjnad, CONFLUENCES.mithankot)} L ${NODE_POS.guddu.x} ${NODE_POS.guddu.y}`;

    case "thein_ranjit_sagar__balloki":
      return `M ${NODE_POS.thein_ranjit_sagar.x} ${NODE_POS.thein_ranjit_sagar.y} L ${NODE_POS.balloki.x} ${NODE_POS.balloki.y}`;
    case "balloki__sidhnai":
      return `M ${NODE_POS.balloki.x} ${NODE_POS.balloki.y} L ${NODE_POS.sidhnai.x} ${NODE_POS.sidhnai.y}`;
    case "sidhnai__panjnad":
      return `${curve(NODE_POS.sidhnai, CONFLUENCES.ahmadpur_sial)} ${curve(
        CONFLUENCES.ahmadpur_sial,
        NODE_POS.panjnad
      ).replace(/^M [^ ]+ [^ ]+/, "")}`;

    case "gobind_sagar_bhakra__sulemanki":
      return `${curve(NODE_POS.gobind_sagar_bhakra, CONFLUENCES.harike)} L ${NODE_POS.sulemanki.x} ${NODE_POS.sulemanki.y}`;
    case "pong__sulemanki":
      return `${curve(NODE_POS.pong, CONFLUENCES.harike)} L ${NODE_POS.sulemanki.x} ${NODE_POS.sulemanki.y}`;
    case "sulemanki__islam":
      return `M ${NODE_POS.sulemanki.x} ${NODE_POS.sulemanki.y} L ${NODE_POS.islam.x} ${NODE_POS.islam.y}`;
    case "islam__panjnad":
      return curve(NODE_POS.islam, NODE_POS.panjnad);
    default:
      return null;
  }
}

function getCardPalette(statusKey: string, isIndia: boolean) {
  if (statusKey === "No Record" || statusKey === "No Live Feed" || statusKey === "No Data") {
    return { accent: "#94a3b8", valBg: "#f1f5f9", valText: "#64748b", border: "#cbd5e1" };
  }
  if (isIndia && statusKey === "Level Only (CWC)") {
    return {
      accent: "#7c3aed",
      valBg: "#f5f3ff",
      valText: "#5b21b6",
      border: "#ddd6fe",
    };
  }
  switch (statusKey) {
    case "Normal":
      return { accent: "#16a34a", valBg: "#f0fdf4", valText: "#166534", border: "#cbd5e1" };
    case "Low Flood":
      return { accent: "#2563eb", valBg: "#eff6ff", valText: "#1e40af", border: "#93c5fd" };
    case "Medium Flood":
      return { accent: "#ca8a04", valBg: "#fefce8", valText: "#854d0e", border: "#fcd34d" };
    case "High Flood":
      return { accent: "#ea580c", valBg: "#fff7ed", valText: "#9a3412", border: "#fdba74" };
    case "Very High Flood":
      return { accent: "#dc2626", valBg: "#fef2f2", valText: "#991b1b", border: "#fca5a5" };
    case "Exceptionally High":
      return { accent: "#991b1b", valBg: "#991b1b", valText: "#ffffff", border: "#991b1b" };
    default:
      return { accent: "#64748b", valBg: "#f1f5f9", valText: "#475569", border: "#cbd5e1" };
  }
}

export function BasinFlowDiagram({
  network,
  snapshot = null,
  selectedStationId = null,
  onSelectStation,
}: BasinFlowDiagramProps) {
  const [internalId, setInternalId] = useState<string | null>(selectedStationId);
  const [trace, setTrace] = useState<StationTraceResponse | null>(null);

  const activeId = selectedStationId !== undefined ? selectedStationId : internalId;

  const stationById = useMemo(() => {
    const map = new Map<string, BasinStation>();
    for (const s of network.stations) map.set(s.id, s);
    return map;
  }, [network]);

  const snapById = useMemo(() => {
    const map = new Map<string, HistoricalStationSnapshot>();
    for (const s of snapshot?.stations || []) map.set(s.id, s);
    return map;
  }, [snapshot]);

  useEffect(() => {
    if (!activeId) {
      setTrace(null);
      return;
    }
    hydroApi
      .getStationTrace(activeId)
      .then(setTrace)
      .catch(() => setTrace(null));
  }, [activeId]);

  const handleSelect = (station: BasinStation | null) => {
    setInternalId(station ? station.id : null);
    onSelectStation?.(station);
  };

  const hasTrace = Boolean(activeId && trace);
  const upIds = new Set(trace?.upstream_ids || []);
  const dnIds = new Set(trace?.downstream_ids || []);
  const upSegs = new Set(trace?.upstream_segment_ids || []);
  const dnSegs = new Set(trace?.downstream_segment_ids || []);
  const activeStation = activeId ? stationById.get(activeId) || null : null;
  const ns = network.summary;

  return (
    <div className="space-y-4">
      {/* Clean Interactive Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2.5 text-xs">
        <div className="flex flex-wrap items-center gap-3 text-muted-foreground">
          <span className="inline-flex items-center gap-1.5 font-medium text-foreground">
            <Sparkles className="h-3.5 w-3.5 text-sky-500" />
            {activeStation
              ? `Tracing flow through ${activeStation.name}`
              : "Click any station card to trace upstream & downstream flow"}
          </span>
          <span className="hidden sm:inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-sm rotate-45 bg-sky-500" />
            {ns.storage_total} Reservoirs
          </span>
          <span className="hidden sm:inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-600" />
            {ns.pass_through_total} Barrages / Gauges
          </span>
          {hasTrace && (
            <>
              <span className="inline-flex items-center gap-1 text-amber-600 dark:text-amber-400 font-semibold">
                <span className="h-2 w-2 rounded-full bg-amber-500" />
                Upstream ({trace?.upstream_ids.length})
              </span>
              <span className="inline-flex items-center gap-1 text-red-600 dark:text-red-400 font-semibold">
                <span className="h-2 w-2 rounded-full bg-red-500" />
                Downstream ({trace?.downstream_ids.length})
              </span>
            </>
          )}
        </div>

        <div className="flex items-center gap-2">
          <select
            value={activeId || ""}
            onChange={(e) => {
              const id = e.target.value;
              handleSelect(id ? stationById.get(id) || null : null);
            }}
            className="h-7 rounded-md border border-border bg-card px-2 text-xs text-foreground"
            aria-label="Trace station flow"
          >
            <option value="">All 21 Stations (Overview)</option>
            {network.stations.map((st) => (
              <option key={st.id} value={st.id}>
                #{st.num} {st.name} ({st.river})
              </option>
            ))}
          </select>

          {activeId && (
            <Button variant="outline" size="sm" className="h-7 text-xs" onClick={() => handleSelect(null)}>
              <RotateCcw className="h-3 w-3" />
              Show All
            </Button>
          )}
        </div>
      </div>

      {/* Bright, Clean Light-Theme Architectural Hydrological Schematic */}
      <div className="w-full overflow-x-auto rounded-xl border border-slate-200 bg-[#f8fafc] p-3 sm:p-4 shadow-sm">
        <svg
          viewBox="0 0 1230 820"
          className="w-full min-w-[940px] h-auto select-none"
          role="img"
          aria-label={`Official ${ns.total_points}-station Indus Basin river connectivity diagram`}
        >
          <defs>
            {/* Subtle architectural engineering dot grid */}
            <pattern id="basinDotGrid" width="24" height="24" patternUnits="userSpaceOnUse">
              <circle cx="2" cy="2" r="1" fill="#cbd5e1" opacity="0.55" />
            </pattern>
            {/* Soft clean card drop shadow */}
            <filter id="cardShadow" x="-10%" y="-15%" width="120%" height="140%">
              <feDropShadow dx="0" dy="2" stdDeviation="2.5" floodColor="#0f172a" floodOpacity="0.09" />
            </filter>
            <filter id="activeGlow" x="-15%" y="-20%" width="130%" height="150%">
              <feDropShadow dx="0" dy="3" stdDeviation="4" floodColor="#0284c7" floodOpacity="0.28" />
            </filter>
          </defs>

          {/* Clean Bright Canvas */}
          <rect x="0" y="0" width="1230" height="820" rx="10" fill="#f8fafc" />
          <rect x="0" y="0" width="1230" height="820" rx="10" fill="url(#basinDotGrid)" />

          {/* Left Margin North -> South Flow Guide */}
          <g opacity="0.85">
            <text x="18" y="84" fill="#64748b" fontSize="9" fontWeight="800" letterSpacing="0.08em">
              NORTH
            </text>
            <line x1="28" y1="94" x2="28" y2="758" stroke="#cbd5e1" strokeWidth="1.5" strokeDasharray="4 4" />
            <polygon points="23,755 33,755 28,766" fill="#0284c7" />
            <text x="16" y="782" fill="#0369a1" fontSize="9" fontWeight="800" letterSpacing="0.08em">
              SOUTH
            </text>
          </g>

          {/* River Column Header Badges */}
          {RIVER_HEADERS.map((col) => (
            <g key={col.label}>
              <rect
                x={col.x - 48}
                y="16"
                width="96"
                height="28"
                rx="14"
                fill={col.fill}
                stroke={col.stroke}
                strokeWidth="1.5"
              />
              <text
                x={col.x}
                y="34"
                textAnchor="middle"
                fill={col.text}
                fontSize="11"
                fontWeight="800"
                letterSpacing="0.07em"
              >
                {col.label}
              </text>
            </g>
          ))}

          {/* Kabul River Header above Nowshera */}
          <rect
            x="60"
            y="142"
            width="92"
            height="24"
            rx="12"
            fill="#cffafe"
            stroke="#0891b2"
            strokeWidth="1.4"
          />
          <text
            x="106"
            y="158"
            textAnchor="middle"
            fill="#0e7490"
            fontSize="10"
            fontWeight="800"
            letterSpacing="0.07em"
          >
            KABUL
          </text>
          <line x1="106" y1="166" x2="106" y2="177" stroke="#0891b2" strokeWidth="1.8" />

          {/* Clean Lavender Box for 3 India CWC Upstream Reservoirs */}
          <rect
            x="732"
            y="60"
            width="484"
            height="92"
            rx="12"
            fill="#f5f3ff"
            fillOpacity="0.8"
            stroke="#a78bfa"
            strokeWidth="1.4"
            strokeDasharray="6 4"
          />
          <text
            x="974"
            y="78"
            textAnchor="middle"
            fill="#5b21b6"
            fontSize="9.5"
            fontWeight="800"
            letterSpacing="0.06em"
          >
            INDIA CWC · {ns.india_points} UPSTREAM RESERVOIRS · {snapshot?.mode === "live" ? "WEEKLY BULLETINS" : "2001–2022 ARCHIVE"}
          </text>

          {/* Soft Region Grouping Band for Lower Indus Combined Stem */}
          <rect
            x="396"
            y="580"
            width="192"
            height="226"
            rx="12"
            fill="#f0f9ff"
            fillOpacity="0.7"
            stroke="#bae6fd"
            strokeWidth="1.2"
            strokeDasharray="5 4"
          />
          <text
            x="492"
            y="594"
            textAnchor="middle"
            fill="#0369a1"
            fontSize="8.5"
            fontWeight="800"
            letterSpacing="0.06em"
          >
            COMBINED LOWER INDUS STEM
          </text>

          {/* Primary 20 Monitored Routing Edges */}
          {network.segments.map((seg) => {
            const d = getSegmentSvgPath(seg.id);
            if (!d) return null;
            const isDn = hasTrace && dnSegs.has(seg.id);
            const isUp = hasTrace && upSegs.has(seg.id);
            const dimmed = hasTrace && !isDn && !isUp;
            const segSnap = snapshot?.segment_statuses?.[seg.id];
            const defaultEdgeColor =
              segSnap &&
              segSnap.status !== "No Data" &&
              segSnap.status !== "No Live Feed" &&
              segSnap.status !== "No Record"
                ? segSnap.color
                : "#94a3b8";
            const edgeColor = isDn ? "#dc2626" : isUp ? "#d97706" : defaultEdgeColor;

            return (
              <g key={seg.id} opacity={dimmed ? 0.25 : 0.96}>
                {/* Subtle white halo so crossing/merging curves read cleanly */}
                <path
                  d={d}
                  fill="none"
                  stroke="#ffffff"
                  strokeWidth={isDn || isUp ? 7.5 : 5.5}
                  strokeLinecap="round"
                />
                <path
                  d={d}
                  fill="none"
                  stroke={edgeColor}
                  strokeWidth={isDn ? 4.2 : isUp ? 3.8 : 2.8}
                  strokeLinecap="round"
                />
                {(isDn || isUp) && (
                  <path
                    d={d}
                    fill="none"
                    stroke="#ffffff"
                    strokeWidth={1.8}
                    strokeDasharray="6 10"
                    className={isDn ? "river-flow-trace-downstream" : "river-flow-trace-upstream"}
                  />
                )}
              </g>
            );
          })}

          {/* Crisp Directional Flow Arrowheads along Corridors */}
          {FLOW_ARROWS.map((arr, i) => {
            const isDn = hasTrace && dnSegs.has(arr.segId);
            const isUp = hasTrace && upSegs.has(arr.segId);
            const dimmed = hasTrace && !isDn && !isUp;
            const segSnap = snapshot?.segment_statuses?.[arr.segId];
            const fill = isDn
              ? "#dc2626"
              : isUp
              ? "#d97706"
              : segSnap &&
                segSnap.status !== "No Data" &&
                segSnap.status !== "No Live Feed" &&
                segSnap.status !== "No Record"
              ? segSnap.color
              : "#94a3b8";
            return (
              <g
                key={i}
                transform={`translate(${arr.x}, ${arr.y}) rotate(${arr.deg})`}
                opacity={dimmed ? 0.22 : 1}
              >
                <polygon
                  points="-5,-4.5 6,0 -5,4.5 -2.5,0"
                  fill={fill}
                  stroke="#ffffff"
                  strokeWidth="1.2"
                  strokeLinejoin="round"
                />
              </g>
            );
          })}

          {/* 4 Physical River Confluence Junctions */}
          {[
            { ...CONFLUENCES.attock, tx: CONFLUENCES.attock.x + 14, ty: CONFLUENCES.attock.y - 2, anchor: "start" as const },
            { ...CONFLUENCES.harike, tx: CONFLUENCES.harike.x + 14, ty: CONFLUENCES.harike.y - 2, anchor: "start" as const },
            { ...CONFLUENCES.ahmadpur_sial, tx: CONFLUENCES.ahmadpur_sial.x - 14, ty: CONFLUENCES.ahmadpur_sial.y - 2, anchor: "end" as const },
            { ...CONFLUENCES.mithankot, tx: CONFLUENCES.mithankot.x - 14, ty: CONFLUENCES.mithankot.y - 2, anchor: "end" as const },
          ].map((cf) => (
            <g key={cf.label} opacity={hasTrace ? 0.85 : 1}>
              <circle cx={cf.x} cy={cf.y} r="7.5" fill="#ffffff" stroke="#0284c7" strokeWidth="2.4" />
              <circle cx={cf.x} cy={cf.y} r="3" fill="#0284c7" />
              <text x={cf.tx} y={cf.ty} textAnchor={cf.anchor} fill="#0c4a6e" fontSize="10" fontWeight="800">
                {cf.label}
              </text>
              <text x={cf.tx} y={cf.ty + 11} textAnchor={cf.anchor} fill="#64748b" fontSize="8.5" fontWeight="600">
                {cf.sub}
              </text>
            </g>
          ))}

          {/* Strictly Our 21 Monitored Stations — Bright High-Contrast Cards */}
          {network.stations.map((st) => {
            const pos = NODE_POS[st.id];
            if (!pos) return null;
            const snap = snapById.get(st.id);
            const isSelected = activeId === st.id;
            const isUp = hasTrace && upIds.has(st.id);
            const isDn = hasTrace && dnIds.has(st.id);
            const dimmed = hasTrace && !isSelected && !isUp && !isDn;

            const isStorage = st.category === "storage";
            const isIndia = st.country === "India";
            const statusKey = snap?.flood_status || (isIndia ? "Level Only (CWC)" : "Normal");
            const pal = getCardPalette(statusKey, isIndia);

            const borderColor = isSelected
              ? "#0284c7"
              : isDn
              ? "#dc2626"
              : isUp
              ? "#d97706"
              : pal.border;

            const shortName = st.name.replace("Gobind Sagar-", "").replace("Thein-", "");
            const trGlyph =
              snapshot?.mode === "live" && snap?.trend
                ? snap.trend === "up"
                  ? " ▲"
                  : snap.trend === "down"
                  ? " ▼"
                  : ""
                : "";
            const valLabel = snap
              ? snap.peak_cusecs != null
                ? `${Math.round(snap.peak_cusecs).toLocaleString()} cs${trGlyph}`
                : snap.level_m != null
                ? `${snap.level_m.toFixed(1)} m`
                : "No record"
              : st.river;

            const tempLabel =
              snap?.weather.t2m_c != null ? `${Math.round(snap.weather.t2m_c)}°C` : null;

            const cardW = st.id === "nowshera" || st.id === "pong" || st.id === "gobind_sagar_bhakra" ? 136 : 144;
            const cardH = 52;
            const x0 = pos.x - cardW / 2;
            const y0 = pos.y - cardH / 2;

            return (
              <g
                key={st.id}
                onClick={() => handleSelect(isSelected ? null : st)}
                className="cursor-pointer"
                opacity={dimmed ? 0.48 : 1}
                filter={isSelected ? "url(#activeGlow)" : "url(#cardShadow)"}
              >
                {/* Clean White Card Surface */}
                <rect
                  x={x0}
                  y={y0}
                  width={cardW}
                  height={cardH}
                  rx="9"
                  fill={isSelected ? "#f0f9ff" : "#ffffff"}
                  stroke={borderColor}
                  strokeWidth={isSelected ? 2.6 : isDn || isUp ? 2.2 : 1.3}
                />

                {/* Bold Left Official PMD Status Color Bar */}
                <rect
                  x={x0 + 1}
                  y={y0 + 5}
                  width="5"
                  height={cardH - 10}
                  rx="2.5"
                  fill={isSelected ? "#0284c7" : pal.accent}
                />

                {/* Top Row: Station Name + Storage DAM / Gauge Symbol */}
                <text
                  x={x0 + 13}
                  y={y0 + 20}
                  fill="#0f172a"
                  fontSize="12"
                  fontWeight="800"
                >
                  {shortName}
                </text>

                {isStorage ? (
                  <g transform={`translate(${x0 + cardW - 14}, ${y0 + 16})`}>
                    <rect
                      x="-4.5"
                      y="-4.5"
                      width="9"
                      height="9"
                      rx="1.5"
                      transform="rotate(45)"
                      fill={isIndia ? "#7c3aed" : "#0284c7"}
                    />
                  </g>
                ) : (
                  <circle cx={x0 + cardW - 14} cy={y0 + 16} r="4" fill={pal.accent} />
                )}

                {/* Bottom Row: Discharge/Level Value + Compact Live Temperature */}
                <rect
                  x={x0 + 12}
                  y={y0 + 28}
                  width={tempLabel ? cardW - 52 : cardW - 22}
                  height="17"
                  rx="4"
                  fill={pal.valBg}
                />
                <text
                  x={x0 + 17}
                  y={y0 + 40}
                  fill={pal.valText}
                  fontSize="10"
                  fontFamily="JetBrains Mono, ui-monospace, monospace"
                  fontWeight="700"
                >
                  {valLabel}
                </text>

                {tempLabel && (
                  <text
                    x={x0 + cardW - 8}
                    y={y0 + 40}
                    textAnchor="end"
                    fill="#c2410c"
                    fontSize="9.5"
                    fontFamily="JetBrains Mono, ui-monospace, monospace"
                    fontWeight="700"
                  >
                    {tempLabel}
                  </text>
                )}
              </g>
            );
          })}

          {/* Clean Light Bottom-Right Legend */}
          <g transform="translate(744, 678)">
            <rect
              x="0"
              y="0"
              width="464"
              height="118"
              rx="10"
              fill="#ffffff"
              stroke="#cbd5e1"
              strokeWidth="1.2"
              filter="url(#cardShadow)"
            />
            <text x="16" y="23" fill="#0f172a" fontSize="10.5" fontWeight="800" letterSpacing="0.04em">
              INDUS BASIN CONNECTIVITY — {ns.total_points} STATIONS · {ns.edges_count} ROUTING EDGES
            </text>

            {/* Row 1: Symbols */}
            <g transform="translate(16, 40)">
              <rect x="0" y="-4" width="8" height="8" rx="1.5" transform="rotate(45 4 0)" fill="#0284c7" />
              <text x="15" y="4" fill="#334155" fontSize="10" fontWeight="600">
                PK Reservoir (3)
              </text>

              <rect x="115" y="-4" width="8" height="8" rx="1.5" transform="rotate(45 119 0)" fill="#7c3aed" />
              <text x="130" y="4" fill="#334155" fontSize="10" fontWeight="600">
                India CWC Dam (3)
              </text>

              <circle cx="246" cy="0" r="4" fill="#16a34a" />
              <text x="256" y="4" fill="#334155" fontSize="10" fontWeight="600">
                River Gauge (15)
              </text>

              <circle cx="358" cy="0" r="4.5" fill="#ffffff" stroke="#0284c7" strokeWidth="2" />
              <text x="368" y="4" fill="#334155" fontSize="10" fontWeight="600">
                Confluence (4)
              </text>
            </g>

            {/* Row 2: PMD Status Color Bar Legend */}
            <g transform="translate(16, 68)">
              {[
                { x: 0, color: "#16a34a", label: "Normal" },
                { x: 64, color: "#2563eb", label: "Low" },
                { x: 112, color: "#ca8a04", label: "Medium" },
                { x: 178, color: "#ea580c", label: "High" },
                { x: 228, color: "#dc2626", label: "Very High" },
                { x: 306, color: "#991b1b", label: "Ex. High" },
                { x: 374, color: "#7c3aed", label: "CWC Level" },
              ].map((st) => (
                <g key={st.label} transform={`translate(${st.x}, 0)`}>
                  <rect x="0" y="-7" width="9" height="10" rx="2" fill={st.color} />
                  <text x="13" y="2" fill="#475569" fontSize="9.5" fontWeight="600">
                    {st.label}
                  </text>
                </g>
              ))}
            </g>

            <text x="16" y="100" fill="#64748b" fontSize="9" fontWeight="500">
              Card left stripe = PMD flood status · Right orange figure = station temperature (°C) · Click any card to trace.
            </text>
          </g>
        </svg>
      </div>

      {/* Selected Station Trace & Weather Detail Panel */}
      {activeStation && trace && (() => {
        const activeSnap = snapById.get(activeStation.id);
        return (
          <div className="rounded-xl border border-border bg-secondary/25 p-4 text-xs space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-bold text-foreground">{activeStation.name}</span>
                <Badge variant={activeStation.category === "storage" ? "default" : "secondary"}>
                  {activeStation.category === "storage" ? (
                    <Database className="h-3 w-3" />
                  ) : (
                    <Navigation className="h-3 w-3" />
                  )}
                  {activeStation.short_role}
                </Badge>
                {activeSnap && (
                  <span
                    className="inline-flex rounded-full px-2 py-0.5 text-[10px] font-semibold text-white"
                    style={{ backgroundColor: activeSnap.flood_status_color }}
                  >
                    {activeSnap.weekly ? "CWC reservoir" : activeSnap.flood_status}
                  </span>
                )}
              </div>
              <span className="font-mono text-[11px] text-muted-foreground">
                {activeStation.lat.toFixed(4)}°N, {activeStation.lon.toFixed(4)}°E
              </span>
            </div>

            {activeSnap?.weekly && (
              <div className="flex flex-wrap gap-3 text-xs tabular-nums">
                <span>CWC · {activeSnap.obs_time}{activeSnap.stale && " · Older reading"}</span>
                {activeSnap.fill_pct != null && <strong>{activeSnap.fill_pct.toFixed(1)}% full</strong>}
                {activeSnap.storage_bcm != null && <span>{activeSnap.storage_bcm.toFixed(3)} BCM</span>}
                {activeSnap.level_m != null && <span>{activeSnap.level_m.toFixed(3)} m</span>}
              </div>
            )}
            {activeSnap &&
              (activeSnap.weather.t2m_c != null ||
                activeSnap.weather.rh2m_pct != null ||
                activeSnap.weather.rain_mm != null) && (
                <div className="flex flex-wrap items-center gap-3 rounded-lg border border-border/70 bg-card/80 px-3 py-2 font-mono text-[11px]">
                  <span className="font-sans text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                    {snapshot?.mode === "live" ? "Live Weather:" : `Weather (${snapshot?.date}):`}
                  </span>
                  {activeSnap.weather.t2m_c != null && (
                    <span className="text-orange-500 dark:text-orange-400 font-semibold">
                      {activeSnap.weather.t2m_c.toFixed(1)}°C
                    </span>
                  )}
                  {activeSnap.weather.rh2m_pct != null && (
                    <span className="text-cyan-600 dark:text-cyan-400">
                      RH {Math.round(activeSnap.weather.rh2m_pct)}%
                    </span>
                  )}
                  {activeSnap.weather.rain_mm != null && (
                    <span className="text-sky-600 dark:text-sky-400">
                      Rain {activeSnap.weather.rain_mm.toFixed(1)} mm
                    </span>
                  )}
                  {activeSnap.weather.rain_7d_mm != null && (
                    <span className="text-blue-600 dark:text-blue-400">
                      7d: {activeSnap.weather.rain_7d_mm.toFixed(1)} mm
                    </span>
                  )}
                  {activeSnap.weather.weather_label && (
                    <span className="font-sans text-muted-foreground">· {activeSnap.weather.weather_label}</span>
                  )}
                </div>
              )}

            <p className="text-xs sm:text-sm text-foreground leading-relaxed">{trace.journey_summary}</p>

            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <div className="rounded-lg border border-border bg-card/80 p-3">
                <div className="text-[11px] font-semibold text-amber-600 dark:text-amber-400 mb-1.5 flex items-center gap-1">
                  <ArrowDown className="h-3.5 w-3.5" />
                  Upstream Contributors ({trace.upstream_sources.length})
                </div>
                {trace.upstream_sources.length === 0 ? (
                  <p className="text-muted-foreground">Headwater / starting monitoring station.</p>
                ) : (
                  <div className="flex flex-wrap gap-1">
                    {trace.upstream_sources.map((u) => (
                      <button
                        key={u.id}
                        onClick={() => handleSelect(stationById.get(u.id) || null)}
                        className="rounded border border-border bg-secondary/60 px-2 py-0.5 text-[11px] hover:border-amber-500"
                      >
                        {u.name}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <div className="rounded-lg border border-border bg-card/80 p-3">
                <div className="text-[11px] font-semibold text-red-600 dark:text-red-400 mb-1.5 flex items-center gap-1">
                  <ArrowRight className="h-3.5 w-3.5" />
                  Downstream Impact Chain ({trace.downstream_chain.length})
                </div>
                {trace.downstream_chain.length === 0 ? (
                  <p className="text-muted-foreground">Final downstream barrage ahead of Indus Delta.</p>
                ) : (
                  <div className="flex flex-wrap items-center gap-1">
                    {trace.downstream_chain.map((d, idx) => (
                      <React.Fragment key={d.id}>
                        <button
                          onClick={() => handleSelect(stationById.get(d.id) || null)}
                          className="rounded border border-border bg-secondary/60 px-2 py-0.5 text-[11px] font-medium hover:border-red-500"
                        >
                          {d.name}
                        </button>
                        {idx < trace.downstream_chain.length - 1 && (
                          <ArrowRight className="h-3 w-3 text-muted-foreground" />
                        )}
                      </React.Fragment>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>
        );
      })()}
    </div>
  );
}
