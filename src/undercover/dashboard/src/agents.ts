/** How many claim agents a dispatch or an evaluation can run at once. */
export const MAX_AGENTS = 25;
export const START_AGENTS = "3";

export function validAgents(value: string): boolean {
  const n = Number(value);
  return Number.isInteger(n) && n >= 1 && n <= MAX_AGENTS;
}
