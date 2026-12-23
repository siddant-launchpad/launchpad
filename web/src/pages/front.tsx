import { useEffect, useState } from "react";
import { Curve, type Point, stepName } from "../curve";
import { WHAT } from "../glimpses";
import { duration, Glimpse, Status, useExplain } from "../ui";

/** A real launch: docs/evidence/phase2/create-worker.txt, run af740df1b363. When each step began, then the end, in seconds. */
const BEGAN = [0.2, 2.5, 8.1, 12.0, 119.5, 128.0, 132.0, 162.8];
const NAMES = ["check", "repo", "code", "build", "image", "gitops", "healthy"];
const END = 162.8;

const VERBS = [["launch", "Launch"], ["release", "Release"], ["undo", "Undo"], ["remove", "Remove"]] as const;
const PROBLEMS: Record<string, string> = {
  cancelled: "You cancelled the sign-in on GitHub.",
  expired: "That sign-in took too long, or started in another window. Try again.",
  failed: "GitHub did not confirm who you are. Try again in a minute.",
  "not-set-up": "Sign-in is not set up yet: Launchpad has no GitHub client secret.",
};

export function Front({ signIn }: { signIn: string }) {
  const [t, setT] = useState(0), [on, entry] = useExplain(VERBS.length);
  useEffect(() => {
    const start = performance.now();
    const timer = setInterval(() => {
      const now = Math.min((performance.now() - start) / 100, END); // ten times faster than it was
      setT(now);
      if (now === END) clearInterval(timer);
    }, 100);
    return () => clearInterval(timer);
  }, []);
  const points = NAMES.map((name, i): Point => {
    const from = BEGAN[i]!, to = BEGAN[i + 1]!;
    return { name: stepName(name), status: t >= to ? "done" : t >= from ? "running" : "waiting", time: t >= to ? duration((to - from) * 1000) : "" };
  });
  const problem = PROBLEMS[new URLSearchParams(location.search).get("login") ?? ""], now = points.find((p) => p.status === "running");
  return (
    <>
      <section className="md:pt-8">
        <div className="relative z-[1]">
          {problem && <p role="alert" className="mb-8"><Status tone="warn"><span className="whitespace-normal">{problem}</span></Status></p>}
          <h1 className="text-[clamp(42px,7vw,84px)] leading-none tracking-[-.045em]">Name it.{" "}<br />Watch it launch.</h1>
          <p className="mt-6 mb-8 max-w-[44ch] text-[17px] text-muted md:text-[19px]">Launchpad turns one short form into a tested, signed and running service. No Kubernetes knowledge needed.</p>
          <a className="btn btn-main" href={signIn}>Sign in with GitHub</a>
        </div>
        <div className="mt-6 min-[861px]:-mt-[190px]"><Curve points={points} /></div>
        <div className="mt-7 flex flex-wrap justify-between gap-4 border-t border-line pt-4 text-sm text-muted">
          <span>Recorded launch of <b className="font-semibold">worker-test</b>, 23 December 2026, played 10 times faster</span>
          <span className="tabular-nums">{t === END ? "Healthy after" : `${now?.name ?? "Check"},`} {duration(t * 1000)}</span>
        </div>
      </section>
      <section id="what" aria-label="What it does" data-explain className="mt-18 grid items-center gap-7 min-[861px]:mt-28 min-[861px]:grid-cols-2 min-[861px]:gap-12">
        <div>{VERBS.map(([id, name], i) => <button key={id} className="verb" {...entry(i)} onClick={entry(i).onFocus}>{name}{i === on && <span className="ml-3.5 inline-block size-3 rounded-full bg-ink align-middle" />}</button>)}</div>
        <Glimpse id={VERBS[on]![0]}>{WHAT[VERBS[on]![0]]}</Glimpse>
      </section>
    </>
  );
}
