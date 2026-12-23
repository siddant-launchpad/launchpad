import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import * as api from "../api";
import { Go, Status, Title, Trouble } from "../ui";
import { levelName } from "./protection";

const MISSING: Record<string, string> = { rollout: "it is not an Argo Rollout", probes: "no health checks", limits: "no CPU and memory limits", metrics: "no numbers that alerts can use" };

function App({ of: a, admin }: { of: api.App; admin: boolean }) {
  const client = useQueryClient(), missing = Object.entries(MISSING).filter(([id]) => a.readiness[id as keyof api.App["readiness"]] === false).map(([, text]) => text);
  const save = useMutation({ mutationFn: (level: api.Level | null) => api.call(`/apps/${a.namespace}/${a.name}/healing`, "PUT", { level }), onSettled: () => client.invalidateQueries({ queryKey: ["apps"] }) });
  const levels: (api.Level | null)[] = a.only_watch ? [null, "watch"] : [null, "watch", "ask", "auto"], wanted = a.wanted === "off" ? null : (a.wanted as api.Level | null);
  return (
    <li className="event"><div><span className="text-lg font-medium">{a.name}</span><p className="text-sm text-muted">{a.namespace}, {a.kind}</p></div>
      <div className="min-w-0"><Status tone={missing.length ? "warn" : "good"}><span className="whitespace-normal">{missing.length ? `Not ready: ${missing.join(", ")}` : "Ready for the healer"}</span></Status>
        {a.only_watch && <p className="mt-1.5 max-w-[65ch] text-muted">{a.only_watch}</p>}{a.level && a.problem && <p className="mt-1.5 text-muted">{a.problem}</p>}
        {a.wanted && <p className="mt-1.5"><Status tone="live">Changing to {levelName(wanted)}</Status></p>}{save.error && <p role="alert" className="mt-1.5"><Status tone="bad"><span className="whitespace-normal">{save.error.message}</span></Status></p>}</div>
      <div className="flex flex-wrap items-center gap-2">{admin ? levels.map((level) => <button key={levelName(level)} className="chip text-sm" aria-label={`${levelName(level)} for ${a.name}`} aria-pressed={(a.wanted ? wanted : a.level) === level} disabled={save.isPending} onClick={() => save.mutate(level)}>{levelName(level)}</button>)
        : <Status tone={a.level && a.confirmed ? "good" : "calm"}>{a.level ? levelName(a.level) : "Not protected"}</Status>}</div></li>
  );
}

export function AppsPage() {
  const query = useQuery(api.apps), me = useQuery(api.me).data;
  return (
    <>
      <Title text="What else runs in this cluster. The healer can look after these too. Launchpad never changes the app itself, it only adds a file in its own GitOps repo.">Other apps</Title>
      <Trouble query={query} />
      {query.isPending && <div aria-busy="true" aria-label="Loading apps">{[0, 1, 2].map((i) => <span key={i} className="skeleton my-8" />)}</div>}
      {query.data?.length === 0 && <p className="text-muted">Nothing else runs here. Your own services are under <Go to="/services" className="underline underline-offset-4">My services</Go>.</p>}
      <ul>{query.data?.map((a) => <App key={`${a.namespace}/${a.name}`} of={a} admin={me?.role === "admin"} />)}</ul>
      {me?.role !== "admin" && query.data && query.data.length > 0 && <p className="mt-6 text-muted">Only an admin can change this.</p>}
    </>
  );
}
