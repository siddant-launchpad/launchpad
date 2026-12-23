import type { ReactNode } from "react";
import type { Activity, Service } from "./api";
import { Ago, HealthBadge, Icon, kindName, stores } from "./ui";

const Queue = ({ done }: { done?: boolean }) => (
  <div className="flex h-13 flex-1 items-center gap-1.5 rounded-[10px] border border-line px-3">
    {Array.from({ length: done ? 2 : 3 }, (_, i) => <i key={i} className={`size-5 rounded-[5px] ${done ? "border-2 border-good" : "bg-ink"}`} />)}
  </div>
);
const Pods = ({ share }: { share: number }) => (
  <div className="grid grid-cols-[44px_1fr] items-center gap-2.5 text-sm" aria-hidden>
    New<div className="bar"><i className="bg-ink" style={{ width: `${share}%` }} /></div>
    Old<div className="bar"><i className="bg-good" style={{ width: `${100 - share}%` }} /></div>
  </div>
);

/** What an option does, before you click it. Numbers come from the recorded runs in docs/evidence/phase2. */
export const WHAT: Record<"api" | "worker" | "launch" | "release" | "undo" | "remove", ReactNode> = {
  api: <><h2>An HTTP service with its own address</h2>
    <div className="term"><span className="text-muted">GET</span> http://payments.localhost<br />{'{"service":"payments"}'}</div>
    <p>FastAPI starter code with tests, health checks, metrics and JSON logs. Add a Postgres if it needs to remember things.</p>
    <p className="foot">Best for anything a browser or another service calls.</p></>,
  worker: <><h2>Takes jobs from a queue, one by one</h2>
    <div className="flex items-center gap-3.5" aria-hidden><Queue /><Icon name="up" /><Queue done /></div>
    <p>It has no address of its own. Its queue lives in a Valkey that comes with it.</p>
    <p className="foot">Best for emails, reports and anything slow.</p></>,
  launch: <><h2>One form, seven real steps</h2>
    <p>You choose a template and a name. Launchpad makes the repo, follows the build, checks the signature and deploys.</p>
    <dl className="pairs"><dt>One recorded launch</dt><dd>163 s</dd><dt>Another, its worker killed in every step</dt><dd>205 s, and live</dd></dl>
    <p className="foot">If a step fails for good, only what this launch made is removed.</p></>,
  release: <><h2>A new version proves itself first</h2><Pods share={25} />
    <p>Push to main. A part of the traffic goes to the new version, and the rest follows if it behaves.</p>
    <p className="foot">In a recorded release, 0 of 611 requests failed.</p></>,
  undo: <><h2>A bad version is stopped</h2><Pods share={0} />
    <p>If the new version crashes, the traffic stays on the old one, and Launchpad puts the old version back in Git. For a fault that shows later, there is a Rollback button.</p>
    <p className="foot">In a recorded bad release, 0 of 691 requests failed.</p></>,
  remove: <><h2>Says what you lose, before you lose it</h2>
    <ul className="grid list-disc gap-2 pl-5"><li>The service and its namespace stop.</li><li>Its stored data is deleted for good.</li><li>The GitHub repo is archived, not deleted.</li></ul>
    <p className="foot">You type the name to confirm.</p></>,
};

export const OneService = ({ of: v }: { of: Service }) => (
  <><HealthBadge of={v} /><h2>{v.name}</h2>
    <dl className="pairs">
      <dt>Type</dt><dd>{kindName(v)}{stores(v) && ` with ${stores(v)}`}</dd>
      {v.commit && <><dt>Version</dt><dd><code>{v.commit.slice(0, 7)}</code></dd></>}
      {v.url && <><dt>Address</dt><dd><code>{v.url.replace("http://", "")}</code></dd></>}
    </dl>
    {v.health_message && <p>{v.health_message}</p>}<p className="foot">Owner: {v.owner}</p></>
);

export const AllServices = ({ services, max }: { services: Service[]; max: number }) => (
  <><h2>{services.length} of {max} places used</h2>
    {services.length ? <dl className="pairs">{services.map((v) => <div key={v.name} className="contents"><dt>{v.name}</dt><dd><HealthBadge of={v} /></dd></div>)}</dl> : <p>Nothing runs here yet.</p>}
    <p>Search, filter and open every service from one list.</p><p className="foot">The limit protects the laptop's memory.</p></>
);

export const Needs = ({ services }: { services: Service[] }) => (
  <><h2>Who needs whom</h2>
    {services.length ? <dl className="pairs">{services.map((v) => <div key={v.name} className="contents"><dt>{v.name}</dt><dd>{[...v.depends_on, stores(v)].filter(Boolean).join(", ") || "Nothing else"}</dd></div>)}</dl> : <p>Nothing runs here yet.</p>}
    <p>When something breaks, start at the right end of the arrows.</p><p className="foot">With the live health of each service.</p></>
);

export const Recent = ({ title, foot, entries }: { title: string; foot: string; entries: Activity[] }) => (
  <><h2>{title}</h2>
    {entries.length ? <ul>{entries.slice(0, 3).map((a) => <li key={a.id} className="flex justify-between gap-3 border-b border-line py-2.5 text-[15px]"><span>{a.service}, {a.action.split(" ")[1] ?? "started"}</span><span className="text-muted"><Ago at={a.at} /></span></li>)}</ul> : <p>Nothing yet.</p>}
    <p className="foot">{foot}</p></>
);
