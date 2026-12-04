import type { Decision, EvalSet, RunStatus, Status } from "./api";

const usd = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
});

export function money(amount: number): string {
  return usd.format(amount);
}

export function when(iso: string): string {
  return `${iso.slice(0, 10)} at ${iso.slice(11, 16)} UTC`;
}

export function label(code: string): string {
  const words = code.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export const statusLabels: Record<Status, string> = {
  waiting: "Waiting",
  in_progress: "In progress",
  awaiting_signoff: "Waiting for sign-off",
  sent_back: "Sent back",
  decided: "Decided",
};

export const decisionLabels: Record<Decision, string> = {
  approve: "Approve",
  decline: "Decline",
  refer: "Refer",
};

export const runLabels: Record<RunStatus, string> = {
  running: "Running",
  finished: "Finished",
  stopped: "Stopped",
  failed: "Failed",
};

export const setLabels: Record<EvalSet, string> = {
  evaluation: "Evaluation set",
  held_out: "Held-out set",
};

export function share(fraction: number): string {
  return `${String(Math.round(fraction * 100))}%`;
}

export function seconds(total: number): string {
  const minutes = Math.floor(total / 60);
  const rest = Math.round(total % 60);
  return minutes ? `${String(minutes)}m ${String(rest)}s` : `${String(rest)}s`;
}

const cents = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 4,
});

export function modelCost(amount: number): string {
  return cents.format(amount);
}

/** The judge's grade, from 0 (F) to 3 (A), or that there's none. */
export function grade(score: number | null): string {
  return score === null ? "Not graded" : `${score.toFixed(2)} of 3`;
}

export function yesNo(value: boolean | null): string {
  if (value === null) return "";
  return value ? "Yes" : "No";
}

// A claim id not already inside a link becomes a link to the claim's page. Models
// often write its hyphen as a non-breaking one, which the link straightens out.
const CLAIM_ID = /(?<![[/])\b(CLM[-\u2010\u2011\u2012\u2013](\d{4,}))\b(?!\])/g;

export function linkClaims(markdown: string): string {
  return markdown.replace(
    CLAIM_ID,
    (_, id: string, digits: string) => `[${id}](#/claims/CLM-${digits})`,
  );
}
