import type { UseQueryResult } from "@tanstack/react-query";
import { useRouter } from "@tanstack/react-router";
import { type AnchorHTMLAttributes, type KeyboardEvent, type ReactNode, useEffect, useState } from "react";
import { ApiError, type Health, type Service } from "./api";

const PATHS = {
  api: <path d="M7 5 2.5 10 7 15M13 5l4.5 5-4.5 5" />,
  worker: <><rect x="3" y="3" width="14" height="4" rx="1" /><rect x="3" y="9" width="14" height="4" rx="1" /><path d="M5 17h10" /></>,
  list: <path d="M3 5h14M3 10h14M3 15h9" />,
  up: <path d="M3 16C10 16 15 11 16 4M12 7l4-3 2 4.5" />,
  back: <path d="M4 9h8a4 4 0 0 1 0 8H8M7 5 3.5 9 7 13" />,
  bin: <path d="M3.5 6h13M8 6V3.500h4V6M5 6l1 11h8l1-11" />,
  down: <path d="m5 7.5 5 5 5-5" />,
  check: <><circle cx="10" cy="10" r="7.5" /><path d="m6.5 10.2 2.4 2.4 4.6-5" /></>,
  running: <><circle cx="10" cy="10" r="7.5" strokeDasharray="3 3" /><circle cx="10" cy="10" r="2.5" fill="currentColor" /></>,
  waiting: <circle cx="10" cy="10" r="7.5" />,
  skipped: <><circle cx="10" cy="10" r="7.5" /><path d="M6.5 10h7" /></>,
  cross: <><rect x="3" y="3" width="14" height="14" rx="3" /><path d="m7 7 6 6M13 7l-6 6" /></>,
  warn: <path d="M10 3 18 17H2zM10 8.500v4M10 14.700v.1" />,
  theme: <><circle cx="10" cy="10" r="7" /><path d="M10 3a7 7 0 0 1 0 14z" fill="currentColor" /></>,
  out: <path d="M8 4H4v12h12v-4M11 3h6v6M17 3 9 11" />,
  shield: <path d="M10 2.500 16.500 5v5c0 4-2.700 6.500-6.500 7.700C6.200 16.500 3.500 14 3.500 10V5zM7 10l2.200 2.200L13 8.300" />,
  map: <><rect x="2.5" y="7.500" width="5" height="5" rx="1" /><rect x="12.500" y="2.500" width="5" height="5" rx="1" /><rect x="12.500" y="12.500" width="5" height="5" rx="1" /><path d="M7.500 10H10M12.500 5H10v10h2.500" /></>,
  search: <><circle cx="9" cy="9" r="5.5" /><path d="m13 13 4 4" /></>,
};
export type IconName = keyof typeof PATHS;
export const Icon = ({ name, label }: { name: IconName; label?: string }) => (
  <svg className="icon" viewBox="0 0 20 20" role={label ? "img" : undefined} aria-label={label} aria-hidden={!label}>{PATHS[name]}</svg>
);

