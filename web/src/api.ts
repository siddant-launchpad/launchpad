import { queryOptions, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

export type Step = { name: string; status: "waiting" | "running" | "done" | "failed" | "skipped"; attempts: number; message: string | null; started_at: string | null; finished_at: string | null };
export type Part = { name: string; job: string; status: Step["status"]; started_at: string | null; finished_at: string | null };
export type Run = {
  id: string; service: string; kind: "create" | "release" | "rollback" | "settings" | "drill" | "delete"; status: "running" | "undoing" | "succeeded" | "undone" | "failed";
  actor: string; error: string | null; leftovers: { step: string; message: string }[]; data: { commit?: string; digest?: string; build_url?: string; depends_on?: string[]; healing?: Level | null; tests?: boolean; outcome?: string };
  created_at: string; finished_at: string | null; parts: Part[]; steps: Step[];
  /** Only in the public demo: the service whose launch is being replayed. */
  recorded?: string;
};
export type Health = "healthy" | "alerting" | "launching" | "releasing" | "rolling back" | "being tested" | "deleting" | "recovering" | "unhealthy" | "unknown" | "stuck";
export type Level = "watch" | "ask" | "auto";
/** `confirmed`: the healer itself says so. Per readiness check: true, false, or null while it is not checked yet. */
export type Protection = { level: Level | null; confirmed: boolean; problem: string | null; readiness: Record<"rollout" | "probes" | "limits" | "metrics" | "tests", boolean | null> };
/** Something in the cluster that Launchpad didn't create. `only_watch` says why it can have no higher level. */
export type App = { namespace: string; name: string; kind: string; wanted: string | null; level: Level | null; confirmed: boolean; problem: string | null; only_watch: string | null; readiness: Record<"rollout" | "probes" | "limits" | "metrics", boolean> };
export type Preview = {
  service: string; number: number; title: string; author: string; commit: string; state: "waiting" | "building" | "failed" | "starting" | "ready" | "broken" | "ended"; message: string | null;
  created_at: string; ready_at: string | null; ends_at: string | null; url: string | null; pull_request: string; may_end: boolean;
};
export type IncidentEvent = { ts: number; event: string; on?: string; runbook?: string; cause?: string; by?: string; reason?: string; why?: string; error?: string; jobs?: number };
export type Incident = {
  id: string; started: number; alert: string; service: string; state: "looking" | "waiting" | "repairing" | "healed" | "asking" | "needs_human" | "over" | "rejected";
  approval: { id: string; runbook: string; expires: number } | null; may_answer: boolean; events: IncidentEvent[];
};
export type Alert = { name: string; severity: string; since: string; summary: string; store: string | null };
/** Per check: true, false, or null while it is not checked yet. */
export type Security = { signed: boolean | null; scanned: boolean | null; sbom: boolean | null; packages: number | null; limits: boolean | null; probes: boolean | null; locked: boolean | null };
export type Service = {
  name: string; template: "python-api" | "python-worker"; postgres: boolean; valkey: boolean; owner: string; status: string; health: Health;
  health_message: string | null; may_manage: boolean; commit: string | null; digest: string | null; created_at: string; url: string | null; repo: string;
  security: Security; protection: Protection; depends_on: string[]; alerts: Alert[] | null; latest_run: Run | null;
  /** The newest build on main, if it failed. */
  failed_build?: { commit: string; url: string; ended_with: string } | null;
};
/** One chart. `line` is where trouble starts. A null means that nothing was measured then. */
export type Chart = { title: string; unit: "per second" | "share" | "seconds" | "count" | "bytes"; values: (number | null)[]; line: { name: string; value: number | null } | null };
export type Metrics = { times: number[]; charts: Chart[]; goal: { objective: number | null; left: number | null } };
export type Line = { id: string; at: number; pod: string; level: string | null; message: string; more: Record<string, unknown> };
export type Activity = { id: number; at: string; actor: string; action: string; service: string; detail: { error?: string | null; leftovers?: Run["leftovers"]; run?: string } };
export type Me = { login: string; role: "viewer" | "developer" | "admin"; max_services: number; org: string; /** {} is the name */ service_url: string; /** Shown on every page. `make try` says there that it is simulated. */ notice?: string };

export class ApiError extends Error {
  constructor(readonly status: number, message: string) { super(message); }
}

/** The public demo on GitHub Pages. In the real build this is false, and nothing of the demo is in it. */
export const DEMO = import.meta.env.MODE === "demo";

/** Status 0 means that no answer came at all. */
export async function call<T>(path: string, method = "GET", body?: object): Promise<T> {
  if (DEMO) return (await import("./demo")).answer<T>(path, method, body);
  let answer: Response;
  try {
    answer = await fetch(`/api${path}`, { method, headers: body && { "Content-Type": "application/json" }, body: body && JSON.stringify(body) });
  } catch {
    throw new ApiError(0, "No connection to Launchpad.");
  }
  const json = answer.headers.get("content-type")?.includes("json");
  const content = json ? await answer.json() : await answer.text();
  if (answer.ok) return content as T;
  const detail = json && content.detail;
  const text = Array.isArray(detail) ? detail.map((d: { msg: string }) => d.msg.replace(/^Value error, /, "")).join(" ") : detail;
  throw new ApiError(answer.status, text || `Launchpad answered with error ${answer.status}.`);
}

const often = { refetchInterval: 5_000 };
export const me = queryOptions({ queryKey: ["me"], queryFn: () => call<Me>("/auth/me") });
export const services = queryOptions({ queryKey: ["services"], queryFn: () => call<Service[]>("/services"), ...often });
export const activity = queryOptions({ queryKey: ["activity"], queryFn: () => call<Activity[]>("/activity"), ...often });
export const service = (name: string) => queryOptions({ queryKey: ["services", name], queryFn: () => call<Service>(`/services/${encodeURIComponent(name)}`), ...often });
export const runs = (name: string) => queryOptions({ queryKey: ["runs", name], queryFn: () => call<Run[]>(`/services/${encodeURIComponent(name)}/runs`), ...often });
export const metrics = (name: string, hours: number) => queryOptions({ queryKey: ["metrics", name, hours], queryFn: () => call<Metrics>(`/services/${encodeURIComponent(name)}/metrics?hours=${hours}`), refetchInterval: 15_000 });
export const logs = (name: string, ask: { search: string; problems: boolean; hours: number }) => queryOptions({ queryKey: ["logs", name, ask], queryFn: () => call<Line[]>(`/services/${encodeURIComponent(name)}/logs?${new URLSearchParams({ search: ask.search, problems: String(ask.problems), hours: String(ask.hours) })}`), ...often });
export const incidents = (service?: string) => queryOptions({ queryKey: ["incidents", service], queryFn: () => call<Incident[]>(service ? `/incidents?service=${encodeURIComponent(service)}` : "/incidents"), ...often });
export const apps = queryOptions({ queryKey: ["apps"], queryFn: () => call<App[]>("/apps"), ...often });
export const previews = queryOptions({ queryKey: ["previews"], queryFn: () => call<Preview[]>("/previews"), ...often });
export const jobLog = (id: string, job: string) => queryOptions({ queryKey: ["log", id, job], queryFn: () => call<string>(`/runs/${id}/log/${job}`) });

/** A run that keeps itself up to date over Server-Sent Events. It reconnects when the connection drops. */
export function useRun(id: string) {
  const client = useQueryClient();
  const query = useQuery({ queryKey: ["run", id], queryFn: () => call<Run>(`/runs/${encodeURIComponent(id)}`) });
  const [cut, setCut] = useState(false), [attempt, setAttempt] = useState(0);
  const follow = query.data !== undefined && !query.data.finished_at;
  useEffect(() => {
    if (!follow) return;
    if (DEMO) {
      const timer = setInterval(async () => client.setQueryData(["run", id], await call<Run>(`/runs/${id}`)), 250);
      return () => clearInterval(timer);
    }
    let again = 0;
    const events = new EventSource(`/api/runs/${encodeURIComponent(id)}/events`);
    events.onopen = () => setCut(false);
    events.onerror = () => {
      setCut(true);
      if (events.readyState !== EventSource.CLOSED) return; // the browser tries again by itself
      // Refused: signed out, or the API is restarting. The browser gives up here, so we try again.
      client.invalidateQueries({ queryKey: ["me"] });
      again = window.setTimeout(() => setAttempt((n) => n + 1), 3_000);
    };
    events.onmessage = (message) => {
      const run = JSON.parse(message.data) as Run;
      client.setQueryData(["run", id], run);
      if (run.finished_at) {
        events.close();
        for (const key of ["services", "runs", "activity"]) client.invalidateQueries({ queryKey: [key] });
      }
    };
    return () => { clearTimeout(again); events.close(); };
  }, [id, follow, client, attempt]);
  return { ...query, cut: cut && follow };
}
