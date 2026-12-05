import { useEffect, useState } from "react";
import { api, type ClaimSummary, type Run, type Status } from "./api";
import { decisionLabels, label, money, statusLabels } from "./format";
import { RunPanel } from "./RunPanel";
import { StatusChip } from "./StatusChip";
import { PageHeader } from "./ui/PageHeader";
import { Loading, Problem } from "./ui/States";

const POLL_MS = 1000;

const order: Status[] = [
  "waiting",
  "in_progress",
  "awaiting_signoff",
  "sent_back",
  "decided",
];

export function Queue() {
  const [claims, setClaims] = useState<ClaimSummary[] | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [refusal, setRefusal] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [failed, setFailed] = useState(false);
  const running = run?.status === "running";

  useEffect(() => {
    let active = true;
    const load = () => {
      Promise.all([api.claims(), api.latestDispatch()]).then(
        ([nextClaims, nextRun]) => {
          if (!active) return;
          setClaims(nextClaims);
          setRun(nextRun);
          setFailed(false);
          if (nextRun?.status === "running") setStarting(false);
        },
        () => {
          if (active) setFailed(true);
        },
      );
    };
    load();
    const timer = running || starting ? setInterval(load, POLL_MS) : undefined;
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [running, starting]);

  if (!claims)
    return failed ? <Problem what="The queue" /> : <Loading what="the queue" />;

  const startDispatch = (concurrency: number) => {
    setRefusal(null);
    void api.startDispatch(concurrency).then((refused) => {
      if (refused) setRefusal(refused);
      else setStarting(true);
    });
  };

  return (
    <>
      <PageHeader
        title="Claims queue"
        description="Every claim and where it stands. Dispatch the waiting ones to the claim agents, and open a claim to see it in full."
      />
      <ul className="counts" aria-label="Claims by status">
        {order.map((status) => (
          <li key={status} className={`count ${status}`}>
            <span className="number">
              {claims.filter((claim) => claim.status === status).length}
            </span>
            {statusLabels[status]}
          </li>
        ))}
      </ul>
      <RunPanel run={run} refusal={refusal} onStart={startDispatch} />
      <section className="panel table-wrap">
        <table>
          <thead>
            <tr>
              <th>Claim</th>
              <th>Customer</th>
              <th>Type</th>
              <th className="amount">Claimed</th>
              <th>Status</th>
              <th>Decision</th>
            </tr>
          </thead>
          <tbody>
            {claims.map((claim) => (
              <tr key={claim.claim_id}>
                <td className="mono">
                  <a href={`#/claims/${claim.claim_id}`}>{claim.claim_id}</a>
                </td>
                <td>{claim.customer_name}</td>
                <td>{label(claim.claim_type)}</td>
                <td className="amount mono">{money(claim.amount_claimed)}</td>
                <td>
                  <StatusChip status={claim.status} />
                </td>
                <td>{claim.decision ? decisionLabels[claim.decision] : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  );
}
