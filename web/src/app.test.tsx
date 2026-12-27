import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, RouterProvider } from "@tanstack/react-router";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { App, Incident, Me, Preview, Run, Service } from "./api";
import { AppsPage } from "./pages/apps";
import { Create } from "./pages/create";
import { IncidentsPage } from "./pages/incidents";
import { Launch } from "./pages/launch";
import { draw, MapPage } from "./pages/map";
import { PreviewsPage } from "./pages/previews";
import { SecurityPage } from "./pages/security";
import { ServicePage } from "./pages/service";
import { Services } from "./pages/services";
import { Shell } from "./shell";

const ME: Me = { login: "riya", role: "developer", max_services: 3, org: "org", service_url: "http://{}.localhost" };
const RUN: Run = {
  id: "r1", service: "orders", kind: "create", status: "succeeded", actor: "riya", error: null, leftovers: [], data: {}, parts: [],
  created_at: "2026-12-23T10:00:00Z", finished_at: "2026-12-23T10:02:43Z",
  steps: ["check", "repo"].map((name) => ({ name, status: "done", attempts: 1, message: null, started_at: "2026-12-23T10:00:00Z", finished_at: "2026-12-23T10:00:05Z" })),
};
const ORDERS: Service = {
  name: "orders", template: "python-api", postgres: true, valkey: false, owner: "riya", status: "live", health: "healthy", health_message: null, may_manage: true,
  commit: "abcdef0123", digest: "sha256:123", created_at: RUN.created_at, url: "http://orders.localhost", repo: "https://github.com/org/orders", security: { signed: true, scanned: true, sbom: false, packages: null, limits: true, probes: true, locked: null }, depends_on: [], alerts: [], protection: { level: null, confirmed: false, problem: null, readiness: { rollout: true, probes: true, limits: true, metrics: true, tests: true } }, latest_run: RUN,
};
const PREVIEW: Preview = { service: "orders", number: 7, title: "Add a page", author: "riya", commit: "abcdef0123", state: "ready", message: null, created_at: RUN.created_at, ready_at: RUN.created_at, ends_at: new Date(Date.now() + 5 * 3_600_000 + 60_000).toISOString(), url: "http://orders-pr-7.localhost", pull_request: "https://github.com/org/orders/pull/7", may_end: true };
const CART: App = { namespace: "shop", name: "cart", kind: "Rollout", wanted: null, level: null, confirmed: false, problem: null, only_watch: null, readiness: { rollout: true, probes: true, limits: false, metrics: true } };
type Reply = [number, unknown] | "offline";
let replies: Record<string, Reply>, sent: [string, string][];

beforeEach(() => {
  replies = { "/api/auth/me": [200, ME], "/api/services": [200, [ORDERS]], "/api/activity": [200, []], "/api/incidents": [200, []], "/api/apps": [200, [CART]], "/api/previews": [200, [PREVIEW]], "/api/incidents?service=orders": [200, []], "/api/services/orders": [200, ORDERS], "/api/services/orders/runs": [200, [RUN]], "/api/services/orders/deletion": [200, { will: ["Permanently delete the data in its Postgres."] }], "/api/runs/r1": [200, RUN] };
  sent = [];
  vi.stubGlobal("scrollTo", () => {});
  vi.stubGlobal("matchMedia", () => ({ matches: false }));
  vi.stubGlobal("DOMMatrixReadOnly", class { m22 = 1; });
  vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
  Element.prototype.scrollTo = () => {};
  Element.prototype.scrollIntoView = () => {};
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    if (init.method !== "GET") sent.push([`${init.method} ${url}`, String(init.body)]);
    const reply = replies[`${init.method} ${url}`] ?? replies[url] ?? [404, { detail: "nothing here" }];
    if (reply === "offline") throw new TypeError("no network");
    return new Response(JSON.stringify(reply[1]), { status: reply[0], headers: { "content-type": "application/json" } });
  });
});
afterEach(cleanup);

