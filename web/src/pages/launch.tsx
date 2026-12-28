import { useQuery } from "@tanstack/react-query";
import { useParams } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import * as api from "../api";
import { Curve, stepName, stepText } from "../curve";
import { duration, Go, Icon, type IconName, lasted, reason, Status, Title, Trouble, useNow } from "../ui";

const CLEANUPS = ["remove_gitops", "wait_gone", "remove_repo", "restore"];
const ICONS: Record<api.Step["status"], IconName> = { waiting: "waiting", running: "running", done: "check", failed: "cross", skipped: "skipped" };
const COLOURS: Record<api.Step["status"], string> = { waiting: "", running: "text-ink", done: "text-good", failed: "text-bad", skipped: "" };
const Mark = ({ of }: { of: api.Step["status"] }) => <span className={COLOURS[of]}><Icon name={ICONS[of]} label={of} /></span>;

export function title(run: api.Run) {
  const now = { create: "Launching", release: "Releasing", rollback: "Rolling back", settings: "Changing", drill: "Testing the protection of", delete: "Deleting" }[run.kind];
  const done = { create: "is live", release: "has a new version", rollback: "is rolled back", settings: "is changed", drill: "passed its protection test", delete: "is deleted" }[run.kind];
  const what = { create: "launch", release: "release", rollback: "rollback", settings: "change", drill: "protection test", delete: "" }[run.kind];
  if (run.status === "running") return `${now} ${run.service}`;
  if (run.status === "undoing") return `Undoing the ${what} of ${run.service}`;
  if (run.status === "succeeded") return `${run.service} ${done}`;
  return run.kind === "delete" ? `${run.service} is not fully deleted` : `The ${what} of ${run.service} failed`;
}

function JobLog({ run }: { run: api.Run }) {
  const jobs = [["test", "Test log"], ["image", "Build log"]] as const;
  const ended = (job: string) => { const parts = run.parts.filter((p) => p.job === job); return parts.length > 0 && parts.every((p) => ["done", "failed", "skipped"].includes(p.status)); };
  const [picked, pick] = useState<string | null>(null);
  const job = picked ?? (ended("image") && run.parts.some((p) => p.job === "image" && p.status !== "skipped") ? "image" : "test");
  const log = useQuery({ ...api.jobLog(run.id, job), enabled: ended(job), retry: 3, retryDelay: 4_000 });
  const box = useRef<HTMLPreElement>(null);
  useEffect(() => { box.current?.scrollTo(0, box.current.scrollHeight); }, [log.data]);
  return (
    <>
      <div className="mb-3 flex gap-2">{jobs.map(([id, name]) => <button key={id} className="chip text-sm" aria-pressed={job === id} onClick={() => pick(id)}>{name}</button>)}</div>
      <pre ref={box} className="log" tabIndex={0} aria-label="Log">{log.data ?? <span className="font-sans text-[15px] text-muted">
        {!ended(job) ? "GitHub gives out this log when the job has ended. Until then, the steps show what is happening." : log.error ? log.error.message : "Fetching the log"}</span>}</pre>
    </>
  );
}

