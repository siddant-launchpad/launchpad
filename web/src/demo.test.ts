import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { answer, shift } from "./demo";
import type { Run } from "./api";

const T = "2026-01-01T10:00:00.000Z", after = (s: number) => new Date(Date.parse(T) + s * 1000).toISOString();
const step = (name: string, from: number, to: number) => ({ name, status: "done", attempts: 1, message: "x", started_at: after(from), finished_at: after(to) });
vi.mock("./demo-data.json", () => ({ default: {
  recorded_at: "2026-01-01T12:00:00.000Z",
  launch: { id: "r9", service: "invoices", kind: "create", status: "succeeded", actor: "admin", error: null, leftovers: [], data: {}, created_at: "2026-01-01T10:00:00.000Z", finished_at: "2026-01-01T10:02:40.000Z",
    parts: [{ job: "test", ...step("Test", 10, 40) }], steps: [step("check", 0, 8), step("build", 8, 120), step("healthy", 120, 160)] },
  answers: { "/runs/r9": {}, "/activity": [{ id: 1, detail: { run: "r9" } }, { id: 2, detail: { run: "gone", error: "why" } }], "/services": [{ name: "orders" }], "/services/orders/logs?hours=1&problems=false": [{ message: "request", more: { path: "/a" } }, { message: "boom", more: {} }] },
} }));

beforeEach(() => { vi.useFakeTimers({ toFake: ["Date"] }); vi.setSystemTime("2026-06-01T00:00:00Z"); vi.stubGlobal("fetch", () => { throw new Error("the demo must not contact anybody"); }); });
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); });

test("pages are answered from the recording, and nothing can be changed", async () => {
  expect(await answer("/services", "GET")).toEqual([{ name: "orders" }]);
  expect(await answer("/services/orders/logs?search=boom&problems=false&hours=1", "GET")).toHaveLength(1);
  await expect(answer("/services/orders", "DELETE")).rejects.toThrow("nothing can be changed");
  await expect(answer("/nothing", "GET")).rejects.toThrow("no recording");
});

test("the activity list links only to runs that were recorded", async () => {
  expect(await answer("/activity", "GET")).toEqual([{ id: 1, detail: { run: "r9" } }, { id: 2, detail: { error: "why" } }]);
});

test("a launch is replayed faster, and ends with its real times", async () => {
  const seconds = (run: Run) => (Date.parse(run.finished_at!) - Date.parse(run.created_at)) / 1000;
  const names = (run: Run) => run.steps.map((s) => s.status);
  const first = await answer<Run>("/services", "POST", { name: "mine" });
  expect([first.service, first.status, ...names(first)]).toEqual(["mine", "running", "running", "waiting", "waiting"]);
  vi.setSystemTime("2026-06-01T00:00:03Z"); // 24 s into the recording
  const middle = await answer<Run>("/runs/replay", "GET");
  expect([...names(middle), middle.parts[0]!.status]).toEqual(["done", "running", "waiting", "running"]);
  vi.setSystemTime("2026-06-01T00:00:21Z");
  const last = await answer<Run>("/runs/replay", "GET");
  expect([last.status, ...names(last), seconds(last)]).toEqual(["succeeded", "done", "done", "done", 160]);
});

test("every kind of time moves by the same amount", () => {
  const hour = 3_600_000;
  expect(shift({ at: 5, times: [1, 2], ts: 1.5, since: T, name: "2026", deep: [{ expires: 10 }] }, hour))
    .toEqual({ at: 5 + hour, times: [3601, 3602], ts: 3601.5, since: after(3600), name: "2026", deep: [{ expires: 3610 }] });
});
