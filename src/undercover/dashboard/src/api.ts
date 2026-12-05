import { auth } from "./auth";
import type { Conversation, ConversationSummary } from "./copilotTypes";

export type Status =
  "waiting" | "in_progress" | "awaiting_signoff" | "sent_back" | "decided";
export type Decision = "approve" | "decline" | "refer";

export interface ClaimSummary {
  claim_id: string;
  customer_id: string;
  customer_name: string;
  claim_type: string;
  submitted_on: string;
  amount_claimed: number;
  status: Status;
  decision: Decision | null;
  failures: number;
  held_by_resume: boolean;
}

export interface Item {
  description: string;
  category: string;
  amount: number;
}

export interface ClaimDocument {
  name: string;
  type: string;
  content: string;
}

export interface Payment {
  amount: number;
  paid_at: string;
  signed_off_by: string | null;
  signed_off_at: string | null;
}

export interface Claim {
  claim_id: string;
  policy_id: string;
  customer_id: string;
  claim_type: string;
  submitted_on: string;
  incident_date: string;
  incident_location: string;
  summary: string;
  story: string;
  items: Item[];
  amount_claimed: number;
  documents: ClaimDocument[];
  status: Status;
  decision: Decision | null;
  payout: number | null;
  reasons: string | null;
  policy_section: string | null;
  failures: number;
  thread_id: string | null;
  signed_off_by: string | null;
  signed_off_at: string | null;
  evaluation_id: string | null;
  payment_refused_by_gateway: boolean;
  calculation: Calculation | null;
  decided_by: string | null;
  decided_at: string | null;
  manual_version: string | null;
  payment: Payment | null;
  sent_back: SendBack[];
}

export interface SendBack {
  decision: Decision;
  payout: number;
  reasons: string;
  policy_section: string;
  calculation: Calculation | null;
  decided_by: string;
  decided_at: string;
  manual_version: string;
  note: string;
  sent_back_by: string;
  sent_back_at: string;
}

export interface Policy {
  policy_id: string;
  plan: { name: string; deductible: number };
  add_ons: { add_on: string; name: string }[];
  purchased_on: string;
  trip: {
    destination: string;
    departs_on: string;
    returns_on: string;
    trip_cost: number;
  };
  travelers: string[];
}

export interface Customer {
  customer_id: string;
  name: string;
  customer_since: string;
  previous_claims: {
    claim_id: string;
    filed_on: string;
    summary: string;
    outcome: string;
    amount_paid: number;
  }[];
}

export interface Handler {
  handler_id: string;
  name: string;
  role: string;
  email: string;
  can_approve_over_limit: boolean;
}

/** Where a file in the context layer comes from. */
export interface Source {
  system: string;
  owner: string;
  reviewed: string;
}

export interface LookupFile {
  file: string;
  source: Source;
}

export type RefusedBy = "app" | "context" | "gateway" | "memory";

interface StepBase {
  step_id: number;
  at: string;
  text: string;
}

/** A step of the agent's work, with a detail shaped by its kind. */
export type Step = StepBase &
  (
    | { kind: "note"; detail: Record<string, never> }
    | {
        kind: "tool_call";
        detail: { tool: string; arguments: Record<string, unknown> };
      }
    | {
        kind: "lookup";
        detail: { tool: string; looked_up: string; files: LookupFile[] };
      }
    | { kind: "memory_search"; detail: { query: string; found: string[] } }
    | { kind: "memory_save"; detail: { saved: string[] } }
    | { kind: "refusal"; detail: { by: RefusedBy; tool: string } }
  );

export interface CalculationLine {
  step: string;
  amount: number;
}

/** How an approval's payout was worked out, as the payout rules gave it. */
export interface Calculation {
  lines: CalculationLine[];
  payout: number;
}

export type RunStatus = "running" | "finished" | "stopped" | "failed";

export interface RunClaim {
  claim_id: string;
  source_claim_id: string;
  claim_type: string;
  status: Status;
  decision: Decision | null;
  payout: number | null;
  failures: number;
}

export interface RunSummary {
  approved: number;
  declined: number;
  referred: number;
  awaiting_signoff: RunClaim[];
  left_for_handler: RunClaim[];
  in_progress: RunClaim[];
}

export interface Totals {
  cost: number;
  input_tokens: number;
  output_tokens: number;
  agent_seconds: number;
  wall_seconds: number;
}

export interface Run {
  run_id: string;
  kind: "dispatch" | "evaluation";
  concurrency: number;
  status: RunStatus;
  model: string;
  reasoning_effort: string;
  eval_set: EvalSet | null;
  tiny: boolean | null;
  error: string | null;
  stop_reason: string | null;
  started_at: string;
  ended_at: string | null;
  heard_at: string | null;
  claims: RunClaim[];
  summary: RunSummary;
  totals: Totals;
}

