import { useState } from "react";
import { ChartNoAxesCombined, ExternalLink } from "lucide-react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { HistoricalStationSnapshot } from "@/types/api";

const flows = [
  { key: "inflow", label: "Inflow", color: "#0ea5e9" },
  { key: "outflow", label: "Outflow", color: "#f59e0b" },
  { key: "discharge", label: "Discharge", color: "#14b8a6" },
] as const;
const shortDate = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
const dateLabel = (iso: string) => shortDate.format(new Date(iso));
const number = (value?: number | null) => value?.toLocaleString("en-US") ?? "—";

function dailySeries(station: HistoricalStationSnapshot, days: number) {
  const daily = station.daily ?? [];
  const latest = daily[daily.length - 1];
  const byDate = new Map(daily.map((p) => [p.date, p]));
  // Fill absent calendar days with empty points so the lines break at gaps.
  return latest ? Array.from({ length: days }, (_, i) => {
    const date = new Date(Date.parse(latest.date) - (days - 1 - i) * 86400000).toISOString().slice(0, 10);
    return { date, point: byDate.get(date) };
  }) : [];
}

export function FlowWeek({ station }: { station: HistoricalStationSnapshot }) {
  const series = dailySeries(station, 7);
  const latest = series[series.length - 1]?.point;
  if (!latest) return <>—</>;
  const flow = flows.find(({ key }) => key === station.flow_kind && latest[key] != null)
    ?? flows.find(({ key }) => latest[key] != null);
  if (!flow) return <>—</>;
  const values = series.map(({ point }) => point?.[flow.key]);
  const valid = values.filter((v): v is number => v != null);
  const low = Math.min(...valid);
  const span = Math.max(...valid) - low;
  const label = `${station.name} · ${flow.label} · ${valid.length}/7 days through ${latest.date}`;
  const points = values.map((value, i) => value == null ? null : {
    x: 3 + i * 12, y: span ? 20 - 16 * (value - low) / span : 12,
  });
  return (
    <div title={label} className="w-fit">
      <svg width="78" height="24" role="img" aria-label={label} stroke={flow.color} fill={flow.color}>
        {points.map((point, i) => {
          const prev = points[i - 1];
          return point && (
            <g key={i}>
              {prev && <line x1={prev.x} y1={prev.y} x2={point.x} y2={point.y} strokeWidth="1.5" />}
              <circle cx={point.x} cy={point.y} r="1.5" />
            </g>
          );
        })}
      </svg>
      <div className="text-[10px] text-muted-foreground">{flow.label} · {dateLabel(latest.date)}</div>
    </div>
  );
}

interface Props {
  station: HistoricalStationSnapshot;
  stations?: HistoricalStationSnapshot[];
  onSelect?: (id: string) => void;
  loading: boolean;
}

