import { useQuery } from "@tanstack/react-query";
import { useRouter, useSearch } from "@tanstack/react-router";
import * as api from "../api";
import { Ago, Go, reason, Status, Title, type Tone, Trouble } from "../ui";

const KINDS = [["", "All"], ["create", "Launches"], ["release", "Releases"], ["rollback", "Rollbacks"], ["settings", "Settings"], ["drill", "Tests"], ["delete", "Deletions"]] as const;
const WORDS: Record<string, [Tone, string]> = {
  create: ["calm", "Launch started"], "create succeeded": ["good", "Launched"], "create undone": ["bad", "Launch failed"], "create failed": ["bad", "Launch failed"],
  release: ["calm", "Release started"], "release succeeded": ["good", "Released"], "release undone": ["bad", "Release stopped"], "release failed": ["bad", "Release failed"],
  rollback: ["calm", "Rollback started"], "rollback succeeded": ["good", "Rolled back"], "rollback undone": ["bad", "Rollback stopped"], "rollback failed": ["bad", "Rollback failed"],
  settings: ["calm", "Settings change"], "settings succeeded": ["good", "Settings changed"], "settings undone": ["bad", "Settings put back"], "settings failed": ["bad", "Settings change failed"],
  drill: ["calm", "Protection test"], "drill succeeded": ["good", "Test passed"], "drill undone": ["bad", "Test failed"], "drill failed": ["bad", "Test failed"],
  "end preview": ["calm", "Preview ended"],
  "approve fix": ["good", "Fix approved"], "reject fix": ["calm", "Fix turned down"],
  delete: ["calm", "Delete started"], "delete succeeded": ["good", "Deleted"], "delete failed": ["bad", "Delete incomplete"],
};

export function ActivityPage() {
  const query = useQuery(api.activity), { history } = useRouter(), show = (useSearch({ strict: false }) as { show?: string }).show ?? "";
  const entries = query.data?.filter((a) => a.action.startsWith(show));
  return (
    <>
      <Title text="Who did what, and how it ended. The newest 200 entries.">Activity</Title>
      <Trouble query={query} />
      <div className="mb-3 flex flex-wrap gap-3">{KINDS.map(([kind, name]) => <button key={name} className="chip" aria-pressed={show === kind} onClick={() => history.replace(kind ? `/activity?show=${kind}` : "/activity")}>{name}</button>)}</div>
      {query.isPending && <div aria-busy="true" aria-label="Loading activity">{[0, 1, 2].map((i) => <span key={i} className="skeleton my-8" />)}</div>}
      {entries?.length === 0 && <p className="py-8 text-muted">Nothing here yet. Launches, releases, rollbacks and deletions show up as they happen.</p>}
      <ul>{entries?.map((a) => {
        const [tone, word] = WORDS[a.action] ?? ["calm", a.action], left = a.detail.leftovers ?? [];
        return (
          <li key={a.id} className="event"><div><Status tone={tone}>{word}</Status></div>
            <div className="min-w-0">{a.detail.run ? <Go to={`/runs/${a.detail.run}`} className="font-medium underline underline-offset-4">{a.service}</Go> : <span className="font-medium">{a.service}</span>}
              {a.detail.error && <p className="text-muted [overflow-wrap:anywhere]">{reason(a.detail.error)}</p>}{left.length > 0 && <p className="text-muted [overflow-wrap:anywhere]">Left over: {left.map((l) => l.message).join(" ")}</p>}</div>
            <div className="text-sm text-muted">{a.actor}, <Ago at={a.at} /></div></li>
        );
      })}</ul>
    </>
  );
}
