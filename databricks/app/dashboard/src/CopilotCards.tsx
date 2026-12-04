import { useEffect, useState } from "react";
import type {
  Confirmation,
  CopilotStep,
  CopilotStepKind,
} from "./copilotTypes";
import { money, seconds } from "./format";

const KIND_LABELS: Record<CopilotStepKind, string> = {
  memory: "Memory",
  claims: "Claims",
  customers: "Customers and policies",
  context: "Context layer",
  work: "The agent's work",
  action: "Action",
};

// One small icon for each kind of step, drawn on a 16-pixel grid.
const ICONS: Record<CopilotStepKind, string> = {
  memory: "M8 2a4 4 0 0 0-4 4v1a3 3 0 0 0 0 6h8a3 3 0 0 0 0-6V6a4 4 0 0 0-4-4z",
  claims: "M4 2h6l3 3v9H4z M10 2v3h3 M6 8h5 M6 11h5",
  customers: "M8 8a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M2 14c1-3 3-4 6-4s5 1 6 4",
  context: "M2 4l6-2 6 2v8l-6 2-6-2z M8 2v12 M2 4l6 2 6-2",
  work: "M3 13V7 M8 13V3 M13 13V9",
  action: "M9 1L3 9h5l-1 6 6-8H8z",
};

export function KindIcon({ kind }: Readonly<{ kind: CopilotStepKind }>) {
  return (
    <svg
      className="kind-icon"
      viewBox="0 0 16 16"
      width="16"
      height="16"
      role="img"
      aria-label={KIND_LABELS[kind]}
    >
      <path d={ICONS[kind]} />
    </svg>
  );
}

/** The seconds since a time, counting while a step works. */
function useSecondsSince(start: string, live: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!live) return undefined;
    const timer = setInterval(() => {
      setNow(Date.now());
    }, 1000);
    return () => {
      clearInterval(timer);
    };
  }, [live]);
  return Math.max(0, (now - Date.parse(start)) / 1000);
}

function StepState({ step }: Readonly<{ step: CopilotStep }>) {
  const working = step.state === "working";
  const since = useSecondsSince(step.started_at, working);
  if (working)
    return (
      <span className="step-state working">
        <span className="spinner" aria-hidden="true" />
        {seconds(since)}
      </span>
    );
  if (step.state === "done") {
    const took =
      step.ended_at === null
        ? 0
        : (Date.parse(step.ended_at) - Date.parse(step.started_at)) / 1000;
    return <span className="step-state done">{seconds(took)}</span>;
  }
  return (
    <span className="step-state refused">
      {step.state === "refused" ? "Refused" : "Failed"}
    </span>
  );
}

/** A step of the Copilot's work: its kind, its tool and main input, its state, and,
 * opened, what was asked and what came back. */
export function StepCard({ step }: Readonly<{ step: CopilotStep }>) {
  const [open, setOpen] = useState(false);
  return (
    <li className={`step-card ${step.kind}`}>
      <button
        type="button"
        className="step-head"
        aria-expanded={open}
        onClick={() => {
          setOpen(!open);
        }}
      >
        <KindIcon kind={step.kind} />
        <span className="step-name mono">
          {step.tool}
          {step.input ? ` ${step.input}` : ""}
        </span>
        <StepState step={step} />
      </button>
      {step.reason && <p className="step-reason">{step.reason}</p>}
      {open && <pre className="step-detail">{step.detail}</pre>}
    </li>
  );
}

/** The card a sign-off waits on: nothing is paid until the handler presses Sign
 * off and pay. */
export function ConfirmationCard({
  card,
  onAnswer,
}: Readonly<{
  card: Confirmation;
  onAnswer: (answer: "sign_off" | "cancel") => void;
}>) {
  return (
    <section className="confirmation" aria-label="Confirm the sign-off">
      <h3>
        Sign off <a href={`#/claims/${card.claim_id}`}>{card.claim_id}</a>?
      </h3>
      <p>
        {card.customer}, <strong>{money(card.amount)}</strong>
      </p>
      <p className="note">{card.reason}</p>
      <div className="actions">
        <button
          type="button"
          onClick={() => {
            onAnswer("cancel");
          }}
        >
          Cancel
        </button>
        <button
          type="button"
          className="primary"
          onClick={() => {
            onAnswer("sign_off");
          }}
        >
          Sign off and pay
        </button>
      </div>
    </section>
  );
}
