import { useQuery } from "@tanstack/react-query";
import { type PointerEvent, useState } from "react";
import * as api from "../api";
import { Ago, Status, Trouble } from "../ui";

/** How to show a unit: factor, digits, and what stands behind the number. */
const UNITS: Record<api.Chart["unit"], [number, number, string]> = { "per second": [1, 2, " per second"], share: [100, 1, "%"], seconds: [1, 2, " s"], count: [1, 0, ""], bytes: [1 / 2 ** 20, 0, " MiB"] };
const show = (unit: api.Chart["unit"], value: number) => `${(value * UNITS[unit][0]).toFixed(UNITS[unit][1])}${UNITS[unit][2]}`;
/** The next round number: 1, 2 or 5 with zeros. */
const round = (x: number) => { const ten = 10 ** Math.floor(Math.log10(x)); return [1, 2, 5, 10].map((n) => n * ten).find((n) => n >= x * 0.999)!; };
const clock = (seconds: number, day: boolean) => new Date(seconds * 1000).toLocaleString([], { ...(day && { weekday: "short" }), hour: "2-digit", minute: "2-digit" });

/** One series, on a scale that starts at zero and includes the line where trouble starts. A gap means: nothing measured. */
function Chart({ of: c, times, at, setAt, day }: { of: api.Chart; times: number[]; at: number | null; setAt: (at: number | null) => void; day: boolean }) {
  const known = c.values.filter((v) => v !== null), last = c.values.findLastIndex((v) => v !== null), shown = at ?? last;
  const factor = UNITS[c.unit][0], top = round(Math.max(...known, c.line?.value ?? 0) * factor || 1) / factor, y = (v: number) => 100 - (v / top) * 100;
  const path = c.values.map((v, i) => (v === null ? "" : `${(c.values[i - 1] ?? null) === null ? `M${i} ${y(v)}` : ""}L${i} ${y(v)}`)).join("");
  const value = c.values[shown] ?? null, end = times.length - 1;
  const move = (e: PointerEvent<HTMLDivElement>) => { const box = e.currentTarget.getBoundingClientRect(); setAt(Math.min(end, Math.max(0, Math.round(((e.clientX - box.left) / box.width) * end)))); };
  return (
    <figure className="min-w-0">
      <figcaption className="mb-2 flex items-baseline justify-between gap-3"><span className="font-medium">{c.title}</span>
        <span className="text-right tabular-nums">{value === null ? <span className="text-muted">Nothing measured</span> : show(c.unit, value)}{(at !== null || (last >= 0 && last < end - 3)) && <span className="text-sm text-muted"> at {clock(times[shown]!, day)}</span>}</span></figcaption>
      <div className="plot" onPointerMove={move} onPointerDown={move} onPointerLeave={() => setAt(null)}>
        <svg viewBox={`0 0 ${end} 100`} preserveAspectRatio="none" role="img" aria-label={known.length ? `${c.title}: latest ${show(c.unit, c.values[last]!)}, highest ${show(c.unit, Math.max(...known))}` : `${c.title}: nothing measured`}>
          {c.line?.value != null && <path className="limit" d={`M0 ${y(c.line.value)}H${end}`} />}<path className="series" d={path} /></svg>
        {at !== null && <><i className="cursor" style={{ left: `${(at / end) * 100}%` }} />{value !== null && <i className="dot" style={{ left: `${(at / end) * 100}%`, top: `${y(value)}%` }} />}</>}
        {(c.line?.value ?? 0) < top * 0.85 && <span className="top-1 left-2">{show(c.unit, top)}</span>}
        {c.line?.value != null && <span className="right-2" style={y(c.line.value) < 20 ? { top: `calc(${y(c.line.value)}% + 3px)` } : { bottom: `calc(${100 - y(c.line.value)}% + 3px)` }}>{c.line.name} {show(c.unit, c.line.value)}</span>}
      </div>
      <div className="mt-1 flex justify-between text-sm text-muted"><span>{clock(times[0]!, day)}</span><span>{clock(times[end]!, day)}</span></div>
    </figure>
  );
}

function Goal({ of: g, worker }: { of: api.Metrics["goal"]; worker: boolean }) {
  if (g.objective === null) return <p className="text-muted">Its goal shows up here a minute or two after the first start.</p>;
  const what = `Goal: ${+(g.objective * 100).toFixed(2)}% of ${worker ? "jobs" : "requests"} succeed.`;
  if (g.left === null) return <p>{what} <span className="text-muted">Nothing to count yet.</span></p>;
  return <p className="flex flex-wrap items-center gap-x-2">{what} <Status tone={g.left > 0 ? "good" : "bad"}>{g.left > 0 ? `${Math.floor(g.left * 100)}% of the allowed failures left` : "More failures than allowed"}</Status> <span className="text-muted">Counted over the two days that this laptop keeps.</span></p>;
}

export const PERIODS = [[1, "1 hour"], [6, "6 hours"], [24, "24 hours"]] as const;
export function Metrics({ of: v }: { of: api.Service }) {
  const [hours, setHours] = useState(1), [at, setAt] = useState<number | null>(null), query = useQuery(api.metrics(v.name, hours)), m = query.data;
  return (
    <>
      <h2 className="mb-2">Alerts</h2>
      {v.alerts === null ? <p className="text-muted">Prometheus doesn't answer, so nobody knows whether an alert fires.</p> : v.alerts.length === 0 ? <Status tone="good">No alert is firing</Status>
        : <ul>{v.alerts.map((a) => <li key={a.name + a.summary} className="flex flex-wrap justify-between gap-x-5 border-b border-line py-3"><Status tone={a.severity === "critical" ? "bad" : "warn"}><span className="whitespace-normal">{a.summary}</span></Status><span className="text-sm text-muted">{a.name}, <Ago at={a.since} /></span></li>)}</ul>}
      <div className="mt-9 mb-5 flex flex-wrap items-center justify-between gap-4"><h2>Metrics</h2><div className="flex gap-2">{PERIODS.map(([n, name]) => <button key={n} className="chip text-sm" aria-pressed={n === hours} onClick={() => { setHours(n); setAt(null); }}>{name}</button>)}</div></div>
      <Trouble query={query} />
      {query.isPending && <div aria-busy="true" aria-label="Loading metrics" className="charts">{[0, 1, 2, 3].map((i) => <span key={i} className="skeleton h-52" />)}</div>}
      {m && <>
        <div className="mb-7"><Goal of={m.goal} worker={v.template === "python-worker"} /></div>
        <div className="charts">{m.charts.map((c) => <Chart key={c.title} of={c} times={m.times} at={at} setAt={setAt} day={hours > 6} />)}</div>
        <details className="mt-8"><summary className="min-h-11 cursor-pointer py-2.5 font-medium">The same as numbers</summary>
          <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Metrics as numbers"><table className="numbers"><caption className="sr-only">Every fifth measurement</caption>
            <thead><tr><th scope="col">Time</th>{m.charts.map((c) => <th key={c.title} scope="col">{c.title}</th>)}</tr></thead>
            <tbody>{m.times.map((t, i) => i % 5 === 0 && <tr key={t}><th scope="row">{clock(t, hours > 6)}</th>{m.charts.map((c) => <td key={c.title}>{c.values[i] == null ? "None" : show(c.unit, c.values[i])}</td>)}</tr>).reverse()}</tbody></table></div></details>
        <p className="mt-5 max-w-[75ch] text-muted">Health checks don't count as requests. Grafana has the same and more, in the dashboard <b className="font-medium text-text">Launchpad: {v.name}</b>. To open Grafana, run <code>make grafana</code>.</p></>}
    </>
  );
}
