import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";
import { API_KEY } from "./src/undercover/e2e/agent";

// The tests run on their own ports and a fresh database, apart from `npm run dev`.
const backend = "http://127.0.0.1:8001";
const agent = "http://127.0.0.1:8003";
const supabase = "http://127.0.0.1:8004";
const judge = "http://127.0.0.1:8005";
const copilot = "http://127.0.0.1:8007";
const database = join(tmpdir(), `undercover-e2e-${String(Date.now())}.db`);

export default defineConfig({
  testDir: "src/undercover/e2e",
  outputDir: "src/undercover/e2e/test-results",
  reporter: "list",
  // The tests share one database, where the app keeps one piece of the agent's
  // work going at a time, so they run one after another.
  workers: 1,
  use: { baseURL: "http://localhost:5174" },
  webServer: [
    {
      // A stand-in for the agent's AgentCore app, which records what the backend sends it.
      command: "uv run -m e2e.agent_stand_in 8003",
      cwd: "src/undercover",
      url: `${agent}/ping`,
      reuseExistingServer: false,
    },
    {
      // A stand-in for Supabase Auth, which signs the handlers in.
      command: "uv run -m e2e.auth_stand_in 8004",
      cwd: "src/undercover",
      url: `${supabase}/auth/v1/.well-known/jwks.json`,
      reuseExistingServer: false,
    },
    {
      // A stand-in for the Copilot's AgentCore app, which plays a scripted turn.
      command: "uv run -m e2e.copilot_stand_in 8007",
      cwd: "src/undercover",
      url: `${copilot}/ping`,
      env: { UNDERCOVER_API: backend },
      reuseExistingServer: false,
    },
    {
      // A stand-in for the judge's Decisions endpoint on OpenRouter.
      command: "uv run -m e2e.judge_stand_in 8005",
      cwd: "src/undercover",
      url: `${judge}/docs`,
      reuseExistingServer: false,
    },
    {
      // The backend sends the agent's work to port 8003, so runs are driven through the API.
      command: "uv run -m uvicorn backend.main:app --port 8001",
      url: `${backend}/api/health`,
      env: {
        UNDERCOVER_DB: database,
        UNDERCOVER_AGENT: agent,
        UNDERCOVER_AGENT_RUNTIME: "",
        UNDERCOVER_COPILOT: copilot,
        UNDERCOVER_COPILOT_RUNTIME: "",
        VITE_SUPABASE_URL: supabase,
        OPENROUTER_URL: judge,
        OPENROUTER_API_KEY: "e2e",
        UNDERCOVER_API_KEY: API_KEY,
      },
      reuseExistingServer: false,
    },
    {
      command: "npx vite src/undercover/dashboard --port 5174 --strictPort",
      url: "http://localhost:5174",
      env: {
        UNDERCOVER_API: backend,
        VITE_SUPABASE_URL: supabase,
        VITE_SUPABASE_PUBLISHABLE_KEY: "sb_publishable_e2e",
      },
      reuseExistingServer: false,
    },
  ],
});
