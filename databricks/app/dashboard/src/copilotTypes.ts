// What the Copilot's sidebar reads from the app.

export type TurnStatus = "working" | "waiting" | "done" | "failed" | "stopped";
export type CopilotStepKind =
  "memory" | "claims" | "customers" | "context" | "work" | "action";
export type CopilotStepState = "working" | "done" | "refused" | "failed";

export interface Confirmation {
  claim_id: string;
  customer: string;
  amount: number;
  reason: string;
}

export interface Turn {
  turn_id: string;
  position: number;
  question: string;
  status: TurnStatus;
  answer: string | null;
  confirmation: Confirmation | null;
  error: string | null;
  model_calls: number;
  cost: number;
  started_at: string;
  answered_at: string | null;
  ended_at: string | null;
}

export interface CopilotStep {
  step_id: number;
  turn_id: string;
  kind: CopilotStepKind;
  tool: string;
  input: string;
  detail: string;
  state: CopilotStepState;
  reason: string | null;
  started_at: string;
  ended_at: string | null;
}

export interface ConversationSummary {
  conversation_id: string;
  title: string;
  created_at: string;
}

export interface Conversation extends ConversationSummary {
  turns: Turn[];
  steps: CopilotStep[];
}