function open(path: string) {
  const root = createRootRoute({ component: Shell });
  const page = (path: string, component: () => React.ReactNode) => createRoute({ getParentRoute: () => root, path, component });
  const router = createRouter({ routeTree: root.addChildren([page("/services", Services), page("/services/$name", ServicePage), page("/services/$name/$tab", ServicePage), page("/create", Create), page("/runs/$id", Launch), page("/incidents", IncidentsPage), page("/apps", AppsPage), page("/previews", PreviewsPage), page("/security", SecurityPage), page("/map", MapPage)]), history: createMemoryHistory({ initialEntries: [path] }) });
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><RouterProvider router={router as never} /></QueryClientProvider>);
  return { user: userEvent.setup(), router };
}

test("a stranger sees the front page, and comes back to the wanted page after signing in", async () => {
  replies["/api/auth/me"] = [401, { detail: "Sign in first." }];
  open("/services/orders");
  const links = await screen.findAllByRole("link", { name: "Sign in with GitHub" });
  expect(links[0]!.getAttribute("href")).toBe("/api/auth/login?next=%2Fservices%2Forders");
});

test("a failed build on main is shown on every tab, with a link to GitHub", async () => {
  replies["/api/services/orders"] = [200, { ...ORDERS, failed_build: { commit: "fedcba9876", url: "https://github.com/org/orders/actions/runs/5", ended_with: "failure" } }];
  open("/services/orders/security");
  expect((await screen.findByRole("link", { name: /See the build/ })).getAttribute("href")).toBe("https://github.com/org/orders/actions/runs/5");
  expect(screen.getByText(/^The newest build failed/).closest("[role=status]")?.textContent).toContain("fedcba9");
  expect((await axe.run(document.body, { rules: { "color-contrast": { enabled: false } } })).violations).toEqual([]);
});

test("a service without a failed build says nothing about builds", async () => {
  open("/services/orders");
  await screen.findByRole("heading", { name: "orders" });
  expect(screen.queryByText(/The newest build/)).toBeNull();
});

test("the menu works with the keyboard and explains each entry", async () => {
  const { user } = open("/services");
  const button = await screen.findByRole("button", { name: "Services" });
  button.focus();
  await user.keyboard("{ArrowDown}");
  await waitFor(() => expect(document.activeElement?.textContent).toContain("All services"));
  await user.keyboard("{ArrowDown}");
  expect(document.querySelector(".panel .glimpse")?.textContent).toContain("Owner: riya");
  await user.keyboard("{Escape}");
  expect(document.querySelector(".panel")).toBeNull();
  expect(document.activeElement).toBe(button);
});

