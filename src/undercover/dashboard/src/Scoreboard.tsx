import { useEffect, useState } from "react";
import { MAX_AGENTS, START_AGENTS, validAgents } from "./agents";
import { api, type EvalSet, type EvaluationSummary } from "./api";
import {
  grade,
  modelCost,
  money,
  runLabels,
  seconds,
  setLabels,
  share,
} from "./format";
import { PageHeader } from "./ui/PageHeader";
import { Loading } from "./ui/States";

const POLL_MS = 1000;

export function Scoreboard() {
  const [evaluations, setEvaluations] = useState<EvaluationSummary[] | null>(
    null,
  );
  const [starting, setStarting] = useState(false);
  const [refusal, setRefusal] = useState<string | null>(null);
  const running = evaluations?.some((e) => e.status === "running") ?? false;

  useEffect(() => {
    let active = true;
    const load = () => {
      void api.evaluations().then((next) => {
        if (!active) return;
        setEvaluations(next);
        if (next.some((e) => e.status === "running")) setStarting(false);
      });
    };
    load();
    const timer = running || starting ? setInterval(load, POLL_MS) : undefined;
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [running, starting]);

  const start = (concurrency: number, evalSet: EvalSet, tiny: boolean) => {
    setRefusal(null);
    void api.startEvaluation(concurrency, evalSet, tiny).then((refused) => {
      if (refused) setRefusal(refused);
      else setStarting(true);
    });
  };

  return (
    <>
      <PageHeader
        title="Scoreboard"
        description="How often the agent agrees with our handlers, and what its claims cost, on our labelled sets. An evaluation works copies of the claims, which never show in the queue."
      />
      <StartEvaluation running={running} refusal={refusal} onStart={start} />
      <section className="panel table-wrap" aria-labelledby="evaluations">
        <h2 id="evaluations">Evaluations</h2>
        {evaluations === null && <Loading what="the evaluations" />}
        {evaluations?.length === 0 && (
          <p className="note">
            No evaluations yet. Run one above to see how the agent does.
          </p>
        )}
        {evaluations && evaluations.length > 0 && (
          <EvaluationTable evaluations={evaluations} />
        )}
      </section>
    </>
  );
}

function StartEvaluation({
  running,
  refusal,
  onStart,
}: Readonly<{
  running: boolean;
  refusal: string | null;
  onStart: (concurrency: number, evalSet: EvalSet, tiny: boolean) => void;
}>) {
  const [evalSet, setEvalSet] = useState<EvalSet>("evaluation");
  const [tiny, setTiny] = useState(false);
  const [agents, setAgents] = useState(START_AGENTS);

  return (
    <section className="panel run" aria-labelledby="start-evaluation">
      <h2 id="start-evaluation">Run an evaluation</h2>
      <form
        className="run-form"
        onSubmit={(event) => {
          event.preventDefault();
          onStart(Number(agents), evalSet, tiny);
        }}
      >
        <label>
          Set{" "}
          <select
            value={evalSet}
            onChange={(event) => {
              setEvalSet(event.target.value as EvalSet);
            }}
          >
            <option value="evaluation">{setLabels.evaluation}</option>
            <option value="held_out">{setLabels.held_out}</option>
          </select>
        </label>
        <label>
          <input
            type="checkbox"
            checked={tiny}
            onChange={(event) => {
              setTiny(event.target.checked);
            }}
          />{" "}
          Only its five tiny claims
        </label>
        <label>
          Claim agents at once{" "}
          <input
            type="number"
            min={1}
            max={MAX_AGENTS}
            value={agents}
            onChange={(event) => {
              setAgents(event.target.value);
            }}
          />
        </label>
        <button
          type="submit"
          className="primary"
          disabled={running || !validAgents(agents)}
        >
          Start
        </button>
      </form>
      {refusal && (
        <p className="run-error" role="alert">
          {refusal}
        </p>
      )}
    </section>
  );
}

function EvaluationTable({
  evaluations,
}: Readonly<{ evaluations: EvaluationSummary[] }>) {
  return (
    <table aria-label="Evaluations">
      <thead>
        <tr>
          <th>Evaluation</th>
          <th>Set</th>
          <th>Status</th>
          <th className="amount">At once</th>
          <th>Model</th>
          <th className="amount">Decision accuracy</th>
          <th className="amount">Accuracy</th>
          <th className="amount">Judge's grade</th>
          <th className="amount">Cost of mistakes</th>
          <th className="amount">Straight through</th>
          <th className="amount">Model cost per claim</th>
          <th className="amount">Time per claim</th>
          <th className="amount">Run time</th>
        </tr>
      </thead>
      <tbody>
        {evaluations.map((e) => (
          <tr key={e.run_id}>
            <td>
              <a className="mono" href={`#/scoreboard/${e.run_id}`}>
                {e.run_id}
              </a>
            </td>
            <td>
              {setLabels[e.eval_set]}
              {e.tiny ? ", tiny" : ""} ({e.claims})
            </td>
            <td>{runLabels[e.status]}</td>
            <td className="amount mono">{e.concurrency}</td>
            <td className="mono">
              {e.model}
              {e.reasoning_effort === "none" ? "" : `, ${e.reasoning_effort}`}
            </td>
            <td className="amount mono">
              {share(e.measures.decision_accuracy)}
            </td>
            <td className="amount mono">{share(e.measures.accuracy)}</td>
            <td className="amount mono">{grade(e.measures.grade)}</td>
            <td className="amount mono">
              {money(e.measures.cost_of_mistakes)}
            </td>
            <td className="amount mono">
              {share(e.measures.straight_through)}
            </td>
            <td className="amount mono">
              {modelCost(e.measures.cost_per_claim)}
            </td>
            <td className="amount mono">
              {seconds(e.measures.seconds_per_claim)}
            </td>
            <td className="amount mono">{seconds(e.measures.run_seconds)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