/** A link inside the website. Opening it in a new tab still works. */
export function Go({ to, onClick, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { to: string }) {
  const { history } = useRouter();
  return <a {...rest} href={history.createHref(to)} onClick={(e) => {
    onClick?.(e);
    if (e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    history.push(to);
  }} />;
}

const TONES = { good: ["text-good", "check"], live: ["text-ink", "running"], warn: ["text-warn", "warn"], bad: ["text-bad", "cross"], calm: ["text-muted", "skipped"] } as const;
export type Tone = keyof typeof TONES;
export const Status = ({ tone, children }: { tone: Tone; children: ReactNode }) => (
  <span className={`status ${TONES[tone][0]}`}><Icon name={TONES[tone][1]} />{children}</span>
);
const HEALTH: Record<Health, [Tone, string]> = {
  healthy: ["good", "Healthy"], alerting: ["bad", "Alert firing"], "rolling back": ["live", "Rolling back"], "being tested": ["live", "Being tested"], launching: ["live", "Launching"], releasing: ["live", "Releasing"], deleting: ["warn", "Deleting"],
  recovering: ["warn", "Recovering"], unhealthy: ["bad", "Unhealthy"], unknown: ["warn", "Unknown"], stuck: ["bad", "Cleanup needed"],
};
export const HealthBadge = ({ of }: { of: Service }) => <Status tone={HEALTH[of.health][0]}>{HEALTH[of.health][1]}</Status>;

/** Why a run failed, without the name of the step that the backend puts in front */
export const reason = (error?: string | null) => (error ?? "").replace(/^\w+: /, "");
export const kindName = (v: Service) => (v.template === "python-api" ? "Python API" : "Background worker");
export const kindIcon = (v: Service): IconName => (v.template === "python-api" ? "api" : "worker");
export const stores = (v: Service) => [v.postgres && "Postgres", v.valkey && "Valkey"].filter(Boolean).join(" and ");

export function duration(ms: number) {
  const s = Math.max(0, ms / 1000);
  return s < 60 ? `${s.toFixed(1)} s` : `${Math.floor(Math.round(s) / 60)} min ${Math.round(s) % 60} s`;
}
export const lasted = (x: { started_at: string | null; finished_at: string | null }, now: number) =>
  x.started_at ? duration((x.finished_at ? Date.parse(x.finished_at) : now) - Date.parse(x.started_at)) : "";

const WORDS = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
export function Ago({ at }: { at: string }) {
  const now = useNow(30_000), s = (Date.parse(at) - now) / 1000;
  const [n, unit] = -s < 60 ? [0, "minute" as const] : -s < 3600 ? [s / 60, "minute" as const] : -s < 86400 ? [s / 3600, "hour" as const] : [s / 86400, "day" as const];
  return <time dateTime={at} title={new Date(at).toLocaleString()}>{n ? WORDS.format(Math.round(n), unit) : "just now"}</time>;
}
export function useNow(every: number, on = true) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    if (!on) return;
    const timer = setInterval(() => setNow(Date.now()), every);
    return () => clearInterval(timer);
  }, [every, on]);
  return now;
}

/** What to say when a page's data can't be read. Old data stays on the page, marked as old. */
export function Trouble({ query }: { query: Pick<UseQueryResult, "error" | "data" | "dataUpdatedAt" | "refetch"> }) {
  if (!query.error) return null;
  const offline = query.error instanceof ApiError && query.error.status === 0;
  return (
    <div role="alert" className="mb-5 flex flex-wrap items-start justify-between gap-4 rounded-xl border border-line px-6 py-5">
      <div>
        <Status tone={offline ? "warn" : "bad"}>{offline ? "No connection to Launchpad" : "Launchpad could not answer"}</Status>
        <p className="mt-1.5 max-w-[65ch] text-muted">
          {offline ? <>Your services keep running without it. Is the cluster on? Try <code>make up</code>.</> : query.error.message}
          {query.data !== undefined && <> This page shows what it knew <Ago at={new Date(query.dataUpdatedAt).toISOString()} />, and keeps trying.</>}
        </p>
      </div>
      <button className="btn" onClick={() => query.refetch()}>Try again</button>
    </div>
  );
}

export const Title = ({ children, text, side }: { children: ReactNode; text?: ReactNode; side?: ReactNode }) => (
  <div className="mb-9 flex flex-wrap items-end justify-between gap-6">
    <div><h1>{children}</h1>{text && <p className="mt-2 max-w-[60ch] text-muted">{text}</p>}</div>{side}
  </div>
);

/** "Explain before the click": hovering or focusing an entry shows its glimpse. Arrow keys move between entries. */
export function useExplain(count: number) {
  const [on, setOn] = useState(0);
  const entry = (i: number) => ({
    "data-on": i === on, onPointerEnter: () => setOn(i), onFocus: () => setOn(i),
    onKeyDown: (e: KeyboardEvent<HTMLElement>) => {
      const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
      if (!step) return;
      e.preventDefault();
      e.currentTarget.closest("[data-explain]")?.querySelectorAll<HTMLElement>("[data-on]")[(i + step + count) % count]?.focus();
    },
  });
  return [Math.min(on, count - 1), entry] as const;
}
export const Glimpse = ({ id, children }: { id: string; children: ReactNode }) => <div className="glimpse"><div className="slide" key={id}>{children}</div></div>;
