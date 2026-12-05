import { useState } from "react";
import { MAX_AGENTS, START_AGENTS, validAgents } from "./agents";
import type { Run, RunClaim } from "./api";
import {
  decisionLabels,
  label,
  modelCost,
  money,
  runLabels,
  seconds,
} from "./format";
import { StatusChip } from "./StatusChip";

export function RunPanel({
  run,
  refusal,
  onStart,
}: Readonly<{
  run: Run | null;
  refusal: string | null;
  onStart: (concurrency: number) => void;
}>) {
  const [agents, setAgents] = useState(START_AGENTS);
  const running = run?.status === "running";

  return (
    <section className="panel run" aria-labelledby="run">
      <h2 id="run">Dispatch the queue</h2>
      <form
        className="run-form"
        onSubmit={(event) => {
          event.preventDefault();
          onStart(Number(agents));
        }}
      >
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
        <span className="note">1 to {MAX_AGENTS}</span>
      </form>
      {refusal && (
        <p className="run-error" role="alert">
          {refusal}
        </p>
      )}
      {run && <LatestDispatch run={run} />}
    </section>
  );
}

function ClaimLink({ claim }: Readonly<{ claim: RunClaim }>) {
  return (
    <a className="mono" href={`#/claims/${claim.claim_id}`}>
      {claim.claim_id}
    </a>
  );
}

export function RunTotals({ run }: Readonly<{ run: Run }>) {
  const { totals } = run;
  return (
    <p className="note" aria-label="Cost and time">
      Model cost <span className="mono">{modelCost(totals.cost)}</span>, agent
      time <span className="mono">{seconds(totals.agent_seconds)}</span>, run
      time <span className="mono">{seconds(totals.wall_seconds)}</span>
    </p>
  );
}

function LatestDispatch({ run }: Readonly<{ run: Run }>) {
  return (
    <div aria-label="Latest dispatch">
      <h3>
        Latest dispatch <span className="mono">{run.run_id}</span>
      </h3>
      <p className="note">
        {runLabels[run.status]}, started {run.started_at.slice(11, 19)},{" "}
        {run.concurrency} at once, {run.claims.length} claims
      </p>
      {run.error && <p className="run-error">{run.error}</p>}
      {run.stop_reason && (
        <p className="run-error">Stopped: {run.stop_reason}</p>
      )}
      <RunTotals run={run} />
      {run.claims.length > 0 && (
        <table aria-label="Dispatch claims">
          <thead>
            <tr>
              <th>Claim</th>
              <th>Type</th>
              <th>Status</th>
              <th>Decision</th>
              <th className="amount">Payout</th>
            </tr>
          </thead>
          <tbody>
            {run.claims.map((claim) => (
              <tr key={claim.claim_id}>
                <td>
                  <ClaimLink claim={claim} />
                </td>
                <td>{label(claim.claim_type)}</td>
                <td>
                  <StatusChip status={claim.status} />
                </td>
                <td>{claim.decision ? decisionLabels[claim.decision] : ""}</td>
                <td className="amount mono">
                  {claim.payout === null ? "" : money(claim.payout)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {run.status !== "running" && <Summary run={run} />}
    </div>
  );
}

function ClaimList({
  title,
  claims,
}: Readonly<{ title: string; claims: RunClaim[] }>) {
  if (claims.length === 0) return null;
  return (
    <>
      <h4>{title}</h4>
      <ul className="run-claims" aria-label={title}>
        {claims.map((claim) => (
          <li key={claim.claim_id}>
            <ClaimLink claim={claim} />
            {claim.payout ? ` ${money(claim.payout)}` : ""}
          </li>
        ))}
      </ul>
    </>
  );
}

function Summary({ run }: Readonly<{ run: Run }>) {
  const { summary } = run;
  return (
    <div className="summary" aria-label="Summary">
      <h3>Summary</h3>
      <p>
        {summary.approved} approved, {summary.declined} declined,{" "}
        {summary.referred} referred.
      </p>
      <ClaimList
        title="Waiting for a sign-off"
        claims={summary.awaiting_signoff}
      />
      <ClaimList title="Left for a handler" claims={summary.left_for_handler} />
      <ClaimList title="Still in progress" claims={summary.in_progress} />
    </div>
  );
}
