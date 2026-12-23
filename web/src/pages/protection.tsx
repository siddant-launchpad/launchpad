import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import * as api from "../api";
import { Status, Trouble } from "../ui";
import { Stories } from "./incidents";
import { Refused, useStart } from "./service";

const LEVELS: [api.Level | null, string, string][] = [
  [null, "Off", "The healer has no rights here and hears nothing."],
  ["watch", "Watch", "Notices and explains. Never changes anything."],
  ["ask", "Ask me", "Finds a fix and waits for your yes, for 12 minutes."],
  ["auto", "Auto-heal", "Runs safe fixes by itself, such as a restart, and checks that they helped."],
];
export const levelName = (level: api.Level | null) => LEVELS.find(([id]) => id === level)![1];

/** Says "Protected" only when the healer itself has confirmed it. */
export function ProtectionBadge({ of: { protection: p } }: { of: api.Service }) {
  if (!p.level) return <Status tone="calm">Not protected</Status>;
  if (!p.confirmed) return <Status tone="warn">{levelName(p.level)}, not confirmed</Status>;
  return <Status tone="good">{p.level === "watch" ? "Watched" : `Protected: ${levelName(p.level)}`}</Status>;
}

const READY: [keyof api.Service["protection"]["readiness"], string, string][] = [
  ["rollout", "Runs as a Rollout", "The healer can only restart Argo Rollouts. Every service from Launchpad is one."],
  ["probes", "Has health checks", "Without them nobody knows when a restarted pod can take requests again. Add livenessProbe and readinessProbe."],
  ["limits", "Has CPU and memory limits", "Without them one leaking service can slow down all others. Set resources.limits."],
  ["metrics", "Its numbers arrive", "Alerts need them. The app has to answer on /metrics, as the starter code does."],
  ["tests", "Can be tested", "Its test switches are off. You can switch them on below."],
];

function Levels({ of: v }: { of: api.Service }) {
  const [picked, pick] = useState<api.Level | null | undefined>(undefined), now = picked === undefined ? v.protection.level : picked;
  const save = useStart(() => api.call<api.Run>(`/services/${v.name}/healing`, "PUT", { level: now }));
  return (
    <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <fieldset disabled={!v.may_manage}><legend className="text-[22px] font-medium">How far may the healer go?</legend>
        <p className="mt-2 mb-4 max-w-[65ch] text-muted">The change is a commit. The healer gets rights in this service only, and loses them when you switch it off. Nothing restarts.</p>
        <div className="grid gap-3 min-[861px]:grid-cols-4">{LEVELS.map(([level, name, text]) => (
          <label key={name} className="option flex gap-3"><input type="radio" name="level" checked={now === level} onChange={() => pick(level)} /><span><span className="block font-medium">{name}</span><span className="text-sm text-muted">{text}</span></span></label>))}</div></fieldset>
      {v.may_manage ? <button className="btn mt-4" disabled={now === v.protection.level || save.isPending}>Save</button> : <p className="mt-4 text-muted">Only its owner ({v.owner}) or an admin can change this.</p>}<Refused by={save.error} />
    </form>
  );
}

function Drill({ of: v }: { of: api.Service }) {
  const worker = v.template === "python-worker", [fault, setFault] = useState(worker ? "stuck" : "errors"), [sure, setSure] = useState(false), safe = v.protection.readiness.tests === true;
  const tests = useStart(() => api.call<api.Run>(`/services/${v.name}/tests`, "PUT", { on: !safe })), start = useStart(() => api.call<api.Run>(`/services/${v.name}/drill`, "POST", { fault }));
  const faults = worker ? [["stuck", "It hangs on a job"]] : [["errors", "Half of the answers are errors"], ["latency", "Every answer takes 2 seconds longer"]];
  const why = !safe ? "First switch the test switches on." : !v.protection.confirmed ? "First switch protection on." : v.health !== "healthy" ? "Only a healthy service can be tested." : null;
  if (!v.may_manage) return null;
  return (
    <section aria-labelledby="drill"><h2 id="drill">Test protection</h2>
      <p className="mt-2 max-w-[65ch] text-muted">Breaks {v.name} for real, and shows live how the healer notices, repairs and checks. Launchpad always switches the fault off at the end. If Launchpad itself stops, the fault ends after 9 minutes.</p>
      <div className="mt-4 flex flex-wrap items-center gap-3">{faults.map(([id, name]) => <button key={id} type="button" className="chip" aria-pressed={fault === id} onClick={() => setFault(id!)}>{name}</button>)}</div>
      {sure ? <div className="mt-4 rounded-xl border border-warn px-5 py-4"><p>For a few minutes, users of {v.name} will notice this.</p><div className="mt-3 flex flex-wrap gap-3"><button className="btn btn-main" disabled={start.isPending} onClick={() => start.mutate()}>Break it now</button><button className="btn" onClick={() => setSure(false)}>Cancel</button></div></div>
        : <div className="mt-4 flex flex-wrap items-center gap-4"><button className="btn" disabled={!!why} onClick={() => setSure(true)}>Test protection</button>{why && <span className="text-muted">{why}</span>}</div>}
      <Refused by={start.error} />
      <p className="mt-6 max-w-[65ch] text-muted">Test switches are {safe ? "on" : "off"}. They need a secret key that only Launchpad has. Changing this starts a new pod, without a break for users.</p>
      <button className="btn mt-3" disabled={tests.isPending} onClick={() => tests.mutate()}>Switch test switches {safe ? "off" : "on"}</button><Refused by={tests.error} /></section>
  );
}

export function Protection({ of: v }: { of: api.Service }) {
  const query = useQuery(api.incidents(v.name)), p = v.protection;
  return (
    <div className="grid gap-12">
      <div><div className="mb-7"><ProtectionBadge of={v} />{p.level && !p.confirmed && p.problem && <p className="mt-1.5 text-muted">{p.problem}</p>}</div><Levels of={v} /></div>
      <section aria-labelledby="ready"><h2 id="ready">Is it ready for that?</h2>
        <ul className="mt-2">{READY.map(([id, name, text]) => { const ok = p.readiness[id]; return <li key={id} className="event"><Status tone={ok ? "good" : ok === false ? "warn" : "calm"}>{ok ? "Yes" : ok === false ? "Not yet" : "Not checked yet"}</Status><div><span className="font-medium">{name}</span>{ok === false && <p className="text-muted">{text}</p>}</div><span /></li>; })}</ul></section>
      <Drill of={v} />
      <section aria-labelledby="stories"><h2 id="stories">Its incidents</h2><Trouble query={query} />{query.data && <Stories of={query.data} empty="None so far." />}</section>
    </div>
  );
}
