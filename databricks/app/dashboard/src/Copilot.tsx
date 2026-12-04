import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import type { Conversation, ConversationSummary, Turn } from "./copilotTypes";
import { ConfirmationCard, StepCard } from "./CopilotCards";
import { modelCost, seconds } from "./format";
import { Markdown } from "./Markdown";
import { useSignedIn } from "./signedIn";

const POLL_MS = 1000;
const OPEN_KEY = "undercover.copilot.open";
const SUGGESTIONS = [
  "What needs me today?",
  "Work the queue with 10 agents and tell me what needs me.",
  "Are we meeting the success criteria we agreed?",
];

/** Whether the sidebar is open, remembered in this browser; open at first. */
function useOpen(): [boolean, (open: boolean) => void] {
  const [open, setOpen] = useState(() => {
    try {
      return localStorage.getItem(OPEN_KEY) !== "false";
    } catch {
      return true;
    }
  });
  const remember = (next: boolean) => {
    setOpen(next);
    try {
      localStorage.setItem(OPEN_KEY, String(next));
    } catch {
      // A browser that keeps nothing still opens and closes the sidebar.
    }
  };
  return [open, remember];
}

function busy(conversation: Conversation | null): boolean {
  const last = conversation?.turns.at(-1);
  return (
    last?.status === "working" ||
    (conversation?.steps.some((s) => s.state === "working") ?? false)
  );
}

function turnTime(turn: Turn): string {
  if (turn.ended_at === null) return "";
  return seconds(
    (Date.parse(turn.ended_at) - Date.parse(turn.started_at)) / 1000,
  );
}

function TurnView({
  turn,
  conversation,
  onAnswer,
}: Readonly<{
  turn: Turn;
  conversation: Conversation;
  onAnswer: (answer: "sign_off" | "cancel") => void;
}>) {
  const steps = conversation.steps.filter((s) => s.turn_id === turn.turn_id);
  return (
    <li className="turn">
      <p className="message mine">{turn.question}</p>
      {steps.length > 0 && (
        <ol className="steps" aria-label="Steps">
          {steps.map((step) => (
            <StepCard key={step.step_id} step={step} />
          ))}
        </ol>
      )}
      {turn.status === "working" && (
        <p className="working" role="status">
          <span className="spinner" aria-hidden="true" /> Working
        </p>
      )}
      {turn.status === "waiting" && turn.confirmation && (
        <ConfirmationCard card={turn.confirmation} onAnswer={onAnswer} />
      )}
      {turn.status === "done" && turn.answer !== null && (
        <div className="message theirs">
          <Markdown text={turn.answer} />
          <p className="small">
            {turn.model_calls} model {turn.model_calls === 1 ? "call" : "calls"}
            , {modelCost(turn.cost)}, {turnTime(turn)}
          </p>
        </div>
      )}
      {turn.status === "failed" && (
        <p className="turn-problem" role="alert">
          That didn&apos;t work: {turn.error}
        </p>
      )}
      {turn.status === "stopped" && (
        <p className="turn-problem">
          This turn stopped before it finished. You can carry on with a new
          message.
        </p>
      )}
    </li>
  );
}