test("the form shows the backend's reason, and creates only a good name", async () => {
  replies["/api/names?name=postgres"] = [200, { problem: "'postgres' is reserved. Choose another name." }];
  replies["/api/names?name=mailer"] = [200, { problem: null }];
  replies["POST /api/services"] = [202, { ...RUN, service: "mailer" }];
  const { user, router } = open("/create?template=python-worker");
  const name = await screen.findByLabelText("Name");
  await user.type(name, "postgres");
  expect(await screen.findByText(/is reserved/)).toBeTruthy();
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "Create service" }).disabled).toBe(true);
  await user.clear(name);
  await user.type(name, "mailer");
  await user.click(await screen.findByRole("button", { name: "Create mailer" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/runs/r1"));
  expect(sent).toEqual([["POST /api/services", JSON.stringify({ name: "mailer", template: "python-worker", postgres: false, valkey: true })]]);
});

test("a failed launch says why, and what is left over", async () => {
  replies["/api/runs/r1"] = [200, { ...RUN, status: "failed", error: "repo: GitHub refused", leftovers: [{ step: "remove_repo", message: "org/orders is still there" }] }];
  open("/runs/r1");
  expect(await screen.findByText("The launch of orders failed")).toBeTruthy();
  expect(screen.getByText("GitHub refused")).toBeTruthy();
  expect(screen.getByText("org/orders is still there")).toBeTruthy();
  expect(screen.queryByText(/was cleaned up/)).toBeNull();
});

test("delete needs the exact name", async () => {
  replies["DELETE /api/services/orders"] = [202, { ...RUN, kind: "delete" }];
  const { user } = open("/services/orders/settings");
  const button = await screen.findByRole<HTMLButtonElement>("button", { name: "Delete orders" });
  await screen.findByText(/Permanently delete/);
  await user.type(screen.getByLabelText(/to confirm/), "Orders");
  expect(button.disabled).toBe(true);
  await user.clear(screen.getByLabelText(/to confirm/));
  await user.type(screen.getByLabelText(/to confirm/), "orders");
  await user.click(button);
  await waitFor(() => expect(sent).toEqual([["DELETE /api/services/orders", '{"confirm":"orders"}']]));
});

const OLD: Run = { ...RUN, id: "r0", data: { commit: "1111111aaa", digest: "sha256:old" } };
test("a rollback shows what changes, and starts only after the second click", async () => {
  replies["/api/services/orders/runs"] = [200, [{ ...RUN, kind: "release", data: { commit: ORDERS.commit!, digest: ORDERS.digest! } }, OLD]];
  replies["/api/services/orders/rollback/r0"] = [200, { from: { commit: ORDERS.commit, digest: ORDERS.digest }, to: OLD.data, will: ["Commit the earlier image."] }];
  replies["POST /api/services/orders/rollback"] = replies["/api/runs/r1"] = [202, { ...RUN, kind: "rollback" }];
  const { user, router } = open("/services/orders/deployments");
  const buttons = await screen.findAllByRole("button", { name: /Roll back/ });
  expect(buttons.map((b) => b.getAttribute("aria-label"))).toEqual(["Roll back to 1111111"]); // not for the live version
  await user.click(buttons[0]!);
  await screen.findByText("Commit the earlier image.");
  expect(sent).toEqual([]);
  await user.click(screen.getByRole("button", { name: "Roll back" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/runs/r1"));
  expect(sent).toEqual([["POST /api/services/orders/rollback", '{"run":"r0"}']]);
  expect(await screen.findByText("orders is rolled back")).toBeTruthy();
});

test("a stopped release gives the reason, without the internal name of the step", async () => {
  replies["/api/services/orders/runs"] = [200, [{ ...RUN, kind: "release", status: "undone", error: "healthy: The new version was stopped: too slow." }]];
  open("/services/orders/deployments");
  expect(await screen.findByText("The old version kept running. The new version was stopped: too slow.")).toBeTruthy();
});

test("who may not change a service gets no way to roll back", async () => {
  replies["/api/services/orders"] = [200, { ...ORDERS, may_manage: false }];
  replies["/api/services/orders/runs"] = [200, [OLD]];
  open("/services/orders/deployments");
  await screen.findByText(/Done after/);
  expect(screen.queryByRole("button", { name: /Roll back/ })).toBeNull();
});

test("dependencies are saved as chosen, also when one of them is gone", async () => {
  replies["/api/services"] = [200, [ORDERS, { ...ORDERS, name: "emails" }]];
  replies["/api/services/orders"] = [200, { ...ORDERS, depends_on: ["gone"] }];
  replies["PUT /api/services/orders/dependencies"] = [202, { ...RUN, kind: "settings" }];
  const { user } = open("/services/orders/settings");
  await screen.findByText("doesn't exist any more");
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "Save" }).disabled).toBe(true);
  await user.click(screen.getByLabelText(/gone/));
  await user.click(screen.getByLabelText("emails"));
  await user.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(sent).toEqual([["PUT /api/services/orders/dependencies", '{"depends_on":["emails"]}']]));
});

const TIMES = [0, 30, 60, 90];
const METRICS = { times: TIMES, goal: { objective: 0.995, left: 0.5 }, charts: [
  { title: "Failed requests", unit: "share", values: [null, 0.25, 0.5, null], line: { name: "Alert", value: 0.05 } },
  { title: "Memory", unit: "bytes", values: [null, null, null, null], line: null }] };
