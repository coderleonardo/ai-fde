import { useEffect, useState } from "react";
import { api, type Recipe, type Round } from "./api";
import { modelCost, share, when } from "./format";
import { WaitingProposal } from "./ProposalPanel";
import { chartPoints, OPEN, stageLabel, STEPS } from "./rounds";
import { RoundsTable } from "./RoundsTable";
import { useSignedIn } from "./signedIn";
import { VersionChart } from "./ui/Chart";
import { ConfirmDialog } from "./ui/ConfirmDialog";
import { DiffView } from "./ui/DiffView";
import { PageHeader } from "./ui/PageHeader";
import { Loading } from "./ui/States";

const POLL_MS = 2000;

/** Where a round has got to, as a row of steps. */
function StageTrack({ round }: Readonly<{ round: Round }>) {
  const at = STEPS.findIndex(([stage]) => stage === round.stage);
  return (
    <ol className="stages" aria-label="Where the round has got to">
      {STEPS.map(([stage, name], index) => {
        let state = "upcoming";
        if (index < at || round.stage === "finished") state = "done";
        if (index === at && round.stage !== "finished") state = "current";
        return (
          <li
            key={stage}
            className={`stage ${state}`}
            aria-current={state === "current" ? "step" : undefined}
          >
            {stage === round.stage ? stageLabel(round) : name}
          </li>
        );
      })}
    </ol>
  );
}

function OpenRound({
  round,
  canAct,
  onChanged,
}: Readonly<{
  round: Round;
  canAct: boolean;
  onChanged: (problem: string | null) => void;
}>) {
  const [confirming, setConfirming] = useState(false);
  const waiting = round.proposals.find((p) => p.status === "waiting");
  return (
    <>
      <section className="panel" aria-labelledby="open-round">
        <div className="panel-head">
          <h2 id="open-round">
            Round {round.number}{" "}
            <span className="note">
              started by {round.started_by}, {when(round.started_at)}
            </span>
          </h2>
          {canAct && (
            <button
              type="button"
              onClick={() => {
                setConfirming(true);
              }}
            >
              Stop the round
            </button>
          )}
        </div>
        <StageTrack round={round} />
        <p className="note">
          Spent {modelCost(round.cost)} of{" "}
          {modelCost(round.settings.round_spending_limit)}.
          {round.why &&
            ` Verdict: ${round.kept ? "kept" : "rolled back"}, as ${round.why}.`}
        </p>
      </section>
      {waiting && (
        <WaitingProposal
          round={round}
          proposal={waiting}
          canAnswer={canAct}
          onAnswered={onChanged}
        />
      )}
      {confirming && (
        <ConfirmDialog
          title={`Stop round ${String(round.number)}?`}
          confirm="Stop the round"
          onConfirm={() => {
            setConfirming(false);
            void api.stopRound(round.round_id).then(onChanged);
          }}
          onCancel={() => {
            setConfirming(false);
          }}
        >
          <p>
            No more claims or model calls start for it. Stopped before its
            verdict, it leaves the current version as it is.
          </p>
        </ConfirmDialog>
      )}
    </>
  );
}

function Recipes({ recipes }: Readonly<{ recipes: Recipe[] }>) {
  const [shown, setShown] = useState<{
    version: number;
    lines: Parameters<typeof DiffView>[0]["lines"];
  } | null>(null);
  return (
    <section className="panel" aria-labelledby="recipes">
      <h2 id="recipes">The improver's recipe</h2>
      <ul className="recipe-versions" aria-label="Recipe versions">
        {recipes.map((r) => (
          <li key={r.version}>
            <span className="mono">v{r.version}</span>
            {r.current ? " (current)" : ""}: {r.reason}{" "}
            <button
              type="button"
              onClick={() => {
                void api.recipeDiff(r.version).then(setShown);
              }}
            >
              Show changes
            </button>
          </li>
        ))}
      </ul>
      {shown && (
        <DiffView
          lines={shown.lines}
          label={`Changes in recipe version ${String(shown.version)}`}
        />
      )}
    </section>
  );
}

export function Improvement() {
  const handler = useSignedIn();
  const [rounds, setRounds] = useState<Round[] | null>(null);
  const [recipes, setRecipes] = useState<Recipe[]>([]);
  const [problem, setProblem] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const canAct = handler.can_approve_over_limit;
  const open = rounds?.find((r) => OPEN.includes(r.stage));
  const live = Boolean(open) || starting;

  useEffect(() => {
    let active = true;
    const load = () => {
      api.rounds().then(
        (next) => {
          if (!active) return;
          setRounds(next);
          if (next.some((r) => OPEN.includes(r.stage))) setStarting(false);
        },
        () => {
          if (active)
            setProblem("The rounds didn't load. Reload the page to try again.");
        },
      );
      void api.recipes().then((next) => {
        if (active) setRecipes(next);
      });
    };
    load();
    const timer = live ? setInterval(load, POLL_MS) : undefined;
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [live]);

  const changed = (refused: string | null) => {
    setProblem(refused);
    void api.rounds().then(setRounds);
  };

  return (
    <>
      <PageHeader
        title="Improvement"
        description="The improver proposes better versions of the claim agent, one round at a time. A senior handler approves each change, and our rule keeps or rolls it back on the held-out claims."
      />
      {!canAct && (
        <p className="notice" role="note">
          You can follow the rounds here, but only a handler who can sign off
          payouts over the limit can start or stop one, or answer the improver.
        </p>
      )}
      {problem && (
        <p className="run-error" role="alert">
          {problem}
        </p>
      )}
      {rounds === null && !problem && <Loading what="the rounds" />}
      {open && <OpenRound round={open} canAct={canAct} onChanged={changed} />}
      {rounds && !open && canAct && (
        <section className="panel" aria-labelledby="start">
          <h2 id="start">Start a round</h2>
          <p className="note">
            A round works to the settings as they stand when it starts, and
            spends at most the spending limit for each round.
          </p>
          <div className="actions">
            <button
              type="button"
              className="primary"
              disabled={starting}
              onClick={() => {
                setConfirming(true);
              }}
            >
              {starting ? "Starting" : "Start a round"}
            </button>
          </div>
        </section>
      )}
      {confirming && (
        <ConfirmDialog
          title="Start a round of the improver?"
          confirm="Start the round"
          onConfirm={() => {
            setConfirming(false);
            setStarting(true);
            void api.startRound().then((refused) => {
              if (refused) {
                setStarting(false);
                setProblem(refused);
              }
            });
          }}
          onCancel={() => {
            setConfirming(false);
          }}
        >
          <p>
            It runs any first evaluations the current version needs, then the
            improver proposes a change for you to approve.
          </p>
        </ConfirmDialog>
      )}
      {rounds && (
        <section className="panel charts" aria-labelledby="progress">
          <h2 id="progress">Each version tried, on the held-out claims</h2>
          <div className="chart-row">
            <VersionChart
              points={chartPoints(rounds, "accuracy")}
              label="Accuracy"
              max={1}
              format={share}
            />
            <VersionChart
              points={chartPoints(rounds, "grade")}
              label="Judge's grade"
              max={3}
              format={(v) => v.toFixed(1)}
            />
          </div>
          <p className="note">
            <span className="legend baseline" /> before the first round{" "}
            <span className="legend kept" /> kept{" "}
            <span className="legend rolled-back" /> rolled back
          </p>
        </section>
      )}
      {rounds && <RoundsTable rounds={rounds} />}
      <Recipes recipes={recipes} />
    </>
  );
}