function Greeting({ onAsk }: Readonly<{ onAsk: (question: string) => void }>) {
  const handler = useSignedIn();
  const firstName = handler.name.split(" ")[0] ?? handler.name;
  return (
    <div className="greeting">
      <p>
        Hello {firstName}. Ask me about the queue, a claim or the wording, or
        ask me to do the work.
      </p>
      <ul aria-label="Suggested questions">
        {SUGGESTIONS.map((question) => (
          <li key={question}>
            <button
              type="button"
              onClick={() => {
                onAsk(question);
              }}
            >
              {question}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Composer({
  waiting,
  working,
  onSend,
}: Readonly<{
  waiting: boolean;
  working: boolean;
  onSend: (message: string) => void;
}>) {
  const handler = useSignedIn();
  const [draft, setDraft] = useState("");
  const send = () => {
    if (!draft.trim()) return;
    onSend(draft.trim());
    setDraft("");
  };
  return (
    <div className="composer">
      <textarea
        aria-label="Ask the Copilot"
        placeholder={
          waiting ? "Answer the confirmation first" : "Ask the Copilot"
        }
        value={draft}
        rows={2}
        disabled={waiting || working}
        onChange={(event) => {
          setDraft(event.target.value);
        }}
        onKeyDown={(event) => {
          if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            send();
          }
        }}
      />
      <p className="small">Signed in as {handler.name}</p>
    </div>
  );
}

/** The UnderCover Copilot, in a sidebar on every signed-in page. */
export function Copilot() {
  const [open, setOpen] = useOpen();
  const [summaries, setSummaries] = useState<ConversationSummary[]>([]);
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const conversationId = conversation?.conversation_id;
  const live = busy(conversation);

  const refreshList = useCallback(() => {
    void api.conversations().then(setSummaries);
  }, []);

  useEffect(refreshList, [refreshList]);

  useEffect(() => {
    if (!live || !conversationId) return undefined;
    const timer = setInterval(() => {
      void api.conversation(conversationId).then(setConversation);
    }, POLL_MS);
    return () => {
      clearInterval(timer);
    };
  }, [live, conversationId]);

  const took = (result: Conversation | string) => {
    if (typeof result === "string") {
      setProblem(result);
      return;
    }
    setProblem(null);
    setConversation(result);
    refreshList();
  };

  const ask = (message: string) => {
    void (
      conversationId
        ? api.sendMessage(conversationId, message)
        : api.startConversation(message)
    ).then(took);
  };

  const answer = (turnId: string, choice: "sign_off" | "cancel") => {
    if (conversationId)
      void api.answerConfirmation(conversationId, turnId, choice).then(took);
  };

  if (!open)
    return (
      <button
        type="button"
        className="copilot-tab"
        aria-label="Open the Copilot"
        onClick={() => {
          setOpen(true);
        }}
      >
        <svg viewBox="0 0 16 16" width="18" height="18" aria-hidden="true">
          <path d="M2 3h12v8H6l-4 3z M5 6h6 M5 8h4" />
        </svg>
        <span>Copilot</span>
      </button>
    );

  const turns = conversation?.turns ?? [];
  const last = turns.at(-1);
  return (
    <aside className="copilot" aria-label="Copilot">
      <div className="copilot-head">
        <h2>Copilot</h2>
        <button
          type="button"
          onClick={() => {
            setConversation(null);
            setProblem(null);
          }}
        >
          New conversation
        </button>
        <button
          type="button"
          className="quiet"
          aria-label="Close the Copilot"
          onClick={() => {
            setOpen(false);
          }}
        >
          ×
        </button>
      </div>
      {summaries.length > 0 && (
        <label className="field earlier">
          <span>Earlier conversations</span>
          <select
            value={conversationId ?? ""}
            onChange={(event) => {
              if (event.target.value)
                void api.conversation(event.target.value).then(setConversation);
            }}
          >
            <option value="">Choose one</option>
            {summaries.map((summary) => (
              <option
                key={summary.conversation_id}
                value={summary.conversation_id}
              >
                {summary.title}
              </option>
            ))}
          </select>
        </label>
      )}
      <div className="conversation">
        {conversation ? (
          <ol className="turns" aria-label="Conversation">
            {turns.map((turn) => (
              <TurnView
                key={turn.turn_id}
                turn={turn}
                conversation={conversation}
                onAnswer={(choice) => {
                  answer(turn.turn_id, choice);
                }}
              />
            ))}
          </ol>
        ) : (
          <Greeting onAsk={ask} />
        )}
        {problem && (
          <p className="turn-problem" role="alert">
            {problem}
          </p>
        )}
      </div>
      <Composer
        waiting={last?.status === "waiting"}
        working={last?.status === "working"}
        onSend={ask}
      />
    </aside>
  );
}