test("metrics show the numbers, the gaps and what fires", async () => {
  replies["/api/services/orders/metrics?hours=1"] = [200, METRICS];
  replies["/api/services/orders"] = [200, { ...ORDERS, health: "alerting", alerts: [{ name: "ServiceHighErrorRate", severity: "critical", since: RUN.created_at, summary: "orders: 50% of requests fail", store: null }] }];
  open("/services/orders/metrics");
  expect(await screen.findByRole("img", { name: "Failed requests: latest 50.0%, highest 50.0%" })).toBeTruthy();
  expect(screen.getByRole("img", { name: "Memory: nothing measured" })).toBeTruthy();
  expect(screen.getByText("orders: 50% of requests fail")).toBeTruthy();
  expect(screen.getByText("50% of the allowed failures left")).toBeTruthy();
  expect(document.querySelector(".series")!.getAttribute("d")).toBe("M1 50L1 50L2 0"); // a gap is a gap, not a zero
});

test("logs can be searched", async () => {
  const line = { id: "1", at: 0, pod: "orders-1", level: "ERROR", message: "database unavailable", more: { status: 503 } };
  replies["/api/services/orders/logs?search=&problems=false&hours=1"] = [200, [line]];
  replies["/api/services/orders/logs?search=a%26b&problems=true&hours=1"] = [200, []];
  const { user } = open("/services/orders/logs");
  expect((await screen.findByText(/database unavailable/)).textContent).toContain("status=503");
  await user.click(screen.getByRole("button", { name: "Problems only" }));
  await user.type(screen.getByLabelText("Search the logs"), "a&b");
  await screen.findByText(/No line matches/);
});

test("the map puts callers left of what they need, also in a circle", () => {
  const make = (name: string, ...depends_on: string[]): Service => ({ ...ORDERS, name, postgres: name === "c", depends_on });
  const at = (services: Service[]) => Object.fromEntries(draw(services).nodes.map((n) => [n.id, n.position.x / 300]));
  expect(at([make("c"), make("a", "b", "c"), make("b", "c")])).toEqual({ a: 0, b: 1, c: 2, "c/Postgres": 3 });
  expect(at([make("a", "b"), make("b", "a")])).toEqual({ a: 0, b: 1 });
  expect(at([make("a", "gone")])).toEqual({ a: 0, gone: 1 });
});

test("a viewer sees no button that would be refused", async () => {
  replies["/api/auth/me"] = [200, { ...ME, role: "viewer" }];
  replies["/api/services"] = [200, [{ ...ORDERS, may_manage: false }]];
  open("/services");
  await screen.findByText("orders");
  expect(screen.queryByText("Create a service")).toBeNull();
  expect(screen.queryByRole("button", { name: "Create" })).toBeNull();
});

test("the scorecard tells a gap from a check that isn't done, and says how to close the gap", async () => {
  open("/security");
  await screen.findByText("1 gap");
  expect(screen.getByText(/This version was built without a list/)).toBeTruthy();
  expect(screen.queryByText(/It needs runAsNonRoot/)).toBeNull();
  cleanup();
  replies["/api/services"] = [200, [{ ...ORDERS, security: { ...ORDERS.security, sbom: true, packages: 106 } }]];
  open("/security");
  await screen.findByText("Being checked");
});

test("without a connection the page says so", async () => {
  replies["/api/services"] = "offline";
  open("/services");
  expect(await screen.findByText("No connection to Launchpad")).toBeTruthy();
});

test("live updates come back after the API refused them, as it does while it restarts", async () => {
  const opened: { readyState: number; onerror?: () => void; onmessage?: (m: { data: string }) => void }[] = [];
  vi.stubGlobal("EventSource", class { static CLOSED = 2; readyState = 1; constructor() { opened.push(this); } close() {} });
  replies["/api/runs/r1"] = [200, { ...RUN, status: "running", finished_at: null }];
  open("/runs/r1");
  await waitFor(() => expect(opened).toHaveLength(1));
  opened[0]!.readyState = 2;
  opened[0]!.onerror!();
  expect(await screen.findByText(/Trying to reconnect/)).toBeTruthy();
  await waitFor(() => expect(opened).toHaveLength(2), { timeout: 5_000 });
  opened[1]!.onmessage!({ data: JSON.stringify(RUN) });
  expect(await screen.findByText("orders is live")).toBeTruthy();
}, 10_000);

