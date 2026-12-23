import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams, useRouter } from "@tanstack/react-router";
import { type ReactNode, useState } from "react";
import * as api from "../api";
import { ServiceSecurity } from "./security";
import { Ago, duration, Go, HealthBadge, Icon, kindName, Status, stores, Title, type Tone, Trouble } from "../ui";

export function outcome(run: api.Run): [Tone, string, string] {
  const took = run.finished_at ? duration(Date.parse(run.finished_at) - Date.parse(run.created_at)) : "";
  const what = { create: "First launch", release: "Release", delete: "Delete" }[run.kind];
  if (!run.finished_at) return ["live", `${what} running`, run.status === "undoing" ? "Something failed. Cleaning up." : ""];
  if (run.status === "succeeded") return ["good", what, `Done after ${took}.`];
  if (run.kind === "release") return ["bad", "Release stopped", `The old version kept running. ${run.error ?? ""}`];
  return ["bad", `${what} failed`, run.error ?? run.leftovers.map((l) => l.message).join(" ")];
}

function Overview({ of: v }: { of: api.Service }) {
  return (
    <div className="two"><div><h2 className="mb-3">Running now</h2>
      <dl className="facts">
        <dt>Commit</dt><dd>{v.commit ? <a className="mono underline underline-offset-4" href={`${v.repo}/commit/${v.commit}`} target="_blank" rel="noopener">{v.commit.slice(0, 7)}</a> : v.status === "creating" ? "None yet" : "Not known"}</dd>
        <dt>Image</dt><dd>{v.digest ? <code title={v.digest}>{v.digest.slice(0, 19)}</code> : "None yet"}</dd>
        <dt>Signature</dt><dd>{v.security.signed === null ? (v.digest ? "Being checked" : "Checked before it is deployed") : v.security.signed ? <Status tone="good">Signed by the pipeline</Status> : <Status tone="bad">Not signed by the pipeline</Status>}</dd>
        <dt>Data</dt><dd>{stores(v) ? `${stores(v)}, reachable only by ${v.name}` : "None"}</dd>
        <dt>Owner</dt><dd>{v.owner}</dd>
      </dl></div>
      <div className="glimpse">{v.url ? <><h2>Call it</h2><div className="term">curl {v.url}</div></> : <><h2>Give it work</h2><p>It takes jobs from its own queue, in the Valkey beside it. The README in its repo shows how.</p></>}
        <h2>Change it</h2><div className="term">git clone {v.repo}</div><p className="foot">Push to main, and Launchpad releases it. A version that crashes is stopped, and the old one is put back.</p></div></div>
  );
}

function Deployments({ name }: { name: string }) {
  const query = useQuery(api.runs(name));
  return <><Trouble query={query} />
    {query.isPending && <div aria-busy="true" aria-label="Loading deployments"><span className="skeleton my-6" /><span className="skeleton my-6" /></div>}
    {query.data?.length === 0 && <p className="text-muted">Nothing yet. This service was here before Launchpad. The next push to main shows up here.</p>}
    <ul>{query.data?.map((run) => { const [tone, word, text] = outcome(run); return (
      <li key={run.id} className="event"><div><Status tone={tone}>{word}</Status></div>
        <div className="min-w-0"><Go to={`/runs/${run.id}`} className="mono underline underline-offset-4">{run.data.commit?.slice(0, 7) ?? "Details"}</Go><p className="text-muted [overflow-wrap:anywhere]">{text}</p></div>
        <div className="text-sm text-muted"><Ago at={run.created_at} />, {run.actor}</div></li>); })}</ul></>;
}

function Settings({ of: v }: { of: api.Service }) {
  const plan = useQuery({ queryKey: ["deletion", v.name], queryFn: () => api.call<{ will: string[] }>(`/services/${v.name}/deletion`) });
  const [typed, type] = useState(""), client = useQueryClient(), { history } = useRouter();
  const remove = useMutation({
    mutationFn: () => api.call<api.Run>(`/services/${v.name}`, "DELETE", { confirm: typed }),
    onSuccess: (run) => { client.setQueryData(["run", run.id], run); client.invalidateQueries({ queryKey: ["services"] }); history.push(`/runs/${run.id}`); },
  });
  return (
    <form className="max-w-[640px]" onSubmit={(e) => { e.preventDefault(); if (typed === v.name) remove.mutate(); }}>
      <h2>Delete {v.name}</h2><Trouble query={plan} />
      <ul className="mt-4 mb-6 grid list-disc gap-2 pl-5">{plan.data?.will.map((line) => <li key={line} className={line.startsWith("Permanently") ? "font-semibold" : ""}>{line}</li>)}</ul>
      {v.may_manage ? <>
        <label htmlFor="sure" className="mb-2.5 block font-medium">Type <code>{v.name}</code> to confirm</label>
        <input id="sure" className="field mono mb-4" autoComplete="off" value={typed} onChange={(e) => type(e.target.value)} />
        <button className="btn btn-danger" disabled={typed !== v.name || !plan.data || remove.isPending}>Delete {v.name}</button>
        {remove.error && <p role="alert" className="mt-4"><Status tone="bad"><span className="whitespace-normal">{remove.error.message}</span></Status></p>}
      </> : <p className="text-muted">Only its owner ({v.owner}) or an admin can delete it.</p>}
    </form>
  );
}

export function ServicePage() {
  const { name = "", tab = "overview" } = useParams({ strict: false }) as { name?: string; tab?: string };
  const query = useQuery(api.service(name)), { history } = useRouter(), v = query.data;
  if (query.error instanceof api.ApiError && query.error.status === 404) return <><Title text="It may have been deleted. Activity shows what happened.">There is no service named {name}</Title><Go to="/services" className="btn">See my services</Go></>;
  if (!v) return query.isPending ? <div aria-busy="true" aria-label="Loading"><span className="skeleton h-10 w-60" /><span className="skeleton mt-9 h-60" /></div> : <Trouble query={query} />;
  const run = v.latest_run;
  const tabs: Record<string, ReactNode> = { overview: <Overview of={v} />, deployments: <Deployments name={name} />, security: <ServiceSecurity of={v} />, settings: <Settings of={v} /> };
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
      <div role="tablist" aria-label={v.name} className="tabs mb-8">{names.map((t, i) => (
        <button key={t} role="tab" id={`tab-${t}`} aria-selected={t === current} aria-controls="tab" tabIndex={t === current ? 0 : -1} className="tab capitalize" onClick={() => history.replace(path(t))}
          onKeyDown={(e) => { const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (!step) return; const next = names[(i + step + names.length) % names.length]!; history.replace(path(next)); document.getElementById(`tab-${next}`)?.focus(); }}>{t}</button>
      ))}</div>
      <div id="tab" role="tabpanel" aria-labelledby={`tab-${current}`}>{tabs[current]}</div>
    </>
  );
}
