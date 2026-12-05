import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
import { applyTheme, savedTheme } from "./ui/theme";

applyTheme(savedTheme());

const root = document.getElementById("root");
if (!root) throw new Error("index.html has no #root element");

const { App } = await import("./App");
createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