export function Launch() {
  const { id = "" } = useParams({ strict: false }) as { id?: string }, query = api.useRun(id), run = query.data;
  const now = useNow(200, !!run && !run.finished_at), [picked, pick] = useState<string | null>(null);
  if (!run) return query.isPending ? <div aria-busy="true" aria-label="Loading"><span className="skeleton h-10 w-80" /><span className="skeleton mt-9 h-60" /></div> : <Trouble query={query} />;
  const forward = ["delete", "drill"].includes(run.kind) ? run.steps.filter((s, i) => run.steps.findIndex((x) => x.name === s.name) === i) : run.steps.filter((s) => !CLEANUPS.includes(s.name));
  const cleanup = run.steps.filter((s) => !forward.includes(s));
  const current = run.steps.find((s) => s.status === "running") ?? run.steps.find((s) => s.status === "waiting");
  const shown = run.steps.find((s) => s.name === picked) ?? run.steps.find((s) => s.status === "failed") ?? current ?? run.steps.at(-1)!;
  const row = (s: api.Step) => (
    <li key={s.name}>
      <button className={`step ${["waiting", "skipped"].includes(s.status) ? "" : "text-text"}`} data-on={s === shown} onPointerEnter={() => pick(s.name)} onPointerLeave={() => pick(null)} onFocus={() => pick(s.name)} onBlur={() => pick(null)}>
        <Mark of={s.status} /><span>{stepName(s.name)}</span><span className="text-sm tabular-nums">{lasted(s, now)}</span></button>
      {s.name === "build" && run.parts.length > 0 && <ul className="flex flex-wrap gap-x-4 gap-y-1.5 pb-2.5 pl-11.5 text-sm">{run.parts.map((p) => <li key={p.name} className="flex items-center gap-1.5 [&_.icon]:size-4"><Mark of={p.status} />{p.name}</li>)}</ul>}
    </li>
  );
  return (
    <>
      <Title text={run.recorded ? `A replay, 8 times faster, of the real launch of ${run.recorded} on 24 December 2026. Only the name is yours: the steps, times and logs are the recorded ones.` : run.finished_at ? `Started by ${run.actor}.` : "You can close or refresh this page. The work goes on without it."}
        side={<div className="text-[40px] leading-none tracking-tight tabular-nums">{duration((run.finished_at ? Date.parse(run.finished_at) : now) - Date.parse(run.created_at))}</div>}>{title(run)}</Title>
      {query.cut && <p role="status" className="mb-4"><Status tone="warn">Connection lost. Trying to reconnect.</Status></p>}
      <Curve flat={0.55} points={forward.map((s) => ({ name: stepName(s.name), status: s.status, time: s.status === "waiting" ? "" : lasted(s, now) }))} />
      <div className="mt-4 grid gap-10 min-[861px]:grid-cols-[1fr_1.4fr]">
        <div><ol>{forward.map(row)}</ol>{cleanup.length > 0 && <><h2 className="mt-5 mb-1 px-3 text-base">Cleaning up</h2><ol>{cleanup.map(row)}</ol></>}</div>
        <div className="min-w-0">
          {run.error && <div role="alert" className="mb-5 rounded-xl border border-bad px-5 py-4"><Status tone="bad">{stepName(run.error.split(":")[0]!)} failed</Status>
            <p className="mt-1.5 [overflow-wrap:anywhere]">{reason(run.error)}</p>
            {run.finished_at && run.leftovers.length === 0 && <p className="mt-1.5 text-muted">{{ create: "Everything this launch made was cleaned up.", release: "The old version kept running.", rollback: "The version from before the rollback is in Git again.", settings: "The settings from before are in Git again.", drill: "The fault is switched off again.", delete: "" }[run.kind]}</p>}</div>}
          {run.data.outcome && <p className="mb-5 rounded-xl border border-good px-5 py-4">{run.data.outcome}</p>}
          {run.leftovers.length > 0 && <div role="alert" className="mb-5 rounded-xl border border-warn px-5 py-4"><Status tone="warn">Left over, to remove by hand</Status>
            <ul className="mt-1.5 list-disc pl-5 [overflow-wrap:anywhere]">{run.leftovers.map((l) => <li key={l.step}>{l.message}</li>)}</ul></div>}
          <p className="min-h-18"><b className="font-medium">{stepName(shown.name)}.</b> <span className="text-muted">{stepText(shown.name)}</span>
            {shown.status === "running" && shown.message && <span className="mt-1 block text-sm [overflow-wrap:anywhere]">{shown.message}</span>}</p>
          {["create", "release"].includes(run.kind) && <JobLog run={run} />}
          <div className="mt-5 flex flex-wrap gap-3">
            {run.finished_at && run.status === "succeeded" && run.kind !== "delete" && <Go to={`/services/${run.recorded ?? run.service}${run.kind === "drill" || run.data.healing !== undefined || run.data.tests !== undefined ? "/protection" : ""}`} className="btn btn-main">See {run.recorded ? `${run.recorded}, the recorded service` : run.service}</Go>}
            {run.finished_at && run.kind === "create" && run.status !== "succeeded" && <Go to="/create" className="btn btn-main">Try again with a new form</Go>}
            {run.finished_at && run.kind === "delete" && <Go to="/services" className="btn btn-main">Back to my services</Go>}
            {run.data.build_url && <a className="btn" href={run.data.build_url} target="_blank" rel="noopener">Build on GitHub <Icon name="out" /></a>}
          </div>
        </div>
      </div>
    </>
  );
}
