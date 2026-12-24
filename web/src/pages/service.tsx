import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams, useRouter } from "@tanstack/react-router";
import { type ReactNode, useEffect, useRef, useState } from "react";
import * as api from "../api";
import { Logs } from "./logs";
import { Metrics } from "./metrics";
import { levelName, Protection, ProtectionBadge } from "./protection";
import { ServiceSecurity } from "./security";
import { Ago, duration, Go, HealthBadge, Icon, kindName, reason, Status, stores, Title, type Tone, Trouble } from "../ui";

export function outcome(run: api.Run): [Tone, string, string] {
  const took = run.finished_at ? duration(Date.parse(run.finished_at) - Date.parse(run.created_at)) : "";
  const what = { create: "First launch", release: "Release", rollback: "Rollback", settings: "Settings change", drill: "Protection test", delete: "Delete" }[run.kind];
  if (!run.finished_at) return ["live", `${what} running`, run.status === "undoing" ? "Something failed. Cleaning up." : ""];
  if (run.status === "succeeded") return ["good", what, `Done after ${took}.`];
  if (run.kind === "release") return ["bad", "Release stopped", `The old version kept running. ${reason(run.error)}`];
  if (run.kind === "rollback") return ["bad", "Rollback stopped", reason(run.error)];
  if (run.kind === "drill") return ["bad", "Test failed", reason(run.error)];
  return ["bad", `${what} failed`, reason(run.error) || run.leftovers.map((l) => l.message).join(" ")];
}

function Overview({ of: v }: { of: api.Service }) {
  return (
    <div className="two"><div><h2 className="mb-3">Running now</h2>
      <dl className="facts">
        <dt>Commit</dt><dd>{v.commit ? <a className="mono underline underline-offset-4" href={`${v.repo}/commit/${v.commit}`} target="_blank" rel="noopener">{v.commit.slice(0, 7)}</a> : v.status === "creating" ? "None yet" : "Not known"}</dd>
        <dt>Image</dt><dd>{v.digest ? <code title={v.digest}>{v.digest.slice(0, 19)}</code> : "None yet"}</dd>
        <dt>Signature</dt><dd>{v.security.signed === null ? (v.digest ? "Being checked" : "Checked before it is deployed") : v.security.signed ? <Status tone="good">Signed by the pipeline</Status> : <Status tone="bad">Not signed by the pipeline</Status>}</dd>
        <dt>Data</dt><dd>{stores(v) ? `${stores(v)}, reachable only by ${v.name}` : "None"}</dd>
        <dt>Needs</dt><dd>{v.depends_on.length ? v.depends_on.map((name, i) => <span key={name}>{i > 0 && ", "}<Go to={`/services/${name}`} className="underline underline-offset-4">{name}</Go></span>) : "No other service"}</dd>
        <dt>Protection</dt><dd><ProtectionBadge of={v} /></dd>
        <dt>Owner</dt><dd>{v.owner}</dd>
      </dl></div>
      <div className="glimpse">{v.template === "python-api" ? <><h2>Call it</h2><div className="term">curl {v.url ?? `http://${v.name}.localhost`}</div></> : <><h2>Give it work</h2><p>It takes jobs from its own queue, in the Valkey beside it. The README in its repo shows how.</p></>}
        <h2>Change it</h2><div className="term">git clone {v.repo}</div><p className="foot">Push to main, and Launchpad releases it. A version that crashes is stopped, and the old one is put back. For a fault that shows later, go to Deployments and roll back.</p></div></div>
  );
}

type Version = { commit: string | null; digest: string | null };
const Short = ({ of }: { of: Version }) => <><code>{of.commit?.slice(0, 7) ?? "Not known"}</code>, image <code>{of.digest?.slice(7, 19)}</code></>;

/** Shows exactly what will change, and starts only after a second click. */
function Rollback({ of: v, run, close }: { of: api.Service; run: string; close: () => void }) {
  const plan = useQuery({ queryKey: ["rollback", v.name, run, v.digest], queryFn: () => api.call<{ from: Version; to: Version; will: string[] }>(`/services/${v.name}/rollback/${run}`) });
  const start = useStart(() => api.call<api.Run>(`/services/${v.name}/rollback`, "POST", { run })), p = plan.data, heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => { heading.current?.focus(); }, [run]);
  return (
    <section aria-labelledby="back" className="mb-8 rounded-xl border border-edge px-6 py-5"><h2 id="back" ref={heading} tabIndex={-1}>Roll back {v.name}?</h2>
      <Trouble query={plan} />{plan.isPending && <span className="skeleton my-6" aria-label="Loading the plan" />}
      {p && <><dl className="facts my-4"><dt>Runs now</dt><dd><Short of={p.from} /></dd><dt>Goes back to</dt><dd><Short of={p.to} /></dd></dl>
        <ul className="mb-5 grid list-disc gap-2 pl-5">{p.will.map((line) => <li key={line}>{line}</li>)}</ul></>}
      <div className="flex flex-wrap gap-3"><button className="btn btn-main" disabled={!p || start.isPending} onClick={() => start.mutate()}>Roll back</button><button className="btn" onClick={close}>Cancel</button>
        {p?.from.commit && <a className="btn" href={`${v.repo}/compare/${p.to.commit}...${p.from.commit}`} target="_blank" rel="noopener">What you undo <Icon name="out" /></a>}</div>
      <Refused by={start.error} /></section>
  );
}

