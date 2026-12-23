import type { Step } from "./api";

const PER_NAME: Record<string, [string, string]> = {
  check: ["Check", "Makes sure nothing with this name exists on GitHub, in the registry or in the cluster."],
  repo: ["Repo", "Creates the public GitHub repo and waits until Launchpad may use it."],
  code: ["Code", "Commits the starter code, its tests, the Dockerfile and the pipeline."],
  build: ["Build", "GitHub Actions tests, builds and scans the image, lists its packages (SBOM) and signs it."],
  image: ["Verify", "Checks that our own pipeline signed exactly this image from exactly this commit."],
  gitops: ["Deploy", "Commits the image digest to the GitOps repo. Git is the only way into the cluster."],
  healthy: ["Healthy", "Follows Argo CD until the new version answers its health checks."],
  settings: ["Commit", "Writes the change to the GitOps repo. Git is the only way into the cluster."],
  applied: ["Applied", "Waits until Argo CD has brought the change to the cluster. A new protection level also has to be confirmed by the healer."],
  break_it: ["Break", "Switches a real fault on in the running service. It ends by itself after 9 minutes, whatever happens."],
  noticed: ["Noticed", "Uses the service like its users do, until Prometheus raises the alert and the healer picks it up."],
  repaired: ["Repaired", "Follows the healer until it has acted and the alert stays clear."],
  clean_up: ["Clean up", "Switches the fault off and checks that the service answers well."],
  remove_gitops: ["Remove", "Takes the service out of the GitOps repo, so Argo CD stops it."],
  wait_gone: ["Stop", "Waits until the namespace and everything in it is gone."],
  remove_repo: ["Clean up", "Archives the GitHub repo. After a failed launch, a repo with only starter code is deleted."],
  restore: ["Put back", "Commits the previous version again, so Git names what really runs."],
};
export const stepName = (name: string) => PER_NAME[name]?.[0] ?? name;
export const stepText = (name: string) => PER_NAME[name]?.[1] ?? "";

/** A point on the cubic curve, t from 0 to 1. The points are spread so that they look evenly spaced. */
const at = (t: number, k: number) => {
  const u = 1 - t, mix = (a: number, b: number, c: number, d: number) => u ** 3 * a + 3 * u * u * t * b + 3 * u * t * t * c + t ** 3 * d;
  return { x: mix(40, 460, 860, 960), y: k * mix(330, 330, 250, 50) };
};
const TABLE = (k: number) => {
  let sum = 0, last = at(0, k);
  return Array.from({ length: 201 }, (_, i) => {
    const p = at(i / 200, k);
    sum += Math.hypot(p.x - last.x, p.y - last.y);
    last = p;
    return { ...p, sum };
  });
};

export type Point = { name: string; status: Step["status"]; time?: string };

/** The launch curve: one point per real step. The line reaches a point only when everything before it is done. */
export function Curve({ points, flat = 1 }: { points: Point[]; flat?: number }) {
  const table = TABLE(flat), whole = table[200]!.sum, gaps = Math.max(1, points.length - 1);
  const reached = points.findIndex((p) => p.status !== "done"), lit = Math.min(reached < 0 ? gaps : reached, gaps) / gaps;
  const path = `M40 ${330 * flat} C 460 ${330 * flat} 860 ${250 * flat} 960 ${50 * flat}`;
  const now = points.find((p) => p.status === "running" || p.status === "failed");
  return (
    <svg className="curve" viewBox={`0 0 1050 ${330 * flat + 60}`} role="img"
      aria-label={`${points.filter((p) => p.status === "done").length} of ${points.length} steps done${now ? `, ${now.name} is ${now.status}` : ""}`}>
      <path d={path} />
      <path className="lit" pathLength={1} d={path} style={{ strokeDashoffset: 1 - lit }} />
      {points.map((point, i) => {
        const { x, y } = table.find((p) => p.sum >= (whole * i) / gaps - 0.001) ?? table[200]!;
        return (
          <g key={point.name} className={point.status}>
            <circle className="halo" cx={x} cy={y} r="9" /><circle cx={x} cy={y} r="8" />
            <text className="name" x={x + 6} y={y + 34}>{point.name}</text><text className="time" x={x + 6} y={y + 53}>{point.time}</text>
          </g>
        );
      })}
    </svg>
  );
}