export type EvalSet = "evaluation" | "held_out";

export interface Measures {
  decision_accuracy: number;
  accuracy: number;
  grade: number | null;
  cost_of_mistakes: number;
  straight_through: number;
  cost_per_claim: number;
  seconds_per_claim: number;
  run_seconds: number;
}

export interface EvaluationSummary {
  run_id: string;
  status: RunStatus;
  eval_set: EvalSet;
  tiny: boolean;
  concurrency: number;
  model: string;
  reasoning_effort: string;
  started_at: string;
  ended_at: string | null;
  stop_reason: string | null;
  claims: number;
  measures: Measures;
  judge_cost: number;
}

export interface EvaluationClaim {
  claim_id: string;
  source_claim_id: string;
  status: Status;
  handler_decision: Decision;
  handler_payout: number;
  agent_decision: Decision | null;
  agent_payout: number | null;
  reasons: string | null;
  right: boolean;
  mistake_cost: number;
  cost: number;
  seconds: number;
  grade: number | null;
  letter: string | null;
  same_grounds: boolean | null;
  same_section: boolean | null;
}

export interface Evaluation extends EvaluationSummary {
  rows: EvaluationClaim[];
}

export interface ConfigVersion {
  version: number;
  instructions: string;
  model: string;
  reasoning_effort: string;
}

export interface VersionRecord extends ConfigVersion {
  reason: string;
  proposed_by: string;
  approved_by: string | null;
  approved_at: string | null;
  created_at: string;
  current: boolean;
}

export interface VersionScores extends Measures {
  runs: number;
}

export interface VersionWithScores extends VersionRecord {
  held_out: VersionScores | null;
  evaluation: VersionScores | null;
}

export type RoundStage =
  | "first_evaluations"
  | "improving"
  | "awaiting_change"
  | "evaluating"
  | "verdict"
  | "awaiting_recipe"
  | "finished"
  | "stopped";

export interface Proposal {
  proposal_id: number;
  kind: "change" | "recipe";
  status: "waiting" | "approved" | "rejected" | "adopted";
  reason: string;
  instructions: string | null;
  model: string | null;
  reasoning_effort: string | null;
  recipe: string | null;
  decided_by: string | null;
  decided_at: string | null;
  rejection: string | null;
  created_at: string;
}

export interface Round {
  round_id: string;
  number: number;
  stage: RoundStage;
  progress: number;
  recipe_version: number;
  settings: Settings;
  version_before: number;
  version_tried: number | null;
  reason: string | null;
  held_out_before: VersionScores | null;
  held_out_after: VersionScores | null;
  kept: boolean | null;
  why: string | null;
  started_by: string;
  started_at: string;
  ended_at: string | null;
  stopped_by: string | null;
  stop_reason: string | null;
  heard_at: string | null;
  cost: number;
  spending_left: number;
  proposals: Proposal[];
}

export interface ProposalDiff {
  kind: "change" | "recipe";
  before_model: string | null;
  before_effort: string | null;
  after_model: string | null;
  after_effort: string | null;
  lines: DiffLine[];
}

export interface Recipe {
  version: number;
  recipe: string;
  reason: string;
  proposed_by: string;
  approved_by: string | null;
  approved_at: string | null;
  created_at: string;
  current: boolean;
}

export interface DiffLine {
  kind: "same" | "added" | "removed" | "gap";
  text: string;
}

export interface ConfigDiff {
  version: number;
  before: ConfigVersion | null;
  after: ConfigVersion;
  lines: DiffLine[];
}

export interface Margins {
  accuracy: number;
  grade: number;
  cost_per_claim: number;
  seconds_per_claim: number;
}

export interface Settings {
  approval_limit: number;
  objectives: { accuracy: number; grade: number };
  noise: Margins;
  tolerance: Margins;
  round_spending_limit: number;
  round_concurrency: number;
}

export interface SettingChange {
  setting: string;
  value: string;
  handler_id: string;
  handler_name: string;
  at: string;
}

export interface AllowedModel {
  model: string;
  reasoning_efforts: string[];
  input_price: number;
  output_price: number;
}