const story = (id: string, state: Incident["state"], events: Incident["events"], more: Partial<Incident> = {}): Incident =>
  ({ id, started: 1_798_000_000, alert: "ServiceHighErrorRate", service: "svc-orders/orders", state, approval: null, may_answer: false, events: [{ ts: 1_798_000_000, event: "alert_received" }, ...events], ...more });
const HEALED = story("i1", "healed", [{ ts: 1_798_000_001, event: "requeued", jobs: 41 }, { ts: 1_798_000_095, event: "verified" }]);
const ASKS = story("i2", "asking", [{ ts: 1_798_000_001, event: "approval_requested", runbook: "restart-service" }], { approval: { id: "a1", runbook: "restart-service", expires: 1_798_000_720 }, may_answer: true });
const with_ = (protection: Partial<Service["protection"]>, more: Partial<Service> = {}): Service => ({ ...ORDERS, ...more, protection: { ...ORDERS.protection, ...protection } });

test("a level is saved as chosen, and the badge waits for the healer", async () => {
  replies["/api/services/orders"] = [200, with_({ level: "watch", confirmed: false, problem: "The healer doesn't answer." })];
  replies["PUT /api/services/orders/healing"] = [202, { ...RUN, kind: "settings" }];
  const { user } = open("/services/orders/protection");
  expect(await screen.findByText("Watch, not confirmed")).toBeTruthy();
  expect(screen.getByText("The healer doesn't answer.")).toBeTruthy();
  expect(screen.queryByText(/^Protected/)).toBeNull();
  expect(screen.getByRole<HTMLButtonElement>("button", { name: "Save" }).disabled).toBe(true);
  await user.click(screen.getByLabelText(/Auto-heal/));
  await user.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(sent).toEqual([["PUT /api/services/orders/healing", '{"level":"auto"}']]));
});

test("protection can be switched off", async () => {
  replies["/api/services/orders"] = [200, with_({ level: "auto", confirmed: true })];
  replies["PUT /api/services/orders/healing"] = [202, { ...RUN, kind: "settings" }];
  const { user } = open("/services/orders/protection");
  expect(await screen.findByText("Protected: Auto-heal")).toBeTruthy();
  await user.click(screen.getByLabelText(/^Off/));
  await user.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(sent).toEqual([["PUT /api/services/orders/healing", '{"level":null}']]));
});

test("a protection test asks twice, and only where it is safe", async () => {
  replies["/api/services/orders"] = [200, with_({ level: "auto", confirmed: true })];
  replies["POST /api/services/orders/drill"] = [202, { ...RUN, kind: "drill" }];
  const { user } = open("/services/orders/protection");
  await user.click(await screen.findByRole("button", { name: "Every answer takes 2 seconds longer" }));
  await user.click(screen.getByRole("button", { name: "Test protection" }));
  expect(sent).toEqual([]);
  await user.click(screen.getByRole("button", { name: "Break it now" }));
  await waitFor(() => expect(sent).toEqual([["POST /api/services/orders/drill", '{"fault":"latency"}']]));
  cleanup();
  replies["/api/services/orders"] = [200, with_({ level: "auto", confirmed: true, readiness: { ...ORDERS.protection.readiness, tests: false } })];
  open("/services/orders/protection");
  expect((await screen.findByRole<HTMLButtonElement>("button", { name: "Test protection" })).disabled).toBe(true);
  expect(screen.getByText("First switch the test switches on.")).toBeTruthy();
});

