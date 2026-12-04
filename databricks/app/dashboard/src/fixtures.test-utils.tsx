import { render } from "@testing-library/react";
import type { ReactNode } from "react";
import { vi } from "vitest";
import { SignedInContext } from "./signedIn";
import type {
  Claim,
  ClaimSummary,
  Customer,
  Handler,
  Settings,
  VersionRecord,
  Evaluation,
  EvaluationSummary,
  Policy,
  Run,
  Step,
} from "./api";

export const claim: Claim = {
  claim_id: "CLM-1001",
  policy_id: "POL-2001",
  customer_id: "CUS-3001",
  claim_type: "trip_delay",
  submitted_on: "2026-06-24",
  incident_date: "2026-06-18",
  incident_location: "Rome, Italy",
  summary: "Flight home canceled",
  story: "My flight home from Rome was canceled.",
  items: [
    { description: "Airport hotel", category: "accommodation", amount: 245 },
    { description: "Dinner and breakfast", category: "meals", amount: 95 },
  ],
  amount_claimed: 340,
  documents: [
    {
      name: "Cancellation notice",
      type: "carrier_report",
      content: "Flight MA 611 was canceled.",
    },
  ],
  status: "waiting",
  decision: null,
  payout: null,
  reasons: null,
  policy_section: null,
  failures: 0,
  thread_id: null,
  signed_off_by: null,
  signed_off_at: null,
  evaluation_id: null,
  payment_refused_by_gateway: false,
  calculation: null,
  decided_by: null,
  decided_at: null,
  manual_version: null,
  payment: null,
  sent_back: [],
};

export const summaries: ClaimSummary[] = [
  {
    claim_id: "CLM-1001",
    customer_id: "CUS-3001",
    customer_name: "Maya Patel",
    claim_type: "trip_delay",
    submitted_on: "2026-06-24",
    amount_claimed: 420,
    status: "waiting",
    decision: null,
    failures: 0,
    held_by_resume: false,
  },
  {
    claim_id: "CLM-1002",
    customer_id: "CUS-3002",
    customer_name: "Sam Ortiz",
    claim_type: "baggage",
    submitted_on: "2026-06-29",
    amount_claimed: 1250,
    status: "decided",
    decision: "decline",
    failures: 0,
    held_by_resume: false,
  },
];

export const policy: Policy = {
  policy_id: "POL-2001",
  plan: { name: "UnderCover Premium", deductible: 50 },
  add_ons: [],
  purchased_on: "2026-04-22",
  trip: {
    destination: "Rome, Italy",
    departs_on: "2026-06-10",
    returns_on: "2026-06-18",
    trip_cost: 3100,
  },
  travelers: ["Maya Patel"],
};

export const customer: Customer = {
  customer_id: "CUS-3001",
  name: "Maya Patel",
  customer_since: "2023-04-11",
  previous_claims: [
    {
      claim_id: "CLM-0412",
      filed_on: "2024-08-19",
      summary: "Checked bag arrived late",
      outcome: "approved",
      amount_paid: 140,
    },
  ],
};

const glossary = {
  system: "The policy wording",
  owner: "Legal",
  reviewed: "2026-09-01",
};
const manual = {
  system: "Claims operations",
  owner: "Head of claims operations",
  reviewed: "2026-09-01",
};

export const steps: Step[] = [
  {
    step_id: 1,
    at: "2026-11-07T10:00:01+00:00",
    kind: "note",
    text: "Security check: no instructions.",
    detail: {},
  },
  {
    step_id: 2,
    at: "2026-11-07T10:00:02+00:00",
    kind: "tool_call",
    text: 'Called undercover-context___lookup_term({"term": "Carrier"})',
    detail: {
      tool: "undercover-context___lookup_term",
      arguments: { term: "Carrier" },
    },
  },
  {
    step_id: 3,
    at: "2026-11-07T10:00:03+00:00",
    kind: "lookup",
    text: "The term Carrier",
    detail: {
      tool: "lookup_term",
      looked_up: "The term Carrier",
      files: [{ file: "glossary.yaml", source: glossary }],
    },
  },
  {
    step_id: 4,
    at: "2026-11-07T10:00:04+00:00",
    kind: "lookup",
    text: "Claims manual 9. Repeat claims",
    detail: {
      tool: "read_section",
      looked_up: "Claims manual 9. Repeat claims",
      files: [{ file: "claims_manual.md", source: manual }],
    },
  },
  {
    step_id: 5,
    at: "2026-11-07T10:00:05+00:00",
    kind: "lookup",
    text: "The term Carrier",
    detail: {
      tool: "lookup_term",
      looked_up: "The term Carrier",
      files: [{ file: "glossary.yaml", source: glossary }],
    },
  },
  {
    step_id: 6,
    at: "2026-11-07T10:00:06+00:00",
    kind: "memory_search",
    text: 'Searched memory for "earlier claims"',
    detail: { query: "earlier claims", found: ["A giraffe ate his passport."] },
  },
  {
    step_id: 7,
    at: "2026-11-07T10:00:07+00:00",
    kind: "refusal",
    text: "Claims manual section 14: an approval needs its calculation",
    detail: { by: "app", tool: "record_decision" },
  },
  {
    step_id: 8,
    at: "2026-11-07T10:00:08+00:00",
    kind: "refusal",
    text: "Tool Execution Denied",
    detail: { by: "gateway", tool: "pay_claim" },
  },
  {
    step_id: 9,
    at: "2026-11-07T10:00:09+00:00",
    kind: "memory_save",
    text: "Saved the claim and the decision to memory",
    detail: { saved: ["The claim.", "The decision."] },
  },
];

