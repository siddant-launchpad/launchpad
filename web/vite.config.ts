import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";

/** What a shared link to the public demo shows. The real website runs in private, so it needs none of this. */
const shared = (): Plugin => {
  const at = "https://siddant-launchpad.github.io/launchpad/", title = "Launchpad: from one form to a running, signed service";
  const tags = { "og:type": "website", "og:url": at, "og:title": title, "og:description": "An open-source internal developer platform on Kubernetes. Try the demo in one minute: real recorded data, nothing to install.",
    "og:image": `${at}preview.png`, "og:image:width": "1200", "og:image:height": "630", "og:image:alt": "The launch page of Launchpad: seven steps from Check to Healthy" };
  return {
    name: "shared-link",
    transformIndexHtml: (html) => ({ html: html.replace("<title>Launchpad</title>", `<title>${title}</title>`), tags: [
      ...Object.entries(tags).map(([property, content]) => ({ tag: "meta", attrs: { property, content }, injectTo: "head" as const })),
      { tag: "meta", attrs: { name: "twitter:card", content: "summary_large_image" }, injectTo: "head" }] }),
  };
};

export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwindcss(), mode === "demo" && shared()],
  build: { assetsInlineLimit: 0 }, // the page may load only files from its own address, so nothing is inlined
  test: { environment: "jsdom", environmentOptions: { jsdom: { url: "http://launchpad.localhost" } } },
}));
