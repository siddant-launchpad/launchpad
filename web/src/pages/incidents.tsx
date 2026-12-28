import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearch } from "@tanstack/react-router";
import { useState } from "react";
import * as api from "../api";
import { Ago, duration, Go, Status, Title, type Tone, Trouble } from "../ui";

const ALERTS: Record<string, string> = {
  ServiceHighErrorRate: "Too many requests fail", ServiceHighLatency: "It answers too slowly", ServiceQueueStuck: "Jobs wait and none finishes", ServiceDown: "No pod is ready",
  ServiceCrashLooping: "It keeps crashing", ServiceOutOfMemory: "It ran out of memory", ServiceStoreDown: "Its database or queue is down",
};
export const FIXES: Record<string, string> = { "restart-service": "restart it", "restart-worker-requeue": "put the stuck job back and restart it", "scale-up": "add one more pod", "abort-rollout": "stop the new version" };
const STATES: Record<api.Incident["state"], [Tone, string]> = {
  looking: ["live", "Looking"], waiting: ["live", "Waiting"], repairing: ["live", "Repairing"], healed: ["good", "Healed"], asking: ["warn", "Asks you"],
  needs_human: ["warn", "Needs a human"], rejected: ["calm", "Turned down"], over: ["calm", "Over"],
};
const short = (service: string) => { const [space, name] = service.split("/"); return space === `svc-${name}` ? name! : service; };

/** One line of the story, or null for what a reader doesn't need. */
function tell(e: api.IncidentEvent): string | null {
  const fix = FIXES[e.runbook ?? ""] ?? e.runbook;
  switch (e.event) {
    case "alert_received": return "Prometheus raised the alert.";
    case "waiting_for": return `The cause is ${short(e.cause ?? "")}. This service is healthy itself, so it is left alone.`;
    case "waiting_out": return e.on === "repair" ? "Another repair of this service is already running, so it waits for that one." : "A new version is on trial. Argo Rollouts settles that by itself, so the healer waits.";
    case "resolved": return `Well again, because ${e.by?.replace(/svc-[^/]+\//, "")}.`;
    case "approval_requested": return `The fix would be to ${fix}. It asks first.`;
    case "approved": return `${e.by ?? "Somebody"} said yes.`;
    case "rejected": return `${e.by ?? "Somebody"} said no.`;
    case "approval_expired": return `The question ended: ${e.reason}. Nothing was done.`;
    case "action_started": return `Decided to ${fix}.`;
    case "requeued": return `Put ${e.jobs} stuck ${e.jobs === 1 ? "job" : "jobs"} back in the queue.`;
    case "action_done": return "Done. Now it checks whether that helped.";
    case "verified": return "Verified: the alert stayed clear for a minute.";
    case "verify_failed": return "That didn't help.";
    case "action_failed": return `The fix failed: ${e.error}`;
    case "stopped": return `Stopped right before acting: ${e.reason}.`;
    case "blocked": return `Not done: ${e.reason}.`;
    case "left_alone": return e.why ?? null;
    case "no_runbook": return "It knows no fix for this alert.";
    case "alert_ended": return "The alert ended, without a repair by the healer.";
    default: return null;
  }
}

