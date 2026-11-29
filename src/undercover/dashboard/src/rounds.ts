import type { Round, RoundStage } from "./api";
import type { ChartPoint } from "./ui/Chart";

export const OPEN: RoundStage[] = [
  "first_evaluations",
  "improving",
  "awaiting_change",
  "evaluating",
  "verdict",
  "awaiting_recipe",
];

export const STEPS: [RoundStage, string][] = [
  ["first_evaluations", "First evaluations"],
  ["improving", "The improver works"],
  ["awaiting_change", "A change waits for approval"],
  ["evaluating", "Evaluations"],
  ["verdict", "The verdict"],
  ["awaiting_recipe", "A recipe waits for approval"],
  ["finished", "Finished"],
];

export function stageLabel(round: Round): string {
  const of3 = `${String(round.progress)} of 3`;
  const labels: Record<RoundStage, string> = {
    first_evaluations: `First evaluations, ${of3}`,
    improving: "The improver is working",
    awaiting_change: "A change waits for approval",
    evaluating: `Evaluations, ${of3}`,
    verdict: "The verdict is in",
    awaiting_recipe: "A recipe waits for approval",
    finished: "Finished",
    stopped: "Stopped",
  };
  return labels[round.stage];
}

export function effort(value: string | null): string {
  return value === "default" || value === null
    ? "default effort"
    : `${value} effort`;
}

export function verdict(round: Round): string {
  if (round.kept === null)
    return round.stage === "stopped" ? "Stopped" : "No version tried";
  return round.kept ? "Kept" : "Rolled back";
}

export function chartPoints(
  rounds: Round[],
  measure: "accuracy" | "grade",
): ChartPoint[] {
  const oldest = [...rounds].reverse();
  const points: ChartPoint[] = [];
  const first = oldest.find((r) => r.held_out_before);
  if (first?.held_out_before)
    points.push({
      version: first.version_before,
      value: first.held_out_before[measure],
      kept: null,
    });
  for (const round of oldest)
    if (round.version_tried !== null && round.held_out_after)
      points.push({
        version: round.version_tried,
        value: round.held_out_after[measure],
        kept: round.kept,
      });
  return points;
}

/** What approving or rejecting a proposal leads to, for the confirmation. */
export function consequence(
  answer: "approve" | "reject",
  kind: "change" | "recipe",
): string {
  if (answer === "reject")
    return "The improver gets your reason and may propose again.";
  if (kind === "change")
    return "The improver then evaluates the new version, and our rule keeps it or rolls it back.";
  return "The improver follows this recipe from the next round.";
}
