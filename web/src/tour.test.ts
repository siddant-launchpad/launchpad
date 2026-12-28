import { expect, test } from "vitest";
import refused from "../../docs/evidence/phase4/bad-release.txt?raw";
import healedLog from "../../docs/evidence/phase6/rerun.log?raw";
import healedRuns from "../../docs/evidence/phase6/rerun.jsonl?raw";
import demo from "./demo-data.json";
import { HEALED, REFUSAL } from "./pages/tour";
import type { Incident } from "./api";

test("the tour quotes the refusal word for word, with its numbers", () => {
  expect(refused).toContain(REFUSAL);
  expect(refused).toContain("after 8 s");
  expect(refused).toContain("253 200");
});

test("the healed incidents are in the demo's recording and in the evidence, with the numbers of the tour", () => {
  const recorded = demo.answers["/incidents"] as unknown as Incident[];
  const runs = healedRuns.split("\n").filter((line) => line.includes(HEALED[0]!));
  expect(runs).toHaveLength(1);
  for (const id of HEALED) {
    expect(recorded.find((i) => i.id === id)?.state).toBe("healed");
    expect(runs[0]).toContain(id);
  }
  expect(healedLog).toMatch(/scenario 12: RIGHT.*'orders': \{'bad_from_s': 2, 'good_again_s': 109, 'bad': '102 of 444'\}/);
});
