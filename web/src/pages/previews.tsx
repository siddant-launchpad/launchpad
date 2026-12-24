import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import * as api from "../api";
import { Ago, duration, Go, Icon, Status, Title, type Tone, Trouble, useNow } from "../ui";

const STATES: Record<api.Preview["state"], [Tone, string]> = {
  waiting: ["calm", "Waiting for a place"], building: ["live", "Building"], starting: ["live", "Starting"], ready: ["good", "Ready"], failed: ["bad", "Build failed"], broken: ["bad", "Doesn't start"], ended: ["calm", "Ended"],
};

function Row({ of: p, now }: { of: api.Preview; now: number }) {
  const client = useQueryClient(), end = useMutation({ mutationFn: () => api.call(`/previews/${p.service}/${p.number}`, "DELETE"), onSettled: () => client.invalidateQueries({ queryKey: ["previews"] }) });
  const [tone, word] = STATES[p.state], name = `${p.service}, pull request ${p.number}`;
  return (
    <li className="event"><div><Status tone={tone}>{word}</Status></div>
      <div className="min-w-0"><p><Go to={`/services/${p.service}`} className="inline-block py-1 font-medium underline underline-offset-4">{p.service}</Go> <a href={p.pull_request} target="_blank" rel="noopener" className="inline-block py-1 [overflow-wrap:anywhere] hover:underline">#{p.number} {p.title}</a></p>
        <p className="text-sm text-muted"><code>{p.commit.slice(0, 7)}</code> by {p.author}{p.ends_at && <>, ends in {duration(Date.parse(p.ends_at) - now).replace(/ \d+ s$/, "").replace(/^(\d+) min$/, (_, m) => (Number(m) >= 60 ? `${Math.floor(Number(m) / 60)} h` : `${m} min`))}</>}</p>
        {p.message && <p className="mt-1 text-muted [overflow-wrap:anywhere]">{p.message}</p>}{end.error && <p role="alert" className="mt-1"><Status tone="bad"><span className="whitespace-normal">{end.error.message}</span></Status></p>}</div>
      <div className="flex flex-wrap items-center gap-3">{p.url && p.state === "ready" && <a className="btn btn-main" href={p.url} target="_blank" rel="noopener" aria-label={`Open the preview of ${name}`}>Open <Icon name="out" /></a>}
        {p.may_end && p.ends_at && <button className="btn" disabled={end.isPending || end.isSuccess} aria-label={`End the preview of ${name}`} onClick={() => end.mutate()}>End it</button>}
        {!p.ends_at && p.ready_at && <span className="text-sm text-muted">Was ready <Ago at={p.ready_at} /></span>}</div></li>
  );
}

export function PreviewsPage() {
  const query = useQuery(api.previews), now = useNow(30_000);
  return (
    <>
      <Title text="Each pull request of a service gets its own copy with test data, at its own address. It goes away when the pull request is closed, or after 24 hours. At most two run at a time.">Previews</Title>
      <Trouble query={query} />
      {query.isPending && <div aria-busy="true" aria-label="Loading previews">{[0, 1].map((i) => <span key={i} className="skeleton my-8" />)}</div>}
      {query.data?.length === 0 && <div className="grid max-w-[560px] gap-3 py-4"><h2>No open pull requests</h2><p className="text-muted">Push a branch to a service's repo and open a pull request. When its image is built and signed, its copy starts here by itself.</p></div>}
      <ul>{query.data?.map((p) => <Row key={`${p.service}/${p.number}`} of={p} now={now} />)}</ul>
    </>
  );
}
