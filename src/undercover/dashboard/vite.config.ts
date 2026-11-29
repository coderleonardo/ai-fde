import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  // .env sits at the repo root, for the dev server and the build; variables already
  // set win, so a build also works with no .env. Vitest reads no .env at all.
  envDir: process.env.VITEST
    ? false
    : fileURLToPath(new URL("../../..", import.meta.url)),
  server: {
    proxy: { "/api": process.env.UNDERCOVER_API ?? "http://127.0.0.1:8000" },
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
