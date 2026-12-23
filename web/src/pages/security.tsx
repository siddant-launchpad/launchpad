import { useQuery } from "@tanstack/react-query";
import * as api from "../api";
import { Go, Icon, Status, Title, type Tone, Trouble } from "../ui";

type Check = { key: Exclude<keyof api.Security, "packages">; short: string; name: string; good: (v: api.Service) => string; fix: (v: api.Service) => string };
const CHART = "The shared chart sets this, so a newer chart version in the GitOps repo closes the gap.";
const CHECKS: Check[] = [
  { key: "signed", short: "Signed", name: "Signed by the pipeline", good: (v) => `Launchpad's own build made this image, from the repo of ${v.name}.`,
    fix: () => "Launchpad's build did not sign this image. Push a commit to main, and the pipeline makes a signed version." },
  { key: "scanned", short: "Scanned", name: "Scanned for known holes", good: () => "No critical vulnerability with a known fix on the day it was built. Every push to main scans again.",
    fix: () => "Only the pipeline's signature proves a scan, and this image doesn't have it. Push a commit to main." },
  { key: "sbom", short: "SBOM", name: "List of its packages (SBOM)", good: (v) => `Names the ${v.security.packages} packages inside, so you can look up whether a new vulnerability affects it.`,
    fix: () => "This version was built without a list. Push a commit to main, and the new version has one." },
  { key: "limits", short: "Limits", name: "CPU and memory limits", good: () => "It can't take the memory or the processor away from everything else.",
    fix: (v) => `Set cpu and memory under resources, limits in services/${v.name}/values.yaml in the GitOps repo.` },
  { key: "probes", short: "Health checks", name: "Health checks", good: () => "Kubernetes restarts it when it hangs, and sends it work only when it is ready.",
    fix: () => `Its container needs a livenessProbe and a readinessProbe. ${CHART}` },
  { key: "locked", short: "Locked down", name: "No root, no extra rights", good: () => "It runs as a normal user, can't gain rights and can't change its own files.",
    fix: () => `It needs runAsNonRoot: true, allowPrivilegeEscalation: false and readOnlyRootFilesystem: true. ${CHART}` },
];
const tone = (ok: boolean | null): Tone => (ok === null ? "calm" : ok ? "good" : "warn");

export function Score({ of: v }: { of: api.Service }) {
  const gaps = CHECKS.filter((c) => v.security[c.key] === false).length, open = CHECKS.some((c) => v.security[c.key] === null);
  if (gaps) return <Status tone="warn">{gaps} {gaps === 1 ? "gap" : "gaps"}</Status>;
  return open ? <Status tone="calm">{v.digest ? "Being checked" : "Not running yet"}</Status> : <Status tone="good">All {CHECKS.length} checks pass</Status>;
}

export function ServiceSecurity({ of: v }: { of: api.Service }) {
  const image = v.repo.replace("https://github.com", "ghcr.io"), org = v.repo.split("/").slice(0, -1).join("/");
  return (
    <div className="two"><div><h2 className="mb-3">What is proven about this version</h2>
      <ul>{CHECKS.map((c) => { const ok = v.security[c.key]; return (
        <li key={c.key} className="border-b border-line py-4"><Status tone={tone(ok)}>{c.name}</Status>
          <p className="mt-1 pl-6.5 text-muted [overflow-wrap:anywhere]">{ok === null ? (v.digest ? "Launchpad is checking this version. That takes a minute or two." : "Checked as soon as a version runs.") : ok ? c.good(v) : <><b className="font-medium text-text">To fix it:</b> {c.fix(v)}</>}</p></li>); })}</ul></div>
      <div className="glimpse"><h2>Don't take our word for it</h2><p>The signature is public. With Cosign installed, anyone can check it:</p>
        {v.digest && <div className="term">cosign verify {image}@{v.digest} --certificate-oidc-issuer https://token.actions.githubusercontent.com --certificate-identity {org}/launchpad/.github/workflows/service.yml@refs/heads/main</div>}
        {v.security.sbom && <p>For the package list, use <code>cosign verify-attestation --type cyclonedx</code> with the same address and options.</p>}
        <p className="foot">The cluster asks the same question before it starts anything here, and refuses an image without the right signature.</p></div></div>
  );
}

export const SecurityGlimpse = ({ services }: { services: api.Service[] }) => (
  <><h2>What is proven about each service</h2>
    {services.length ? <dl className="pairs">{services.map((v) => <div key={v.name} className="contents"><dt>{v.name}</dt><dd><Score of={v} /></dd></div>)}</dl> : <p>Nothing runs here yet.</p>}
    <p className="foot">Every gap comes with the way to close it.</p></>
);

export function SecurityPage() {
  const query = useQuery(api.services);
  return (
    <>
      <Title text="What is proven about every running version, and how to close each gap.">Security</Title>
      <Trouble query={query} />
      {query.isPending && <div aria-busy="true" aria-label="Loading the scorecard">{[0, 1, 2].map((i) => <span key={i} className="skeleton my-10" />)}</div>}
      {query.data?.length === 0 && <p className="text-muted">No services yet. The first one shows up here with its checks.</p>}
      <ul>{query.data?.map((v) => (
        <li key={v.name} className="event"><div><Go to={`/services/${v.name}/security`} className="text-lg font-medium hover:underline">{v.name}</Go><div className="mt-1"><Score of={v} /></div></div>
          <div className="min-w-0"><ul className="flex flex-wrap gap-x-6 gap-y-2 md:pt-1">{CHECKS.map((c) => <li key={c.key}><Status tone={tone(v.security[c.key])}>{c.short}</Status></li>)}</ul>
            {CHECKS.filter((c) => v.security[c.key] === false).map((c) => <p key={c.key} className="mt-3 max-w-[70ch] text-muted [overflow-wrap:anywhere]"><b className="font-medium text-text">{c.name}.</b> {c.fix(v)}</p>)}</div><div /></li>))}</ul>
      <p className="mt-8 flex max-w-[75ch] gap-3 text-muted"><Icon name="shield" /><span>The cluster has rules of its own for these services. Before a pod starts, it refuses images that the pipeline didn't sign, images of another service, root, missing limits and extra rights.</span></p>
    </>
  );
}
