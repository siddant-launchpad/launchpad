import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import * as api from "../api";
import { PERIODS } from "./metrics";
import { Trouble } from "../ui";

const COLOURS: Record<string, string> = { WARNING: "text-warn", ERROR: "text-bad", CRITICAL: "text-bad" };

export function Logs({ name }: { name: string }) {
  const [text, setText] = useState(""), [search, setSearch] = useState(""), [problems, setProblems] = useState(false), [hours, setHours] = useState(1);
  useEffect(() => { const wait = setTimeout(() => setSearch(text.trim()), 300); return () => clearTimeout(wait); }, [text]);
  const query = useQuery({ ...api.logs(name, { search, problems, hours }), placeholderData: keepPreviousData }), lines = query.data;
  return (
    <>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <input type="search" className="field md:max-w-80" maxLength={200} placeholder="Search the logs" aria-label="Search the logs" value={text} onChange={(e) => setText(e.target.value)} />
        <button className="chip" aria-pressed={problems} onClick={() => setProblems(!problems)}>Problems only</button>
        <span className="flex gap-2 md:ml-auto">{PERIODS.map(([n, label]) => <button key={n} className="chip text-sm" aria-pressed={n === hours} onClick={() => setHours(n)}>{label}</button>)}</span>
      </div>
      <Trouble query={query} />
      {query.isPending && <div aria-busy="true" aria-label="Loading logs" className="log" />}
      {lines?.length === 0 && <p className="py-6 text-muted">{search || problems ? "No line matches. Try another word or a longer period." : "It wrote nothing in this period. A line appears here a few seconds after it was written."}</p>}
      {lines && lines.length > 0 && <>
        <ol className="log h-[560px]" tabIndex={0} aria-label={`Logs of ${name}, newest first`}>{lines.map((l, i) => (
          <li key={`${l.id}-${i}`}><time dateTime={new Date(l.at).toISOString()} title={`${new Date(l.at).toLocaleString()}, ${l.pod}`} className="text-muted">{new Date(l.at).toLocaleTimeString()}</time>{" "}
            {l.level && <span className={COLOURS[l.level] ?? "text-muted"}>{l.level}</span>} {l.message}{" "}
            <span className="text-muted">{Object.entries(l.more).map(([key, value]) => `${key}=${typeof value === "string" ? value : JSON.stringify(value)}`).join(" ")}</span></li>))}</ol>
        <p className="mt-3 text-sm text-muted">Newest first, {lines.length === 200 ? "the last 200 lines" : `${lines.length} ${lines.length === 1 ? "line" : "lines"}`}. Updates by itself. Only the program's own logs, not those of its database.</p></>}
    </>
  );
}
