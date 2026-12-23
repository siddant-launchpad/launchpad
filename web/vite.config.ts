import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: { assetsInlineLimit: 0 }, // the page may load only files from its own address, so nothing is inlined
  test: { environment: "jsdom", environmentOptions: { jsdom: { url: "http://launchpad.localhost" } } },
});