test("the healer's question is answered on the website, by who may", async () => {
  replies["/api/incidents"] = [200, [ASKS, HEALED]];
  replies["POST /api/approvals/a1"] = [200, { result: "blocked: orders is on watch" }];
  const { user } = open("/incidents");
  expect(await screen.findByText(/May it restart it\?/)).toBeTruthy();
  replies["/api/incidents"] = [200, [{ ...ASKS, state: "needs_human", approval: null }]];
  await user.click(screen.getByRole("button", { name: "Yes, do it" }));
  await waitFor(() => expect(sent).toEqual([["POST /api/approvals/a1", '{"approve":true}']]));
  expect(await screen.findByText(/on watch/)).toBeTruthy();
  cleanup();
  replies["/api/incidents"] = [200, [{ ...ASKS, may_answer: false }]];
  open("/incidents");
  await screen.findByText(/Only the owner/);
  expect(screen.queryByRole("button", { name: "Yes, do it" })).toBeNull();
});

test("another app is protected by an admin, and only as far as it can be", async () => {
  replies["/api/auth/me"] = [200, { ...ME, role: "admin" }];
  replies["/api/apps"] = [200, [CART, { ...CART, name: "mail", only_watch: "It is a Deployment." }]];
  replies["PUT /api/apps/shop/cart/healing"] = [202, {}];
  const { user } = open("/apps");
  expect(await screen.findAllByText(/no CPU and memory limits/)).toHaveLength(2);
  expect(screen.queryByRole("button", { name: "Auto-heal for mail" })).toBeNull();
  await user.click(screen.getByRole("button", { name: "Auto-heal for cart" }));
  await waitFor(() => expect(sent).toEqual([["PUT /api/apps/shop/cart/healing", '{"level":"auto"}']]));
  cleanup();
  replies["/api/auth/me"] = [200, ME];
  open("/apps");
  await screen.findByText("Only an admin can change this.");
  expect(screen.queryByRole("button", { name: /for cart/ })).toBeNull();
});

test("a preview shows its address and its time, and can be ended", async () => {
  replies["DELETE /api/previews/orders/7"] = [202, {}];
  const { user } = open("/previews");
  expect((await screen.findByRole("link", { name: /Open the preview/ })).getAttribute("href")).toBe("http://orders-pr-7.localhost");
  expect(screen.getByText(/ends in 5 h/)).toBeTruthy();
  await user.click(screen.getByRole("button", { name: /End the preview/ }));
  await waitFor(() => expect(sent).toEqual([["DELETE /api/previews/orders/7", "undefined"]]));
  cleanup();
  replies["/api/previews"] = [200, [{ ...PREVIEW, state: "waiting", url: null, ends_at: null, message: "All 2 places for previews are taken." }]];
  open("/previews");
  await screen.findByText(/places for previews are taken/);
  expect(screen.queryByRole("link", { name: /Open the preview/ })).toBeNull();
});

// Contrast needs a real browser: docs/design.md has the measured values
test.each([["/services", "Create a service"], ["/services/orders", "Running now"], ["/services/orders/deployments", /Done after/], ["/services/orders/settings", /Permanently delete/], ["/services/orders/security", "What is proven about this version"], ["/services/orders/metrics", "The same as numbers"], ["/services/orders/logs", /No line|wrote nothing/], ["/map", "In words"], ["/apps", "cart"], ["/previews", /Add a page/], ["/services/orders/protection", "None so far."], ["/incidents", /41 stuck/], ["/security", "1 gap"], ["/create", "What will be created"], ["/runs/r1", "orders is live"]])("%s has no accessibility faults", async (path, text) => {
  replies["/api/services/orders/metrics?hours=1"] = [200, METRICS];
  replies["/api/services/orders/logs?search=&problems=false&hours=1"] = [200, []];
  replies["/api/incidents"] = [200, [ASKS, HEALED]];
  open(path);
  await screen.findByText(text);
  const { violations } = await axe.run(document.body, { rules: { "color-contrast": { enabled: false } } });
  expect(violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.html).join(" ")}`)).toEqual([]);
});
