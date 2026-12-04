import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  server: {
    // `databricks apps run-local` serves the app behind a local proxy on 8001 that
    // signs you in as Databricks' would, so the dev server sends /api there.
    proxy: { "/api": process.env.UNDERCOVER_APP ?? "http://localhost:8001" },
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
