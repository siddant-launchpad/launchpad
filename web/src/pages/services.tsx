import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import * as api from "../api";
import { levelName } from "./protection";
import { Ago, Go, HealthBadge, Icon, kindIcon, kindName, stores, Title, Trouble } from "../ui";

const FILTERS: [string, (v: api.Service) => boolean][] = [
  ["All", () => true],
  ["Healthy", (v) => v.health === "healthy"],
  ["In progress", (v) => ["launching", "releasing", "rolling back", "being tested", "deleting", "recovering"].includes(v.health)],
  ["Needs attention", (v) => ["unhealthy", "alerting", "unknown", "stuck"].includes(v.health)],
];
const Head = () => <div className="row row-head py-3 text-sm text-muted"><div>Service</div><div>Health</div><div>Version</div><div>Owner</div><div>Last change</div><div /></div>;

function Row({ of: v }: { of: api.Service }) {
  const run = v.latest_run;
  return (
    <li className="row hover:bg-raised">
      <div className="flex min-w-0 items-center gap-3.5">
        <span className="grid size-11 flex-none place-items-center rounded-xl border border-line"><Icon name={kindIcon(v)} /></span>
        <div><Go to={`/services/${v.name}`} className="text-lg font-medium hover:underline">{v.name}</Go><div className="text-sm text-muted">{[kindName(v), stores(v)].filter(Boolean).join(", ")}</div></div>
      </div>
      <div>{run && !run.finished_at ? <Go to={`/runs/${run.id}`} className="hover:underline"><HealthBadge of={v} /></Go> : <HealthBadge of={v} />}<div className="mt-1 pl-7 text-sm text-muted">{v.protection.level ? `${levelName(v.protection.level)}${v.protection.confirmed ? "" : ", not confirmed"}` : "Not protected"}</div></div>
      <div>{v.commit ? <code>{v.commit.slice(0, 7)}</code> : <span className="text-muted">{v.status === "creating" ? "None yet" : "Not known"}</span>}</div>
      <div className="text-sm">{v.owner}</div>
      <div className="text-sm">{run ? <Ago at={run.finished_at ?? run.created_at} /> : "Before Launchpad"}</div>
      <div>{v.url && v.status === "live" && <a className="btn px-4 text-sm" href={v.url} target="_blank" rel="noopener" aria-label={`Open ${v.name} in a new tab`}>Open</a>}</div>
    </li>
  );
}

export function Services() {
  const query = useQuery(api.services), me = useQuery(api.me).data!;
  const [text, setText] = useState(""), [filter, setFilter] = useState(0);
  const all = query.data, may = me.role !== "viewer";
  const shown = all?.filter((v) => FILTERS[filter]![1](v) && v.name.includes(text.trim().toLowerCase()));
  const free = me.max_services - (all?.length ?? 0);
  return (
    <>
      <Title text="Everything that runs, and how it is doing.">My services</Title>
      <Trouble query={query} />
      {query.isPending && (
        <div aria-busy="true" aria-label="Loading services" className="mt-14"><Head />
          {[0, 1].map((i) => <div key={i} className="row"><div className="flex items-center gap-3.5"><span className="size-11 rounded-xl border border-line" /><span className="skeleton w-30" /></div>{[0, 1, 2, 3].map((j) => <span key={j} className="skeleton" />)}<div /></div>)}
        </div>
      )}
      {all?.length === 0 && (
        <div className="grid max-w-[520px] justify-items-start gap-4 py-6">
          <h2>No services yet</h2>
          <p className="text-muted">A service is a small program that runs on its own, like an orders API. The first one takes a few minutes, and you can watch every step.</p>
          {may ? <Go to="/create" className="btn btn-main">Create your first service</Go> : <p>You can look around. An admin can make you a developer, so you can create one.</p>}
        </div>
      )}
      {all && all.length > 0 && <>
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <input type="search" className="field md:max-w-80" placeholder="Search services" aria-label="Search services" value={text} onChange={(e) => setText(e.target.value)} />
          {FILTERS.map(([name], i) => <button key={name} className="chip" aria-pressed={i === filter} onClick={() => setFilter(i)}>{name}</button>)}
        </div>
        <Head />
        <ul>{shown!.map((v) => <Row key={v.name} of={v} />)}</ul>
        {shown!.length === 0 && <p className="px-3 py-8 text-muted">No service matches. Try another word or choose All.</p>}
        <div className="flex flex-wrap items-center justify-between gap-4 px-3 py-5 text-muted">
          <span>{free > 0 ? `${free} of ${me.max_services} places ${free === 1 ? "is" : "are"} free` : `All ${me.max_services} places are taken. Delete a service to make room.`}</span>
          {may && free > 0 && <Go to="/create" className="btn btn-main">Create a service</Go>}
        </div>
      </>}
    </>
  );
}
