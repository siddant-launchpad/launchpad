import { defineConfig } from "@playwright/test";

const python = process.env.PYTHON ?? ".venv/bin/python";
export default defineConfig({
  testDir: "tests", timeout: 60_000, expect: { timeout: 20_000 }, workers: 1, retries: 0, reporter: "list",   // one stage, so one test at a time
  use: { baseURL: "http://localhost:8020", launchOptions: { executablePath: process.env.BROWSER_PATH || undefined }, trace: "retain-on-failure" },
  webServer: [
    { command: `cd ../backend && ${python} ../e2e/stage.py`, url: "http://localhost:8020/healthz", timeout: 60_000 },
    { command: "cd ../web && npx vite preview --outDir dist-demo --port 8021 --strictPort", url: "http://localhost:8021", timeout: 30_000 },
  ],
});
