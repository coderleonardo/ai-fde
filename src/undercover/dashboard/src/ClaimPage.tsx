import { useEffect, useState } from "react";
import {
  api,
  type Claim,
  type Customer,
  type Policy,
  type Read,
  type Step,
} from "./api";
import {
  ClaimDetails,
  DecisionPanel,
  History,
  PolicyPanel,
  Reads,
  SignOff,
  Steps,
} from "./ClaimPanels";
import { label, money } from "./format";
import { StatusChip } from "./StatusChip";
import { Loading } from "./ui/States";

const POLL_MS = 1000;

function Notes({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <>
      {claim.evaluation_id && (
        <p className="note">
          A copy worked in evaluation{" "}
          <span className="mono">{claim.evaluation_id}</span>. Nobody signs off
          a copy.
        </p>
      )}
      {claim.failures > 0 && (
        <p className="note">
          {claim.failures === 1
            ? "The agent failed on this claim once. A second failure leaves it for a handler."
            : "The agent failed on this claim twice, so it is left for a handler."}
        </p>
      )}
    </>
  );
}

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const [claim, setClaim] = useState<Claim | null>(null);
  const [steps, setSteps] = useState<Step[]>([]);
  const [reads, setReads] = useState<Read[]>([]);
  const [policy, setPolicy] = useState<Policy | null>(null);
  const [customer, setCustomer] = useState<Customer | null>(null);
  const live =
    claim === null ||
    claim.status === "waiting" ||
    claim.status === "in_progress";

  useEffect(() => {
    let active = true;
    const load = () => {
      void Promise.all([
        api.claim(claimId),
        api.steps(claimId),
        api.reads(claimId),
      ]).then(([nextClaim, nextSteps, nextReads]) => {
        if (!active) return;
        setClaim(nextClaim);
        setSteps(nextSteps);
        setReads(nextReads);
      });
    };
    load();
    const timer = live ? setInterval(load, POLL_MS) : undefined;
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [claimId, live]);

  const policyId = claim?.policy_id;
  const customerId = claim?.customer_id;
  useEffect(() => {
    if (policyId) void api.policy(policyId).then(setPolicy);
  }, [policyId]);
  useEffect(() => {
    if (customerId) void api.customer(customerId).then(setCustomer);
  }, [customerId]);

  if (!claim) return <Loading what="the claim" />;

  const runAgent = () => {
    void api.run(claim.claim_id).then(setClaim);
  };

  const evaluation = claim.evaluation_id;

  return (
    <>
      {evaluation ? (
        <a href={`#/scoreboard/${evaluation}`}>Back to the evaluation</a>
      ) : (
        <a href="#/">Back to the queue</a>
      )}
      <div className="claim-head">
        <h1>
          <span className="mono">{claim.claim_id}</span> {claim.summary}
        </h1>
        <StatusChip status={claim.status} />
      </div>
      <p className="note">
        {label(claim.claim_type)}, {money(claim.amount_claimed)} claimed,{" "}
        {customer?.name ?? claim.customer_id}
      </p>
      <Notes claim={claim} />
      {claim.status === "waiting" && !evaluation && (
        <button type="button" className="primary" onClick={runAgent}>
          Run agent
        </button>
      )}
      <div className="grid">
        <div className="column">
          <DecisionPanel claim={claim} />
          {claim.status === "awaiting_signoff" && !evaluation && (
            <SignOff claimId={claim.claim_id} onSignedOff={setClaim} />
          )}
          <Reads reads={reads} />
          <Steps steps={steps} />
        </div>
        <div className="column">
          <ClaimDetails claim={claim} />
          {policy && <PolicyPanel policy={policy} />}
          {customer && <History customer={customer} />}
        </div>
      </div>
    </>
  );
}