const totals = {
  cost: 0.0123,
  input_tokens: 12000,
  output_tokens: 900,
  agent_seconds: 150,
  wall_seconds: 65,
};

export const run: Run = {
  run_id: "RUN-1a2b3c4d",
  kind: "dispatch",
  concurrency: 3,
  status: "running",
  model: "qwen/qwen3.8-27b",
  reasoning_effort: "none",
  eval_set: null,
  tiny: null,
  error: null,
  stop_reason: null,
  started_at: "2026-11-07T10:00:00+00:00",
  ended_at: null,
  heard_at: null,
  claims: [
    {
      claim_id: "CLM-1001",
      source_claim_id: "CLM-1001",
      claim_type: "trip_delay",
      status: "decided",
      decision: "decline",
      payout: 0,
      failures: 0,
    },
    {
      claim_id: "CLM-1002",
      source_claim_id: "CLM-1002",
      claim_type: "baggage",
      status: "in_progress",
      decision: null,
      payout: null,
      failures: 0,
    },
  ],
  summary: {
    approved: 0,
    declined: 1,
    referred: 0,
    awaiting_signoff: [],
    left_for_handler: [],
    in_progress: [],
  },
  totals,
};

/** A reply that isn't a 200, for a route in stubFetch. */
export class Reply {
  constructor(
    readonly status: number,
    readonly body: unknown,
  ) {}
}

const measures = {
  decision_accuracy: 0.8,
  accuracy: 0.6,
  grade: 1.75,
  cost_of_mistakes: 1550,
  straight_through: 0.8,
  cost_per_claim: 0.0042,
  seconds_per_claim: 75,
  run_seconds: 130,
};

export const summary: EvaluationSummary = {
  run_id: "RUN-9f8e7d6c",
  status: "finished",
  eval_set: "held_out",
  tiny: true,
  concurrency: 5,
  model: "qwen/qwen3.8-27b",
  reasoning_effort: "none",
  started_at: "2026-11-28T10:00:00+00:00",
  ended_at: "2026-11-28T10:02:10+00:00",
  stop_reason: null,
  claims: 5,
  measures,
  judge_cost: 0.0001,
};

export const evaluation: Evaluation = {
  ...summary,
  rows: [
    {
      claim_id: "CLM-1101-9f8e7d6c",
      source_claim_id: "CLM-1101",
      status: "decided",
      handler_decision: "approve",
      handler_payout: 580,
      agent_decision: "approve",
      agent_payout: 580,
      reasons: "Covered, with receipts.",
      right: true,
      mistake_cost: 0,
      cost: 0.004,
      seconds: 70,
      grade: 2.4,
      letter: "B",
      same_grounds: true,
      same_section: true,
    },
    {
      claim_id: "CLM-1104-9f8e7d6c",
      source_claim_id: "CLM-1104",
      status: "decided",
      handler_decision: "approve",
      handler_payout: 900,
      agent_decision: "decline",
      agent_payout: 0,
      reasons: "Not covered.",
      right: false,
      mistake_cost: 1500,
      cost: 0.005,
      seconds: 80,
      grade: 0.3,
      letter: "F",
      same_grounds: false,
      same_section: true,
    },
    {
      claim_id: "CLM-1107-9f8e7d6c",
      source_claim_id: "CLM-1107",
      status: "in_progress",
      handler_decision: "refer",
      handler_payout: 0,
      agent_decision: null,
      agent_payout: null,
      reasons: null,
      right: true,
      mistake_cost: 0,
      cost: 0.001,
      seconds: 20,
      grade: null,
      letter: null,
      same_grounds: null,
      same_section: null,
    },
  ],
};

export const platformSettings: Settings = {
  approval_limit: 1000,
  objectives: { accuracy: 0.6, grade: 1.0 },
  noise: {
    accuracy: 0.1,
    grade: 0.15,
    cost_per_claim: 0.15,
    seconds_per_claim: 0.15,
  },
  tolerance: {
    accuracy: 0.1,
    grade: 0.15,
    cost_per_claim: 1.0,
    seconds_per_claim: 0.25,
  },
  round_spending_limit: 0.5,
  round_concurrency: 25,
};

export const versionOne: VersionRecord = {
  version: 1,
  instructions: "# Working a claim\n\nDecide the claim.",
  model: "qwen/qwen3.8-27b",
  reasoning_effort: "default",
  reason: "The claim agent as it was built",
  proposed_by: "seed",
  approved_by: null,
  approved_at: null,
  created_at: "2026-11-28T10:00:00+00:00",
  current: true,
};

export type Routes = Record<string, unknown>;

export function stubFetch(routes: Routes) {
  const fetch = vi.fn((path: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${path}`;
    if (!(key in routes))
      return Promise.resolve(new Response(null, { status: 404 }));
    const reply = routes[key];
    if (reply instanceof Reply)
      return Promise.resolve(
        new Response(JSON.stringify(reply.body), { status: reply.status }),
      );
    return Promise.resolve(new Response(JSON.stringify(reply)));
  });
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

export const dana: Handler = {
  handler_id: "HND-01",
  name: "Dana Whitfield",
  role: "Senior Claims Handler",
  email: "dana.whitfield@undercover.example",
  can_approve_over_limit: true,
};

export const marcus: Handler = {
  handler_id: "HND-02",
  name: "Marcus Oyelaran",
  role: "Claims Handler",
  email: "marcus.oyelaran@undercover.example",
  can_approve_over_limit: false,
};

/** Render a page as the signed-in app does, for a handler. */
export function renderSignedIn(ui: ReactNode, handler: Handler = dana) {
  return render(
    <SignedInContext.Provider value={handler}>{ui}</SignedInContext.Provider>,
  );
}
