export type Theme = "light" | "dark" | "system";

const KEY = "undercover-theme";

/** The appearance this browser chose, or the computer's by default. */
export function savedTheme(): Theme {
  try {
    const saved = localStorage.getItem(KEY);
    return saved === "light" || saved === "dark" ? saved : "system";
  } catch {
    return "system";
  }
}

/** Show the dashboard in an appearance, and remember it in this browser. */
export function applyTheme(theme: Theme): void {
  if (theme === "system")
    document.documentElement.removeAttribute("data-theme");
  else document.documentElement.setAttribute("data-theme", theme);
  try {
    if (theme === "system") localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, theme);
  } catch {
    // Storage can be off, as in a private window; the choice lasts this visit.
  }
}