function Question({ of: i }: { of: api.Incident }) {
  const client = useQueryClient(), send = useMutation({ mutationFn: (approve: boolean) => api.call<{ result: string }>(`/approvals/${i.approval!.id}`, "POST", { approve }), onSettled: () => client.invalidateQueries({ queryKey: ["incidents"] }) });
  const stopped = send.data && !["approved", "rejected"].includes(send.data.result) && <p role="alert" className="mt-3"><Status tone="warn"><span className="whitespace-normal">The healer did not do it: {send.data.result}</span></Status></p>;
  if (!i.approval) return stopped || null;
  return (
    <div className="mt-4 rounded-xl border border-warn px-5 py-4"><p>May it {FIXES[i.approval.runbook] ?? i.approval.runbook}? The question ends at {new Date(i.approval.expires * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}.</p>
      {i.may_answer ? <div className="mt-3 flex flex-wrap gap-3"><button className="btn btn-main" disabled={send.isPending} onClick={() => send.mutate(true)}>Yes, do it</button><button className="btn" disabled={send.isPending} onClick={() => send.mutate(false)}>No</button></div>
        : <p className="mt-1 text-muted">Only the owner of this service or an admin can answer.</p>}
      {send.error && <p role="alert" className="mt-3"><Status tone="bad"><span className="whitespace-normal">{send.error.message}</span></Status></p>}</div>
  );
}

const SHORT = 12;
export function Stories({ of: every, empty, open: unfold }: { of: api.Incident[]; empty: string; open?: boolean }) {   // open: one story to read, with times counted from its start
  const [all, setAll] = useState(false), of = all ? every : every.slice(0, SHORT);
  if (of.length === 0) return <p className="py-6 text-muted">{empty}</p>;
  return (
    <><ul>{of.map((i) => { const [tone, word] = STATES[i.state] ?? ["calm", i.state], open = unfold || ["asking", "looking", "waiting", "repairing"].includes(i.state); return (
      <li key={i.id} className="border-b border-line py-4"><details open={open || undefined}>
        <summary className="grid min-h-11 cursor-pointer items-center gap-x-6 gap-y-1 min-[861px]:grid-cols-[190px_1fr_auto]"><Status tone={tone}>{word}</Status>
          <span><b className="font-medium">{short(i.service)}</b>: {ALERTS[i.alert] ?? i.alert}</span>{!unfold && <span className="text-sm text-muted"><Ago at={new Date(i.started * 1000).toISOString()} /></span>}</summary>
        <ol className="story">{i.events.map((e, n) => { const text = tell(e); return text && <li key={n}><span className="text-sm text-muted tabular-nums">{n === 0 && !unfold ? new Date(e.ts * 1000).toLocaleTimeString() : `+${duration((e.ts - i.started) * 1000)}`}</span><span>{text}</span></li>; })}</ol>
        <Question of={i} /></details></li>); })}</ul>
      {of.length < every.length && <button className="btn mt-5" onClick={() => setAll(true)}>Show all {every.length}</button>}</>
  );
}

export function IncidentsPage() {
  const query = useQuery(api.incidents()), service = (useSearch({ strict: false }) as { service?: string }).service;
  const shown = query.data?.filter((i) => !service || short(i.service) === service);
  return (
    <>
      <Title text="What the healer noticed in protected services, what it found out, and what it did." side={service && <Go to="/incidents" className="btn">Show all services</Go>}>{service ? `Incidents of ${service}` : "Incidents"}</Title>
      <Trouble query={query} />
      {api.DEMO && <p className="mb-5">From the healer's real tests: faults set off on purpose, one after another. <Go to="/tour/healed" className="underline underline-offset-4">See one repair, explained</Go></p>}
      {query.isPending && <div aria-busy="true" aria-label="Loading incidents">{[0, 1, 2].map((n) => <span key={n} className="skeleton my-8" />)}</div>}
      {shown && <Stories of={shown} empty="No incidents. Only services with protection switched on show up here. You find the switch on a service's page, under Protection." />}
    </>
  );
}

export function IncidentsGlimpse() {
  const latest = useQuery(api.incidents()).data?.slice(0, 3) ?? [];
  return (
    <><h2>What the healer did</h2>{latest.length === 0 ? <p>From the alert to the fix, and whether it really helped.</p>
      : <ul className="mt-3 grid gap-2.5">{latest.map((i) => <li key={i.id}><b className="font-medium">{short(i.service)}</b>: {(STATES[i.state]?.[1] ?? i.state).toLowerCase()}, <Ago at={new Date(i.started * 1000).toISOString()} /></li>)}</ul>}
      <p className="foot">It works by itself, also while this website is off.</p></>
  );
}