export function FfdTrends({ station, stations, onSelect, loading }: Props) {
  const [days, setDays] = useState(30);
  const daily = station.daily ?? [];
  const latest = daily[daily.length - 1];
  const series = dailySeries(station, days);
  const keys = flows.filter(({ key }) => series.some(({ point }) => point?.[key] != null));
  const previous = series[series.length - 2]?.point;
  const readings = series.filter(({ point }) => point);
  const level = readings.some(({ point }) => point?.level_ft != null);
  const storage = readings.some(({ point }) => point?.storage_maf != null);
  const live = {
    inflow: station.us_cusecs,
    outflow: station.flow_kind === "outflow" ? station.ds_cusecs : null,
    discharge: station.flow_kind === "discharge" ? station.peak_cusecs : null,
  };

  return (
    <Card className="overflow-hidden" aria-label="Pakistan station trends">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b px-4 py-3">
        <div className="flex flex-wrap items-center gap-3">
          <h3 className="flex items-center gap-2 text-sm font-semibold">
            <ChartNoAxesCombined className="h-4 w-4 text-primary" /> Daily flow trends
          </h3>
          {stations && onSelect ? (
            <select
              aria-label="Pakistan station"
              value={station.id}
              onChange={(e) => onSelect(e.target.value)}
              className="h-8 max-w-full rounded-md border bg-card px-2 text-xs font-medium"
            >
              {stations.map((s) => <option value={s.id} key={s.id}>{s.name} · {s.river}</option>)}
            </select>
          ) : <span className="text-xs">{station.name} · {station.river}</span>}
        </div>
        <div className="flex gap-1 rounded-lg bg-secondary/70 p-1 text-xs">
          {[7, 14, 30].map((n) => (
            <button key={n} type="button" aria-pressed={days === n} onClick={() => setDays(n)}
              className={cn("rounded-md px-3 py-1", days === n ? "bg-card font-semibold shadow-sm" : "text-muted-foreground")}>
              {n} days
            </button>
          ))}
        </div>
      </div>

      <div className="grid min-w-0 md:grid-cols-[210px_minmax(0,1fr)]">
        <div className="border-b bg-secondary/20 p-4 md:border-b-0 md:border-r">
          <p className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
            {station.stale ? "Stale reading" : "Latest reading"}
          </p>
          <p className="mt-1 text-xs font-medium">{station.obs_time || "Time unavailable"}</p>
          <div className="my-4 flex flex-wrap gap-4 md:flex-col">
            {flows.map(({ key, label }) => live[key] != null && (
              <div key={key}>
                <div className="text-xs text-muted-foreground">{label}</div>
                <span className="text-xl font-semibold tabular-nums">{number(live[key])}</span>
                <span className="ml-1 text-xs text-muted-foreground">cusecs</span>
              </div>
            ))}
            {station.level_ft != null && <div className="text-xs">Level <strong>{number(station.level_ft)} ft</strong></div>}
            {station.peak_cusecs == null && <p className="text-xs text-muted-foreground">No current flow reported</p>}
          </div>
          <a className="inline-flex items-center gap-1 text-xs text-sky-700 hover:underline dark:text-sky-400"
            href={station.ffd_url} target="_blank" rel="noreferrer">
            PMD station page <ExternalLink className="h-3 w-3" />
          </a>
        </div>
        <div className="min-w-0 space-y-3 p-4 text-xs">
          {!latest || !keys.length ? (
            <p className="flex min-h-48 items-center justify-center text-muted-foreground" role="status">
              {loading ? "Loading daily PMD readings…" : "No daily flows available for this station."}
            </p>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 text-muted-foreground">
                <span>Daily record through <strong className="text-foreground">{latest.date}</strong> · {readings.length}/{days} days reported</span>
                <span>{station.daily_stale ? "Saved table · refresh failed" : "Flow in cusecs"}</span>
              </div>
              <div className="flex flex-wrap items-center gap-x-5 gap-y-1">
                {keys.map(({ key, label, color }) => {
                  const before = previous?.[key];
                  const value = latest[key];
                  const delta = before != null && value != null ? value - before : null;
                  return (
                    <span key={key} className="inline-flex items-center gap-1.5">
                      <span className="h-0.5 w-5 rounded" style={{ backgroundColor: color }} />
                      {label} <strong className="tabular-nums">{number(value)}</strong>
                      {delta != null && <span className="text-muted-foreground">({delta > 0 ? "+" : ""}{number(delta)} vs prior day)</span>}
                    </span>
                  );
                })}
              </div>
              {readings.length === 1 ? (
                <p className="flex min-h-32 items-center justify-center text-muted-foreground">
                  PMD reported one day in this period. A trend needs at least two readings.
                </p>
              ) : (
                <div className="h-52">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={series} margin={{ top: 8, right: 18, bottom: 0, left: 0 }} accessibilityLayer>
                      <CartesianGrid vertical={false} stroke="hsl(var(--border))" strokeDasharray="3 4" />
                      <XAxis dataKey="date" tickFormatter={dateLabel} minTickGap={22} tickMargin={8} tickLine={false}
                        stroke="hsl(var(--muted-foreground))" fontSize={10} axisLine={false} />
                      <YAxis width={54} tickFormatter={number} stroke="hsl(var(--muted-foreground))" fontSize={10}
                        axisLine={false} tickLine={false} />
                      <Tooltip contentStyle={{ background: "hsl(var(--card))", borderColor: "hsl(var(--border))", borderRadius: 8 }}
                        formatter={(v) => number(Number(v)) + " cusecs"} />
                      {keys.map(({ key, label, color }) => (
                        <Line key={key} name={label} dataKey={`point.${key}`} stroke={color} strokeWidth={2.25}
                          dot={{ r: 2, strokeWidth: 1 }} activeDot={{ r: 4 }} isAnimationActive={false} connectNulls={false} />
                      ))}
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              )}
              <p className="text-[11px] text-muted-foreground">
                PMD publishes daily values separately from the latest reading. Gaps indicate missing data.
              </p>
            </>
          )}
        </div>
      </div>
      {latest && (
        <details className="border-t text-xs">
          <summary className="cursor-pointer px-4 py-3 font-medium hover:bg-secondary/30">Daily readings · {station.name}</summary>
          <div className="max-h-64 overflow-auto">
            <table className="w-full whitespace-nowrap text-right tabular-nums">
              <thead className="sticky top-0 bg-secondary">
                <tr>
                  <th className="px-4 py-2 text-left">Date</th>
                  {keys.map(({ key, label }) => <th className="px-4" key={key}>{label} (cusecs)</th>)}
                  {level && <th className="px-4">Level (ft)</th>}
                  {storage && <th className="px-4">Storage (MAF)</th>}
                </tr>
              </thead>
              <tbody className="divide-y">
                {series.slice().reverse().map(({ date, point }) => (
                  <tr key={date} className="hover:bg-secondary/30">
                    <td className="px-4 py-2 text-left">{date}</td>
                    {keys.map(({ key }) => <td key={key} className="px-4">{number(point?.[key])}</td>)}
                    {level && <td className="px-4">{number(point?.level_ft)}</td>}
                    {storage && <td className="px-4">{number(point?.storage_maf)}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </Card>
  );
}
