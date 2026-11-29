import { useEffect, useState } from "react";
import { useSignedIn } from "./signedIn";
import {
  api,
  type Claim,
  type Customer,
  type Policy,
  type Read,
  type Step,
} from "./api";
import { decisionLabels, documentLabels, label, money, when } from "./format";

export function DecisionPanel({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel" aria-labelledby="decision">
      <h2 id="decision">Decision</h2>
      {claim.decision ? (
        <>
          <p className={`decision ${claim.decision}`}>
            {decisionLabels[claim.decision]}
            {claim.payout ? (
              <span className="mono"> {money(claim.payout)}</span>
            ) : null}
          </p>
          <p>{claim.reasons}</p>
          <p className="note">Policy section: {claim.policy_section}</p>
          {claim.payment ? (
            <p className="note">
              Paid {money(claim.payment.amount)} on{" "}
              {claim.payment.paid_at.slice(0, 10)}
              {claim.payment.signed_off_by &&
                claim.payment.signed_off_at &&
                `, signed off by ${claim.payment.signed_off_by} on ${when(claim.payment.signed_off_at)}`}
            </p>
          ) : (
            claim.signed_off_by &&
            claim.signed_off_at && (
              <p className="note">
                Signed off by {claim.signed_off_by} on{" "}
                {when(claim.signed_off_at)}. The agent is paying it.
              </p>
            )
          )}
        </>
      ) : (
        <p className="note">No decision yet.</p>
      )}
    </section>
  );
}

export function SignOff({
  claimId,
  onSignedOff,
}: Readonly<{
  claimId: string;
  onSignedOff: (claim: Claim) => void;
}>) {
  const handler = useSignedIn();
  const [limit, setLimit] = useState<number | null>(null);

  useEffect(() => {
    void api.settings().then((settings) => {
      setLimit(settings.approval_limit);
    });
  }, []);

  const signOff = () => {
    void api.signOff(claimId).then(onSignedOff);
  };

  return (
    <section className="panel" aria-labelledby="sign-off">
      <h2 id="sign-off">Sign-off</h2>
      <p>
        This payout is over the approval limit
        {limit === null ? "" : ` of ${money(limit)}`} and waits for a handler to
        sign off.
      </p>
      {handler.can_approve_over_limit ? (
        <div className="sign-off">
          <button type="button" className="primary" onClick={signOff}>
            Sign off and pay
          </button>
          <span className="note">as {handler.name}</span>
        </div>
      ) : (
        <p className="note" role="note">
          You can't sign off this payout: only a handler who can sign off
          payouts over the limit can, such as a senior claims handler.
        </p>
      )}
    </section>
  );
}

export function Steps({ steps }: Readonly<{ steps: Step[] }>) {
  return (
    <section className="panel" aria-labelledby="steps">
      <h2 id="steps">Agent steps</h2>
      {steps.length === 0 ? (
        <p className="note">The agent hasn't worked on this claim yet.</p>
      ) : (
        <ol className="steps">
          {steps.map((step) => (
            <li key={step.step_id}>
              <span className="mono time">{step.at.slice(11, 19)}</span>
              {step.text}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

export function Reads({ reads }: Readonly<{ reads: Read[] }>) {
  return (
    <section className="panel" aria-labelledby="reads">
      <h2 id="reads">What the agent read</h2>
      {reads.length === 0 ? (
        <p className="note">The agent hasn't read any sections yet.</p>
      ) : (
        <ol className="steps">
          {reads.map((read) => (
            <li key={`${read.at}-${read.document}-${String(read.number)}`}>
              <span className="note">{documentLabels[read.document]}</span>{" "}
              {read.title}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

export function ClaimDetails({ claim }: Readonly<{ claim: Claim }>) {
  return (
    <section className="panel" aria-labelledby="claim">
      <h2 id="claim">The claim</h2>
      <p className="note">
        Incident on {claim.incident_date} in {claim.incident_location},
        submitted on {claim.submitted_on}
      </p>
      <blockquote className="story">{claim.story}</blockquote>
      <h3>Items</h3>
      <table>
        <tbody>
          {claim.items.map((item) => (
            <tr key={item.description}>
              <td>{item.description}</td>
              <td>{label(item.category)}</td>
              <td className="amount mono">{money(item.amount)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h3>Documents</h3>
      {claim.documents.map((document) => (
        <details key={document.name}>
          <summary>
            {document.name} <span className="note">{label(document.type)}</span>
          </summary>
          <p>{document.content}</p>
        </details>
      ))}
    </section>
  );
}

export function PolicyPanel({ policy }: Readonly<{ policy: Policy }>) {
  return (
    <section className="panel" aria-labelledby="policy">
      <h2 id="policy">Policy</h2>
      <dl>
        <dt>Policy</dt>
        <dd className="mono">{policy.policy_id}</dd>
        <dt>Plan</dt>
        <dd>{policy.plan.name}</dd>
        <dt>Add-ons</dt>
        <dd>{policy.add_ons.map((a) => a.name).join(", ") || "None"}</dd>
        <dt>Bought</dt>
        <dd>{policy.purchased_on}</dd>
        <dt>Trip</dt>
        <dd>
          {policy.trip.destination}, {policy.trip.departs_on} to{" "}
          {policy.trip.returns_on}
        </dd>
        <dt>Travelers</dt>
        <dd>{policy.travelers.join(", ")}</dd>
      </dl>
    </section>
  );
}

export function History({ customer }: Readonly<{ customer: Customer }>) {
  return (
    <section className="panel" aria-labelledby="history">
      <h2 id="history">Claim history</h2>
      <p className="note">Customer since {customer.customer_since}</p>
      {customer.previous_claims.length === 0 ? (
        <p className="note">No earlier claims.</p>
      ) : (
        <ul className="history">
          {customer.previous_claims.map((previous) => (
            <li key={previous.claim_id}>
              <span className="mono">{previous.claim_id}</span>{" "}
              {`${previous.filed_on}: ${previous.summary}. ${label(previous.outcome)}, ${money(previous.amount_paid)} paid.`}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
