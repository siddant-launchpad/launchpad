import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter, useSearch } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import * as api from "../api";
import { Icon, Status, Title } from "../ui";

type Template = api.Service["template"];
const OPTIONS: [Template, "api" | "worker", string, string][] = [
  ["python-api", "api", "Python API", "Answers requests at its own address"],
  ["python-worker", "worker", "Background worker", "Takes jobs from a queue"],
];
const Made = ({ what, detail, mono }: { what: string; detail: string; mono?: boolean }) => (
  <li className="grid gap-0.5 border-b border-line py-3"><span>{what}</span><span className={`text-sm text-muted ${mono ? "mono" : ""}`}>{detail}</span></li>
);

export function Create() {
  const wanted = (useSearch({ strict: false }) as { template?: string }).template;
  const [template, setTemplate] = useState<Template>("python-api"), [name, setName] = useState("");
  const [postgres, setPostgres] = useState(false), [cache, setCache] = useState(false);
  useEffect(() => { if (wanted === "python-api" || wanted === "python-worker") setTemplate(wanted); }, [wanted]);
  const me = useQuery(api.me).data!, taken = useQuery(api.services).data?.length ?? 0, client = useQueryClient(), { history } = useRouter();
  const worker = template === "python-worker", valkey = worker || cache, full = taken >= me.max_services;
  // The backend knows the rules, so they are written down only once
  const check = useQuery({ queryKey: ["name", name], enabled: !!name, staleTime: 5_000, queryFn: () => api.call<{ problem: string | null }>(`/names?name=${encodeURIComponent(name)}`) });
  const create = useMutation({
    mutationFn: () => api.call<api.Run>("/services", "POST", { name, template, postgres, valkey }),
    onSuccess: (run) => { client.setQueryData(["run", run.id], run); client.invalidateQueries({ queryKey: ["services"] }); history.push(`/runs/${run.id}`); },
  });
  const problem = check.data?.problem, good = !!name && check.data?.problem === null, shown = good ? name : "name";
  if (me.role === "viewer") return <Title text="You are signed in as a viewer: you can look at everything. An admin can make you a developer.">Creating services needs the developer role</Title>;
  return (
    <>
      <Title text="Three choices. The list shows exactly what you will get.">Create a service</Title>
      <form className="two" onSubmit={(e) => { e.preventDefault(); if (good && !full) create.mutate(); }}>
        <div>
          <fieldset className="mb-8"><legend className="mb-2.5 font-medium">What kind?</legend>
            <div className="grid gap-3 min-[481px]:grid-cols-2">{OPTIONS.map(([value, icon, title, text]) => (
              <label key={value} className="option"><input type="radio" name="template" value={value} checked={template === value} onChange={() => setTemplate(value)} />
                <span className="mb-1 flex items-center gap-2.5 text-[17px] font-medium"><Icon name={icon} />{title}<span className="pick"><Icon name="check" /></span></span><span className="text-sm text-muted">{text}</span></label>
            ))}</div></fieldset>
          <div className="mb-8"><label htmlFor="name" className="mb-2.5 block font-medium">Name</label>
            <input id="name" className="field mono" autoComplete="off" spellCheck={false} maxLength={40} placeholder="payments" value={name} onChange={(e) => setName(e.target.value)} aria-describedby="hint" aria-invalid={!!problem} />
            <p id="hint" aria-live="polite" className={`mt-2 flex min-h-6 items-center gap-1.5 text-sm ${problem || check.error ? "text-bad" : good ? "text-good" : "text-muted"}`}>
              {!name ? "Lowercase letters, numbers and dashes" : problem || check.error ? <><Icon name="cross" />{problem ?? check.error!.message}</> : good ? <><Icon name="check" />{name} can be used</> : "Checking the name"}</p></div>
          <fieldset className="mb-8"><legend className="font-medium">Extras</legend>
            <label className="flex cursor-pointer items-center justify-between gap-4 border-b border-line py-3.5"><span>Postgres<br /><span className="text-sm text-muted">A database, for data that must be kept</span></span><input type="checkbox" role="switch" className="switch" checked={postgres} onChange={(e) => setPostgres(e.target.checked)} /></label>
            <label className="flex cursor-pointer items-center justify-between gap-4 border-b border-line py-3.5"><span>Valkey<br /><span className="text-sm text-muted">{worker ? "Always on: a worker's queue lives here" : "A fast store, for caches and queues"}</span></span><input type="checkbox" role="switch" className="switch" checked={valkey} disabled={worker} onChange={(e) => setCache(e.target.checked)} /></label></fieldset>
          <button className="btn btn-main" disabled={!good || full || create.isPending}>{create.isPending ? "Starting" : good ? `Create ${name}` : "Create service"}</button>
          {(create.error || full) && <p role="alert" className="mt-4"><Status tone="bad"><span className="whitespace-normal">{create.error?.message ?? `All ${me.max_services} places are taken. Delete a service first.`}</span></Status></p>}
        </div>
        <aside className="glimpse top-24 min-[861px]:sticky" aria-label="What will be created"><h2>What will be created</h2>
          <ul><Made what="A public GitHub repo" detail={`${me.org}/${shown}`} mono /><Made what="Starter code and pipeline" detail="Tests, Dockerfile, scan and signature included" />
            <Made what="A signed image" detail={`ghcr.io/${me.org}/${shown}`} mono /><Made what="Its own namespace" detail={`svc-${shown}`} mono />
            <Made what="Alerts, a goal and a dashboard" detail="It is watched from its first minute" />
            {!worker && <Made what="An address" detail={me.service_url.replace("{}", shown)} mono />}
            {postgres && <Made what="A Postgres database" detail="Only this service can reach it" />}{valkey && <Made what="A Valkey store" detail="Only this service can reach it" />}</ul>
          <p className="foot">Uses 1 place. {taken} of {me.max_services} are taken now.{api.DEMO && " The real limit is 3: the demo has one place more, so you can try this form."}</p></aside>
      </form>
    </>
  );
}
