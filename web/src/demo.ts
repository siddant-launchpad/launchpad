/** The public demo: the same website, answered from data that was recorded on the real system (infra/record-demo.py).
 *  It has no server and contacts nobody. It can only show; the one thing it "does" is to replay a recorded launch. */
import { type Activity, ApiError, type Line, type Run } from "./api";

type Recording = { recorded_at: string; answers: Record<string, unknown>; launch: Run };
const SPEED = 8;
let recording: Promise<Recording> | undefined, started = 0, name = "";

/** Move every time in the recording so that it ended just now. Otherwise everything would be "3 months ago". */
export function shift<T>(value: T, ms: number): T {
  if (Array.isArray(value)) return value.map((v) => shift(v, ms)) as T;
  if (value && typeof value === "object") return Object.fromEntries(Object.entries(value).map(([key, v]) => [key,
    ["ts", "started", "expires"].includes(key) && typeof v === "number" ? v + ms / 1000 : key === "times" ? (v as number[]).map((t) => t + Math.round(ms / 1000)) : key === "at" && typeof v === "number" ? v + ms : shift(v, ms)])) as T;
  if (typeof value === "string" && /^\d{4}-\d\d-\d\dT\d\d:\d\d/.test(value) && !Number.isNaN(Date.parse(value))) return new Date(Date.parse(value) + ms).toISOString() as T;
  return value;
}

function load() {
  recording ??= import("./demo-data.json").then(({ default: raw }) => {
    const found = raw as unknown as Recording;
    return shift(found, Date.now() - Date.parse(found.recorded_at));
  });
  return recording;
}

const NOT_HERE = "This is the public demo with sample data. You can look at everything here, but nothing can be changed.";

export async function answer<T>(path: string, method: string, body?: { name?: string }): Promise<T> {
  const { answers } = await load();
  if (method === "POST" && path === "/services") {
    [started, name] = [Date.now(), body?.name ?? "orders"];
    return (await replay()) as T;
  }
  if (method !== "GET") throw new ApiError(403, NOT_HERE);
  if (path.startsWith("/names")) return { problem: null } as T;
  if (path === "/runs/replay") return (await replay()) as T;
  const [where, query = ""] = path.split("?") as [string, string?], ask = new URLSearchParams(query);
  if (where.endsWith("/logs")) {
    const lines = (answers[`${where}?hours=${ask.get("hours")}&problems=${ask.get("problems")}`] ?? []) as Line[], text = ask.get("search") ?? "";
    return lines.filter((l) => JSON.stringify([l.message, l.more]).includes(text)) as T;
  }
  const found = answers[path] ?? answers[where];
  // Only the newest runs of the running services were recorded. The others stay in the list, without a link to nothing
  if (path === "/activity") return (found as Activity[]).map((a) => (answers[`/runs/${a.detail.run}`] ? a : { ...a, detail: { ...a.detail, run: undefined } })) as T;
  if (found === undefined) throw new ApiError(404, "The demo has no recording of this page.");
  return found as T;
}

/** The recorded launch at this moment. While it plays it is faster, and when it has ended it shows the real times. */
export async function replay(): Promise<Run> {
  const { launch } = await load(), begin = Date.parse(launch.created_at), past = (Date.now() - started) * SPEED;
  const at = (time: string | null) => (time === null ? null : Date.parse(time) - begin <= past ? new Date(started + (Date.parse(time) - begin) / SPEED).toISOString() : null);
  const status = (s: { started_at: string | null; finished_at: string | null }) => (at(s.finished_at) ? "done" as const : at(s.started_at) ? "running" as const : "waiting" as const);
  const mine = { ...launch, id: "replay", service: name || launch.service, actor: "you", recorded: launch.service };
  if (at(launch.finished_at)) return shift(mine, started + (Date.parse(launch.finished_at!) - begin) / SPEED - Date.parse(launch.finished_at!));
  return { ...mine, status: "running", created_at: new Date(started).toISOString(), finished_at: null,
    parts: launch.parts.map((p) => ({ ...p, status: status(p), started_at: at(p.started_at), finished_at: at(p.finished_at) })),
    steps: launch.steps.map((s) => ({ ...s, status: status(s), message: null, started_at: at(s.started_at), finished_at: at(s.finished_at) })) };
}
