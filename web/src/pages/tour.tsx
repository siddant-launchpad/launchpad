/** Only in the public demo: its first page, and a tour of four steps. Everything it shows was recorded on the real system. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocation, useRouter } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import * as api from "../api";
import { Go, Icon, Status, Title, Trouble } from "../ui";
import { Front } from "./front";
import { Stories } from "./incidents";

export const REPO = "https://github.com/siddant-launchpad/launchpad";
const EVIDENCE = `${REPO}/blob/main/docs/evidence`;
const NAME = "my-service";
const STEPS = [
  { path: "/create", title: "Create a service", text: "One short form is all a developer fills in. Type a name and press Create, or let the tour do it.", next: `Launch ${NAME}` },
  { path: "/runs/replay", title: "Watch the launch", text: "Each light is a real step. This one took 2 min 31 s and is played 8 times faster.", next: "Next: a refused image" },
  { path: "/tour/refused", title: "An unsigned image is refused", text: "The cluster runs only what the pipeline built and signed.", next: "Next: a repair" },
  { path: "/tour/healed", title: "A broken service is healed", text: "The healer finds the cause, repairs only that, and checks that it helped.", next: "" },
];

export const Welcome = () => <Front actions={<div className="flex flex-wrap gap-3">
  <Go to="/create?tour" className="btn btn-main">Take the 1-minute tour</Go>
  <Go to="/services" className="btn">Look around</Go>
  <a className="btn" href={REPO}>View on GitHub <Icon name="out" /></a>
</div>} />;

/** The bar at the bottom. It starts with ?tour in the address, waits while the visitor looks at other pages, and ends with Skip. */
export function Tour() {
  const { pathname, searchStr } = useLocation(), { history } = useRouter(), client = useQueryClient();
  const asked = new URLSearchParams(searchStr).has("tour"), [on, setOn] = useState(asked);
  useEffect(() => { if (asked) setOn(true); }, [asked]);
  const launch = useMutation({
    mutationFn: () => api.call<api.Run>("/services", "POST", { name: NAME }),
    onSuccess: (run) => { client.setQueryData(["run", run.id], run); history.push(`${STEPS[1]!.path}?tour`); },
  });
  const at = STEPS.findIndex((s) => s.path === pathname), step = STEPS[at];
  if (!on || !step) return null;
  const end = (to: string) => { setOn(false); history.push(to); };
  return (
    <section aria-label="Tour" className="sticky bottom-0 z-10 border-t border-edge bg-raised">
      <div className="wrap flex flex-wrap items-center justify-between gap-x-8 gap-y-3 py-4">
        <div className="min-w-0 flex-1 basis-80"><h2 className="text-[17px]"><span className="text-muted">{at + 1} of {STEPS.length}</span> {step.title}</h2><p className="text-sm text-muted">{step.text}</p></div>
        <div className="flex flex-wrap gap-2">
          {at > 0 && <Go to={`${STEPS[at - 1]!.path}?tour`} className="btn">Back</Go>}
          {at === 0 ? <button className="btn btn-main" disabled={launch.isPending} onClick={() => launch.mutate()}>{step.next}</button>
            : step.next ? <Go to={`${STEPS[at + 1]!.path}?tour`} className="btn btn-main">{step.next}</Go>
            : <a className="btn btn-main" href={REPO}>View on GitHub <Icon name="out" /></a>}
          <button className="btn" onClick={() => end("/services")}>{step.next ? "Skip" : "Look around"}</button>
        </div>
      </div>
    </section>
  );
}

/** Word for word from docs/evidence/phase4/bad-release.txt. A test compares them. */
export const REFUSAL = "admission webhook \"ivpol.validate.kyverno.svc-fail-finegrained-signed-by-launchpad\" denied the request: Policy signed-by-launchpad failed: Refused: this image is not signed by Launchpad's build workflow.";
export const Refused = () => (
  <>
    <Title text="Recorded on 24 December 2026. I put an unsigned image of orders into the GitOps repo by hand, past Launchpad.">An unsigned image is refused</Title>
    <div className="two">
      <div><Status tone="bad">Refused after 8 seconds</Status>
        <p className="mt-3 mb-5">The cluster itself said no, before a pod could start. This is its answer:</p>
        <div className="term">{REFUSAL}</div></div>
      <div className="glimpse"><h2>Nobody noticed</h2>
        <dl className="pairs"><dt>Requests to orders meanwhile</dt><dd>253</dd><dt>Answered</dt><dd>253</dd></dl>
        <p>The old, signed version kept running. After the commit was reverted, Git and the cluster matched again.</p>
        <p className="foot"><a className="underline underline-offset-4" href={`${EVIDENCE}/phase4/bad-release.txt`}>The raw output</a></p></div>
    </div>
  </>
);

/** orders, and invoices that needs it: scenario 12 in docs/evidence/phase6/rerun.jsonl. The numbers below belong to these two. */
export const HEALED = ["b2655cd9", "5f7335d5"];
export function Healed() {
  const query = useQuery(api.incidents()), two = query.data?.filter((i) => HEALED.includes(i.id));
  return (
    <>
      <Title text="Recorded on 24 December 2026. A test made orders answer with errors, on purpose. invoices needs orders, so it failed too.">A broken service is healed</Title>
      <Trouble query={query} />
      {two && <div className="two">
        <Stories of={two} open empty="" />
        <div className="glimpse"><h2>Only the cause was restarted</h2>
          <dl className="pairs"><dt>Requests to orders</dt><dd>444</dd><dt>Failed</dt><dd>102</dd><dt>Good answers again after</dt><dd>109 s</dd></dl>
          <p>invoices was healthy itself, so the healer left it alone. Most of the time went into waiting for the alert.</p>
          <p className="foot">It doesn't always work: 27 of 30 test runs went right. <a className="underline underline-offset-4" href={`${REPO}/blob/main/docs/results.md`}>Every miss, explained</a></p></div>
      </div>}
    </>
  );
}