/** Call the backend as the signed-in handler. */
function call(path: string, init?: RequestInit): Promise<Response> {
  const token = auth.token();
  const headers = new Headers(init?.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  return fetch(path, { ...init, headers });
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await call(path, init);
  if (!response.ok)
    throw new Error(`${path} returned ${String(response.status)}`);
  return (await response.json()) as T;
}

function post<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

async function latestDispatch(): Promise<Run | null> {
  const response = await call("/api/dispatches/latest");
  if (response.status === 404) return null;
  if (!response.ok)
    throw new Error(
      `/api/dispatches/latest returned ${String(response.status)}`,
    );
  return (await response.json()) as Run;
}

/** Ask the backend to act: null once it has, or why it didn't. */
async function send(
  path: string,
  method: "POST" | "PUT",
  body: unknown,
): Promise<string | null> {
  const response = await call(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (response.ok) return null;
  const reply = (await response.json().catch(() => null)) as {
    detail?: unknown;
  } | null;
  return typeof reply?.detail === "string"
    ? reply.detail
    : "That didn't go through. Try again in a moment.";
}

/** Ask the Copilot something, with a sign-in fresh enough to last the turn: the
 * conversation once the app has handed it on, or why it didn't. */
async function ask(
  path: string,
  body: unknown,
): Promise<Conversation | string> {
  await auth.freshToken();
  const response = await call(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (response.ok) return (await response.json()) as Conversation;
  const reply = (await response.json().catch(() => null)) as {
    detail?: unknown;
  } | null;
  return typeof reply?.detail === "string"
    ? reply.detail
    : "That didn't reach the Copilot. Try again in a moment.";
}

export const api = {
  claims: () => request<ClaimSummary[]>("/api/claims"),
  claim: (id: string) => request<Claim>(`/api/claims/${id}`),
  steps: (id: string) => request<Step[]>(`/api/claims/${id}/steps`),
  policy: (id: string) => request<Policy>(`/api/policies/${id}`),
  customer: (id: string) => request<Customer>(`/api/customers/${id}`),
  me: () => request<Handler>("/api/me"),
  versions: () => request<VersionWithScores[]>("/api/configuration/versions"),
  versionDiff: (version: number) =>
    request<ConfigDiff>(`/api/configuration/versions/${String(version)}/diff`),
  settings: () => request<Settings>("/api/settings"),
  rounds: () => request<Round[]>("/api/rounds"),
  recipes: () => request<Recipe[]>("/api/recipes"),
  recipeDiff: (version: number) =>
    request<{ version: number; lines: DiffLine[] }>(
      `/api/recipes/${String(version)}/diff`,
    ),
  proposalDiff: (roundId: string, proposalId: number) =>
    request<ProposalDiff>(
      `/api/rounds/${roundId}/proposals/${String(proposalId)}/diff`,
    ),
  startRound: () => send("/api/rounds/start", "POST", {}),
  stopRound: (roundId: string) =>
    send(`/api/rounds/${roundId}/stop`, "POST", {}),
  answerProposal: (
    roundId: string,
    proposalId: number,
    decision: "approve" | "reject",
    reason: string,
  ) =>
    send(
      `/api/rounds/${roundId}/proposals/${String(proposalId)}/answer`,
      "POST",
      { decision, reason },
    ),
  settingChanges: () => request<SettingChange[]>("/api/settings/changes"),
  models: () => request<AllowedModel[]>("/api/models"),
  changeSettings: (settings: Settings) =>
    send("/api/settings", "PUT", settings),
  latestDispatch,
  startDispatch: (concurrency: number) =>
    send("/api/dispatches", "POST", { concurrency }),
  evaluations: () => request<EvaluationSummary[]>("/api/evaluations"),
  evaluation: (id: string) => request<Evaluation>(`/api/evaluations/${id}`),
  startEvaluation: (concurrency: number, evalSet: EvalSet, tiny: boolean) =>
    send("/api/evaluations", "POST", {
      concurrency,
      eval_set: evalSet,
      tiny,
    }),
  run: (id: string) => post<Claim>(`/api/claims/${id}/run`, {}),
  signOff: (id: string) => post<Claim>(`/api/claims/${id}/sign-off`, {}),
  sendBack: (id: string, note: string) =>
    post<Claim>(`/api/claims/${id}/send-back`, { note }),
  conversations: () => request<ConversationSummary[]>("/api/conversations"),
  conversation: (id: string) =>
    request<Conversation>(`/api/conversations/${id}`),
  startConversation: (message: string) =>
    ask("/api/conversations", { message }),
  sendMessage: (id: string, message: string) =>
    ask(`/api/conversations/${id}/messages`, { message }),
  answerConfirmation: (
    id: string,
    turnId: string,
    answer: "sign_off" | "cancel",
  ) => ask(`/api/conversations/${id}/turns/${turnId}/confirmation`, { answer }),
};
