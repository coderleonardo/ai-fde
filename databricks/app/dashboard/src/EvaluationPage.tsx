import { useEffect, useState } from "react";
import { api, type Evaluation, type EvaluationClaim } from "./api";
import {
  decisionLabels,
  grade,
  modelCost,
  money,
  runLabels,
  seconds,
  setLabels,
  share,
  yesNo,
} from "./format";
import { PageHeader } from "./ui/PageHeader";
import { Loading } from "./ui/States";

const POLL_MS = 1000;

export function EvaluationPage({ runId }: Readonly<{ runId: string }>) {
  const [evaluation, setEvaluation] = useState<Evaluation | null>(null);
  const running = evaluation?.status === "running";

  useEffect(() => {
    let active = true;
    const load = () => {
      void api.evaluation(runId).then((next) => {
        if (active) setEvaluation(next);
      });
    };
    load();
    const timer = running ? setInterval(load, POLL_MS) : undefined;
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [runId, running]);

  if (!evaluation) return <Loading what="the evaluation" />;
  const { measures } = evaluation;
  const misses = evaluation.rows.filter((row) => !row.right).length;

  return (
    <>
      <a href="#/scoreboard">Back to the scoreboard</a>
      <PageHeader
        title={
          <>
            Evaluation <span className="mono">{evaluation.run_id}</span>
          </>
        }
        description={
          <>
            {runLabels[evaluation.status]}. {setLabels[evaluation.eval_set]}
            {evaluation.tiny ? ", its five tiny claims" : ""},{" "}
            {evaluation.concurrency} at once, on{" "}
            <span className="mono">{evaluation.model}</span> with reasoning
            effort {evaluation.reasoning_effort}.
            {evaluation.stop_reason && ` Stopped: ${evaluation.stop_reason}.`}
          </>
        }
      />
      <ul className="counts" aria-label="Measures">
        <Measure label="Decision accuracy">
          {share(measures.decision_accuracy)}
        </Measure>
        <Measure label="Accuracy">{share(measures.accuracy)}</Measure>
        <Measure label="Judge's grade">{grade(measures.grade)}</Measure>
        <Measure label="Cost of mistakes">
          {money(measures.cost_of_mistakes)}
        </Measure>
        <Measure label="Straight through">
          {share(measures.straight_through)}
        </Measure>
        <Measure label="Model cost per claim">
          {modelCost(measures.cost_per_claim)}
        </Measure>
        <Measure label="Judge's cost">
          {modelCost(evaluation.judge_cost)}
        </Measure>
        <Measure label="Time per claim">
          {seconds(measures.seconds_per_claim)}
        </Measure>
        <Measure label="Run time">{seconds(measures.run_seconds)}</Measure>
      </ul>
      <section className="panel table-wrap" aria-labelledby="claims">
        <h2 id="claims">
          Claims{" "}
          <span className="note">
            {misses} of {evaluation.rows.length} missed
          </span>
        </h2>
        <table aria-label="Evaluation claims">
          <thead>
            <tr>
              <th>Claim</th>
              <th>Handler</th>
              <th>Agent</th>
              <th>Result</th>
              <th>Judge's grade</th>
              <th>Same grounds</th>
              <th>Same section</th>
              <th className="amount">Cost of mistake</th>
              <th className="amount">Model cost</th>
              <th className="amount">Time</th>
              <th>Agent's reasons</th>
            </tr>
          </thead>
          <tbody>
            {evaluation.rows.map((row) => (
              <Row key={row.claim_id} row={row} />
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}

function Measure({
  label,
  children,
}: Readonly<{ label: string; children: React.ReactNode }>) {
  return (
    <li className="count">
      <span className="number">{children}</span>
      {label}
    </li>
  );
}

function answer(decision: EvaluationClaim["agent_decision"], payout: number) {
  if (decision === null) return "Not decided, counts as a referral";
  return decision === "approve"
    ? `${decisionLabels.approve} ${money(payout)}`
    : decisionLabels[decision];
}

function Row({ row }: Readonly<{ row: EvaluationClaim }>) {
  return (
    <tr className={row.right ? undefined : "miss"}>
      <td>
        <a className="mono" href={`#/claims/${row.claim_id}`}>
          {row.source_claim_id}
        </a>
      </td>
      <td>{answer(row.handler_decision, row.handler_payout)}</td>
      <td>{answer(row.agent_decision, row.agent_payout ?? 0)}</td>
      <td>
        <span className={`chip ${row.right ? "right" : "missed"}`}>
          {row.right ? "Right" : "Miss"}
        </span>
      </td>
      <td className="mono">
        {row.letter === null
          ? "Not graded"
          : `${row.letter}, ${grade(row.grade)}`}
      </td>
      <td>{yesNo(row.same_grounds)}</td>
      <td>{yesNo(row.same_section)}</td>
      <td className="amount mono">{money(row.mistake_cost)}</td>
      <td className="amount mono">{modelCost(row.cost)}</td>
      <td className="amount mono">{seconds(row.seconds)}</td>
      <td className="reasons">{row.reasons ?? ""}</td>
    </tr>
  );
}
