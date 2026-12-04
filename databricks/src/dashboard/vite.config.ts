import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // .env sits at the root of databricks/; Vitest reads no .env at all.
  envDir: process.env.VITEST
    ? false
    : fileURLToPath(new URL("../..", import.meta.url)),
  server: {
    // On a laptop there's no Databricks proxy in front of the backend, so the dev
    // server says who is signed in, as the proxy would: UNDERCOVER_HANDLER_EMAIL.
    proxy: {
      "/api": {
        target: process.env.UNDERCOVER_API ?? "http://127.0.0.1:8000",
        headers: {
          "X-Forwarded-Email": process.env.UNDERCOVER_HANDLER_EMAIL ?? "",
        },
      },
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["src/test-setup.ts"],
    coverage: {
      include: ["src/**"],
      exclude: ["src/main.tsx"],
      thresholds: { statements: 80 },
    },
  },
});
