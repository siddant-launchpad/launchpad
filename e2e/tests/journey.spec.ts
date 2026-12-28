import { type BrowserContext, expect, test } from "@playwright/test";

const signIn = (context: BrowserContext, who: string) => context.addCookies([{ name: "session", value: `key-of-${who}`, domain: "localhost", path: "/", httpOnly: true, sameSite: "Lax" }]);

test("a stranger sees what it is, and no data", async ({ page }) => {
  await page.goto("/services");
  await expect(page.getByRole("link", { name: "Sign in with GitHub" }).first()).toBeVisible();
  expect((await page.request.get("/api/services")).status()).toBe(401);
});

test("a visitor without a role can look, but gets no way to create", async ({ page, context }) => {
  await signIn(context, "guest");
  await page.goto("/services");
  await expect(page.getByText("You can look around.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Create" })).toHaveCount(0);
  expect((await page.request.post("/api/services", { data: { name: "sneaky", template: "python-api" }, headers: { origin: "http://localhost:8020" } })).status()).toBe(403);
});

test("from the form to a protected service, and out again", async ({ page, context }) => {
  await signIn(context, "riya");
  await test.step("create it from the form", async () => {
    await page.goto("/create");
    await page.getByLabel("Name").fill("Orders");
    await expect(page.getByText(/Use 3 to 30 characters/)).toBeVisible();   // the backend's own rule, while typing
    await page.getByLabel("Name").fill("orders");
    await page.getByRole("button", { name: "Create orders" }).click();
    await expect(page).toHaveURL(/\/runs\//);
  });
  await test.step("refresh midway without losing it", async () => {
    await expect(page.getByRole("heading", { name: "Launching orders" })).toBeVisible();
    await page.reload();
    await expect(page.getByRole("heading", { name: "orders is live" })).toBeVisible({ timeout: 45_000 });
  });
  await test.step("open it", async () => {
    await page.getByRole("link", { name: "See orders" }).click();
    await expect(page.getByText("Healthy").first()).toBeVisible();
    await expect(page.getByRole("link", { name: /Open orders/ })).toHaveAttribute("href", "http://orders.localhost");
  });
  await test.step("switch protection on, and see the badge only when the healer agrees", async () => {
    await page.getByRole("tab", { name: "protection" }).click();
    await expect(page.getByText("Not protected")).toBeVisible();
    await page.getByText("Auto-heal", { exact: true }).click();
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByRole("heading", { name: "orders is changed" })).toBeVisible();
    await page.getByRole("link", { name: "See orders" }).click();
    await expect(page.getByText("Protected: Auto-heal")).toBeVisible();
  });
  await test.step("test the protection", async () => {
    await page.getByRole("button", { name: "Turn test switches on" }).click();
    await expect(page.getByRole("heading", { name: "orders is changed" })).toBeVisible();
    await page.getByRole("link", { name: "See orders" }).click();
    await page.getByRole("button", { name: "Test protection" }).click();
    await page.getByRole("button", { name: "Break it now" }).click();
    await expect(page.getByRole("heading", { name: "orders passed its protection test" })).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText(/It was repaired/)).toBeVisible();
  });
  await test.step("a pull request gets a preview, and closing it removes the preview", async () => {
    await page.request.post("/stage/pull-request/orders/7");
    await page.goto("/previews");
    await expect(page.getByRole("link", { name: /Open the preview/ })).toHaveAttribute("href", "http://orders-pr-7.localhost", { timeout: 30_000 });
    await page.request.delete("/stage/pull-request/orders");
    await expect(page.getByText("No open pull requests")).toBeVisible({ timeout: 30_000 });
  });
  await test.step("delete it, only after typing its name", async () => {
    await page.goto("/services/orders/settings");
    await expect(page.getByRole("button", { name: "Delete orders" })).toBeDisabled();
    await page.getByLabel(/to confirm/).fill("orders");
    await page.getByRole("button", { name: "Delete orders" }).click();
    await expect(page.getByRole("heading", { name: "orders is deleted" })).toBeVisible({ timeout: 30_000 });
    await page.getByRole("link", { name: "Back to my services" }).click();
    await expect(page.getByText("No services yet")).toBeVisible();
  });
});

test("the public demo shows recorded data and talks to nobody", async ({ page }) => {
  const strangers: string[] = [], faults: string[] = [];
  page.on("request", (r) => { if (!r.url().startsWith("http://localhost:8021/") && !r.url().startsWith("data:")) strangers.push(r.url()); });
  page.on("request", (r) => { if (r.url().includes("/api/")) strangers.push(r.url()); });
  page.on("pageerror", (e) => faults.push(e.message));
  await page.goto("http://localhost:8021/");
  await expect(page.getByText("Demo: real data, recorded on 24 December 2026")).toBeVisible();
  for (const path of ["services", "map", "security", "incidents", "previews", "apps", "activity", "services/orders/metrics", "services/orders/logs", "services/orders/protection", "services/orders/deployments", "tour/refused", "tour/healed"]) {
    await page.goto(`http://localhost:8021/#/${path}`);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.getByText(/could not answer|no recording/)).toHaveCount(0);
  }
  await page.goto("http://localhost:8021/#/create");
  await page.getByLabel("Name").fill("my-service");
  await page.getByRole("button", { name: "Create my-service" }).click();
  await expect(page.getByRole("heading", { name: "my-service is live" })).toBeVisible({ timeout: 50_000 });
  await page.getByRole("link", { name: "See invoices, the recorded service" }).click();   // never a page without a recording
  await expect(page.getByRole("heading", { level: 1, name: "invoices" })).toBeVisible();
  expect(strangers).toEqual([]);
  expect(faults).toEqual([]);
});

test("the demo's tour works on a phone, from the first page to the last step", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  const tour = page.getByRole("region", { name: "Tour" });
  const step = async (title: string) => {
    await expect(tour.getByText(title)).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  };
  await page.goto("http://localhost:8021/");
  await expect(page.getByRole("link", { name: "View on GitHub" }).last()).toBeInViewport();
  await page.getByRole("link", { name: "Take the 1-minute tour" }).click();
  await step("Create a service");
  await tour.getByRole("button", { name: "Launch my-service" }).click();
  await step("Watch the launch");
  await expect(page.getByText(/A replay, 8 times faster, of the real launch of invoices/)).toBeVisible();
  await expect(page.getByRole("heading", { name: "my-service is live" })).toBeVisible({ timeout: 50_000 });
  await tour.getByRole("link", { name: "Next: a refused image" }).click();
  await step("An unsigned image is refused");
  await tour.getByRole("link", { name: "Next: a repair" }).click();
  await step("A broken service is healed");
  await expect(page.getByText("Verified: the alert stayed clear for a minute.")).toBeVisible();
  await tour.getByRole("button", { name: "Look around" }).click();
  await expect(page.getByRole("heading", { name: "My services" })).toBeVisible();
  await expect(tour).toHaveCount(0);
});

test("the tour can be skipped at once, and a typed name launches too", async ({ page }) => {
  await page.goto("http://localhost:8021/#/create?tour");
  await page.getByLabel("Name").fill("hello");
  await page.getByRole("button", { name: "Create hello" }).click();
  await expect(page.getByRole("region", { name: "Tour" }).getByText("Watch the launch")).toBeVisible();
  await page.getByRole("button", { name: "Skip" }).click();
  await expect(page.getByRole("region", { name: "Tour" })).toHaveCount(0);
});
