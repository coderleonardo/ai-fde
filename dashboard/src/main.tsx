import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
import { applyTheme, savedTheme } from "./ui/theme";

applyTheme(savedTheme());

const root = document.getElementById("root");
if (!root) throw new Error("index.html has no #root element");

// Without Supabase's address and key the sign-in client can't be made, so say what's
// missing rather than leave a blank page. The app is loaded only once they're set.
const missing = ["VITE_SUPABASE_URL", "VITE_SUPABASE_PUBLISHABLE_KEY"].filter(
  (name) => !import.meta.env[name],
);

if (missing.length > 0) {
  createRoot(root).render(
    <main className="panel" style={{ margin: "2rem auto", maxWidth: "40rem" }}>
      <h1>Sign-in isn't set up</h1>
      <p>
        Add {missing.join(" and ")} to <code>.env</code> at the root of the
        repo, then restart <code>npm run dev</code>.
      </p>
    </main>,
  );
} else {
  const { App } = await import("./App");
  createRoot(root).render(
    <StrictMode>
      <App />
    </StrictMode>,
  );
}