function Deployments({ of: v }: { of: api.Service }) {
  const query = useQuery(api.runs(v.name)), [to, setTo] = useState<string | null>(null);
  const live = (run: api.Run) => ["create", "release", "rollback"].includes(run.kind) && run.status === "succeeded";
  // Each earlier version once, at its newest run. Not while something else is running
  const back = (run: api.Run) => v.may_manage && v.status === "live" && !query.data?.some((r) => !r.finished_at) && live(run) && run.data.digest !== v.digest && query.data?.find((r) => live(r) && r.data.digest === run.data.digest) === run;
  return <><Trouble query={query} />{to && <Rollback of={v} run={to} close={() => setTo(null)} />}
    {query.isPending && <div aria-busy="true" aria-label="Loading deployments"><span className="skeleton my-6" /><span className="skeleton my-6" /></div>}
    {query.data?.length === 0 && <p className="text-muted">Nothing yet. This service was here before Launchpad. The next push to main shows up here.</p>}
    <ul>{query.data?.map((run) => { const [tone, word, text] = outcome(run); return (
      <li key={run.id} className="event"><div><Status tone={tone}>{word}</Status></div>
        <div className="min-w-0"><Go to={`/runs/${run.id}`} className="mono underline underline-offset-4">{run.data.commit?.slice(0, 7) ?? (run.data.depends_on ? `Needs ${run.data.depends_on.join(", ") || "nothing"}` : run.data.healing !== undefined ? `Protection: ${levelName(run.data.healing)}` : run.data.tests !== undefined ? `Test switches ${run.data.tests ? "on" : "off"}` : "Details")}</Go><p className="text-muted [overflow-wrap:anywhere]">{text}</p></div>
        <div className="flex flex-wrap items-center gap-4 text-sm text-muted"><span><Ago at={run.created_at} />, {run.actor}</span>
          {back(run) && <button className="btn text-text" aria-label={`Roll back to ${run.data.commit?.slice(0, 7)}`} onClick={() => setTo(run.id)}><Icon name="back" />Roll back</button>}{live(run) && run.data.digest === v.digest && query.data?.find((r) => live(r) && r.data.digest === v.digest) === run && <Status tone="good">Live</Status>}</div></li>); })}</ul></>;
}

/** Start a run and go and watch it. */
export function useStart(mutationFn: () => Promise<api.Run>) {
  const client = useQueryClient(), { history } = useRouter();
  return useMutation({ mutationFn, onSuccess: (run) => { client.setQueryData(["run", run.id], run); for (const key of ["services", "runs"]) client.invalidateQueries({ queryKey: [key] }); history.push(`/runs/${run.id}`); } });
}
export const Refused = ({ by }: { by: Error | null }) => by && <p role="alert" className="mt-4"><Status tone="bad"><span className="whitespace-normal">{by.message}</span></Status></p>;

