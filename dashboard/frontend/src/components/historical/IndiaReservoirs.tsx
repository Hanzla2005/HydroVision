import { Database } from "lucide-react";
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card } from "@/components/ui/card";
import type { HistoricalStationSnapshot } from "@/types/api";

const dateLabel = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
const labels: Record<string, string> = {
  gobind_sagar_bhakra: "Bhakra · Gobind Sagar",
  pong: "Pong Dam",
  thein_ranjit_sagar: "Thein · Ranjit Sagar",
};

function ReservoirReading({ station, loading }: { station: HistoricalStationSnapshot; loading: boolean }) {
  const points = (station.weekly ?? []).map((p) => ({ ...p, time: Date.parse(p.date) }));
  const first = points.find((p) => p.storage_pct != null);
  const change = points.length > 1 && first?.storage_pct != null && first.date !== station.obs_time && station.fill_pct != null
    ? station.fill_pct - first.storage_pct : null;
  return (
    <article className="min-w-0 p-4" aria-label={station.name}>
      <div className="flex flex-wrap items-center justify-between gap-1">
        <h4 className="font-semibold">{labels[station.id] || station.name}</h4>
        <span className="text-xs text-muted-foreground">{station.river}</span>
      </div>
      {!points.length ? (
        <p className="my-4 text-xs text-muted-foreground" role="status">
          {loading ? "Checking CWC bulletins…" : "No CWC reading available for the past 45 days."}
        </p>
      ) : (
        <>
          <div className="mt-1 text-[11px] text-muted-foreground">
            As of {station.obs_time}
            {station.stale && <span className="text-amber-600 dark:text-amber-400">
              {station.bulletin_fallback ? " · Cached after refresh failed" : " · Over a week old"}
            </span>}
          </div>
          <div className="mt-3 flex flex-wrap items-end justify-between gap-2 tabular-nums">
            <div>
              <strong className="text-2xl tracking-tight text-violet-700 dark:text-violet-300">
                {station.fill_pct != null ? `${station.fill_pct.toFixed(1)}%` : "—"}
              </strong>
              <span className="ml-1 text-xs text-muted-foreground">full</span>
            </div>
            <dl className="flex gap-4 text-xs">
              <div><dt className="text-muted-foreground">Storage</dt><dd className="font-medium">
                {station.storage_bcm != null ? `${station.storage_bcm.toFixed(3)} BCM` : "—"}
              </dd></div>
              <div><dt className="text-muted-foreground">Level</dt><dd className="font-medium">
                {station.level_m != null ? `${station.level_m.toFixed(3)} m` : "—"}
              </dd></div>
            </dl>
          </div>
          {points.filter((p) => p.storage_pct != null).length > 1 && (
            <div className="mt-2 h-20 text-[11px]" aria-label="Weekly storage as a percentage of capacity">
              <ResponsiveContainer width="100%" height={56}>
                <LineChart data={points} margin={{ left: 5, right: 7, top: 7 }} accessibilityLayer>
                  <XAxis hide dataKey="time" type="number" domain={["dataMin", "dataMax"]} />
                  <YAxis hide domain={["dataMin - 2", "dataMax + 2"]} />
                  <Tooltip labelFormatter={(time) => dateLabel.format(Number(time))}
                    formatter={(v) => [Number(v).toFixed(1) + "%", "Filled"]}
                    contentStyle={{ background: "hsl(var(--card))", borderColor: "hsl(var(--border))", borderRadius: 8 }} />
                  <Line dataKey="storage_pct" stroke="#a78bfa" strokeWidth={2} dot={{ r: 2.5 }}
                    isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
              <div className="flex justify-between gap-1 text-muted-foreground">
                <span>{dateLabel.format(points[0].time)}</span>
                {change != null && first?.date === points[0].date && (
                  <span>{change > 0 ? "+" : ""}{change.toFixed(1)} percentage points</span>
                )}
                <span>{dateLabel.format(points[points.length - 1].time)}</span>
              </div>
            </div>
          )}
          <details className="mt-2 text-xs">
            <summary className="cursor-pointer text-muted-foreground hover:text-foreground">
              Weekly readings ({points.length})
            </summary>
            <div className="mt-2 overflow-x-auto">
              <table className="w-full whitespace-nowrap text-right text-[11px] tabular-nums">
                <thead className="text-muted-foreground">
                  <tr><th className="text-left">Date</th><th>Full</th><th>BCM</th><th>Level (m)</th></tr>
                </thead>
                <tbody className="divide-y">
                  {points.slice().reverse().map((p) => (
                    <tr key={p.date}>
                      <td className="py-1.5 text-left">{p.date}</td>
                      <td>{p.storage_pct != null ? p.storage_pct.toFixed(1) + "%" : "—"}</td>
                      <td>{p.storage_bcm?.toFixed(3) ?? "—"}</td>
                      <td>{p.level_m?.toFixed(3) ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </>
      )}
    </article>
  );
}

export function IndiaReservoirs({ stations, loading }: { stations: HistoricalStationSnapshot[]; loading: boolean }) {
  return (
    <Card className="text-sm" aria-label="Indian reservoirs">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3">
        <h3 className="flex items-center gap-2 font-semibold">
          <Database className="h-4 w-4 text-violet-500" /> Indian reservoirs
        </h3>
        <p className="text-xs text-muted-foreground">CWC weekly bulletins via wrislib · Past 45 days</p>
      </div>
      <div className={stations.length > 1 ? "grid divide-y lg:grid-cols-3 lg:divide-x lg:divide-y-0" : ""}>
        {stations.map((station) => <ReservoirReading key={station.id} station={station} loading={loading} />)}
      </div>
    </Card>
  );
}