function Dependencies({ of: v }: { of: api.Service }) {
  const query = useQuery(api.services), others = query.data?.filter((o) => o.name !== v.name) ?? [];
  // A name whose service is gone stays in the list, so it can be taken out
  const names = [...new Set([...others.map((o) => o.name), ...v.depends_on])].sort(), [picked, pick] = useState<string[] | null>(null), now = picked ?? v.depends_on;
  const save = useStart(() => api.call<api.Run>(`/services/${v.name}/dependencies`, "PUT", { depends_on: now }));
  if (!v.may_manage) return null;
  return (
    <form className="mb-12 max-w-[640px]" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <fieldset><legend className="text-[22px] font-medium">Which services does {v.name} need?</legend><p className="mt-2 mb-3 text-muted">For the service map, and for finding the real cause when something breaks. Nothing restarts.</p>
        <Trouble query={query} />{query.data && names.length === 0 && <p>There is no other service yet.</p>}
        {names.map((name) => <label key={name} className="flex min-h-11 cursor-pointer items-center gap-3"><input type="checkbox" className="size-5 accent-[var(--ink)]" checked={now.includes(name)} onChange={(e) => pick(e.target.checked ? [...now, name] : now.filter((n) => n !== name))} />{name}{!others.some((o) => o.name === name) && query.data && <span className="text-sm text-muted">doesn't exist any more</span>}</label>)}</fieldset>
      {names.length > 0 && <button className="btn mt-4" disabled={[...now].sort().join() === [...v.depends_on].sort().join() || save.isPending}>Save</button>}<Refused by={save.error} />
    </form>
  );
}

function Settings({ of: v }: { of: api.Service }) {
  const plan = useQuery({ queryKey: ["deletion", v.name], queryFn: () => api.call<{ will: string[] }>(`/services/${v.name}/deletion`) });
  const [typed, type] = useState(""), remove = useStart(() => api.call<api.Run>(`/services/${v.name}`, "DELETE", { confirm: typed }));
  return (
    <><Dependencies of={v} /><form className="max-w-[640px]" onSubmit={(e) => { e.preventDefault(); if (typed === v.name) remove.mutate(); }}>
      <h2>Delete {v.name}</h2><Trouble query={plan} />
      <ul className="mt-4 mb-6 grid list-disc gap-2 pl-5">{plan.data?.will.map((line) => <li key={line} className={line.startsWith("Permanently") ? "font-semibold" : ""}>{line}</li>)}</ul>
      {v.may_manage ? <>
        <label htmlFor="sure" className="mb-2.5 block font-medium">Type <code>{v.name}</code> to confirm</label>
        <input id="sure" className="field mono mb-4" autoComplete="off" value={typed} onChange={(e) => type(e.target.value)} />
        <button className="btn btn-danger" disabled={typed !== v.name || !plan.data || remove.isPending}>Delete {v.name}</button>
        <Refused by={remove.error} />
      </> : <p className="text-muted">Only its owner ({v.owner}) or an admin can delete it.</p>}
    </form></>
  );
}

export function ServicePage() {
  const { name = "", tab = "overview" } = useParams({ strict: false }) as { name?: string; tab?: string };
  const query = useQuery(api.service(name)), { history } = useRouter(), v = query.data;
  if (query.error instanceof api.ApiError && query.error.status === 404) return <><Title text="It may have been deleted. Activity shows what happened.">There is no service named {name}</Title><Go to="/services" className="btn">See my services</Go></>;
  if (!v) return query.isPending ? <div aria-busy="true" aria-label="Loading"><span className="skeleton h-10 w-60" /><span className="skeleton mt-9 h-60" /></div> : <Trouble query={query} />;
  const run = v.latest_run;
  const tabs: Record<string, ReactNode> = { overview: <Overview of={v} />, deployments: <Deployments of={v} />, metrics: <Metrics of={v} />, logs: <Logs name={name} />, protection: <Protection of={v} />, security: <ServiceSecurity of={v} />, settings: <Settings of={v} /> };
  const names = Object.keys(tabs), current = names.includes(tab) ? tab : "overview";
  const path = (t: string) => `/services/${name}${t === "overview" ? "" : `/${t}`}`;
  return (
    <>
      <Trouble query={query} />
      <div className="mb-9 flex flex-wrap items-end justify-between gap-6">
        <div><HealthBadge of={v} /><h1 className="mt-2">{v.name}</h1><p className="mt-2 text-muted">{kindName(v)}{v.health !== "healthy" && v.health_message && `. ${v.health_message}`}</p></div>
        <div className="flex flex-wrap gap-3">
          {run && !run.finished_at && <Go to={`/runs/${run.id}`} className="btn">Watch it</Go>}
          <a className="btn" href={v.repo} target="_blank" rel="noopener">Repo <Icon name="out" /></a>
          {v.url && v.status === "live" && <a className="btn btn-main" href={v.url} target="_blank" rel="noopener">Open {v.name} <Icon name="out" /></a>}
        </div>
      </div>
      {v.failed_build && <div role="status" className="mb-8 flex flex-wrap items-center justify-between gap-4 rounded-xl border border-bad px-5 py-4">
        <div className="min-w-0"><Status tone="bad"><span className="whitespace-normal">The newest build {v.failed_build.ended_with === "cancelled" ? "was cancelled" : "failed"}</span></Status>
          <p className="mt-1.5 max-w-[65ch] text-muted">Commit <code>{v.failed_build.commit.slice(0, 7)}</code> on <code>main</code> was not released. What is live now stays live. GitHub shows what went wrong. Run the build again there, or push a fix.</p></div>
        <a className="btn" href={v.failed_build.url} target="_blank" rel="noopener">See the build <Icon name="out" /></a></div>}
      <div role="tablist" aria-label={v.name} className="tabs mb-8">{names.map((t, i) => (
        <button key={t} role="tab" id={`tab-${t}`} aria-selected={t === current} aria-controls="tab" tabIndex={t === current ? 0 : -1} className="tab capitalize" onClick={() => history.replace(path(t))}
          onKeyDown={(e) => { const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (!step) return; const next = names[(i + step + names.length) % names.length]!; history.replace(path(next)); document.getElementById(`tab-${next}`)?.focus(); }}>{t}</button>
      ))}</div>
      <div id="tab" role="tabpanel" aria-labelledby={`tab-${current}`}>{tabs[current]}</div>
    </>
  );
}
