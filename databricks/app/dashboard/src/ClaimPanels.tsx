import { useEffect, useState } from "react";
import { useSignedIn } from "./signedIn";
import {
  api,
  type Calculation,
  type Claim,
  type Customer,
  type Policy,
} from "./api";
import { decisionLabels, label, money, when } from "./format";

function CalculationTable({
  calculation,
}: Readonly<{ calculation: Calculation }>) {
  return (
    <table aria-label="Calculation">
      <tbody>
        {calculation.lines.map((line) => (
          <tr key={line.step}>
            <td>{line.step}</td>
            <td className="amount mono">{money(line.amount)}</td>
          </tr>
        ))}
        <tr className="total">
          <td>Payout</td>
          <td className="amount mono">{money(calculation.payout)}</td>
        </tr>
      </tbody>
    </table>
  );
}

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
          {claim.calculation && (
            <CalculationTable calculation={claim.calculation} />
          )}
          {claim.decided_by && claim.decided_at && (
            <p className="note">
              Decided by {claim.decided_by} on {when(claim.decided_at)}, under
              claims manual version {claim.manual_version}
            </p>
          )}
          {claim.payment && (
            <p className="note">
              Paid {money(claim.payment.amount)} on{" "}
              {claim.payment.paid_at.slice(0, 10)}
              {claim.payment.signed_off_by &&
                claim.payment.signed_off_at &&
                `, signed off by ${claim.payment.signed_off_by} on ${when(claim.payment.signed_off_at)}`}
            </p>
          )}
        </>
      ) : (
        <p className="note">No decision yet.</p>
      )}
    </section>
  );
}

const NOTE_LIMIT = 1000;

export function SignOff({
  claim,
  onAnswered,
}: Readonly<{
  claim: Claim;
  onAnswered: (claim: Claim) => void;
}>) {
  const handler = useSignedIn();
  const [limit, setLimit] = useState<number | null>(null);
  const [note, setNote] = useState("");

  useEffect(() => {
    void api.settings().then((settings) => {
      setLimit(settings.approval_limit);
    });
  }, []);

  const signOff = () => {
    void api.signOff(claim.claim_id).then(onAnswered);
  };

  const sendBack = () => {
    void api.sendBack(claim.claim_id, note.trim()).then(onAnswered);
  };

  return (
    <section className="panel" aria-labelledby="sign-off">
      <h2 id="sign-off">Sign-off</h2>
      {claim.payment_refused_by_gateway ? (
        <p>
          The Gateway refused this payment, so it waits for a handler to sign
          off.
        </p>
      ) : (
        <p>
          This payout is over the approval limit
          {limit === null ? "" : ` of ${money(limit)}`} and waits for a handler
          to sign off.
        </p>
      )}
      {handler.can_approve_over_limit ? (
        <>
          <div className="sign-off">
            <button type="button" className="primary" onClick={signOff}>
              Sign off and pay
            </button>
            <span className="note">as {handler.name}</span>
          </div>
          <div className="answer">
            <label className="field">
              <span>
                Or send it back to the agent, saying what to look at again
              </span>
              <textarea
                value={note}
                rows={3}
                maxLength={NOTE_LIMIT}
                onChange={(event) => {
                  setNote(event.target.value);
                }}
              />
            </label>
            <div className="actions">
              <span className="note">
                {note.length.toLocaleString("en-US")} of{" "}
                {NOTE_LIMIT.toLocaleString("en-US")} characters
              </span>
              <button type="button" disabled={!note.trim()} onClick={sendBack}>
                Send back
              </button>
            </div>
          </div>
        </>
      ) : (
        <p className="note" role="note">
          You can't sign off this payout or send it back: only a handler who can
          sign off payouts over the limit can, such as a senior claims handler.
        </p>
      )}
    </section>
  );
}

export function SentBack({ claim }: Readonly<{ claim: Claim }>) {
  if (claim.sent_back.length === 0) return null;
  return (
    <section className="panel" aria-labelledby="sent-back">
      <h2 id="sent-back">Sent back</h2>
      {claim.sent_back.toReversed().map((earlier) => (
        <div className="sent-back" key={earlier.sent_back_at}>
          <p className={`decision ${earlier.decision}`}>
            {decisionLabels[earlier.decision]}
            <span className="mono"> {money(earlier.payout)}</span>
          </p>
          <p>{earlier.reasons}</p>
          <p className="note">
            Policy section: {earlier.policy_section}. Decided by{" "}
            {earlier.decided_by} on {when(earlier.decided_at)}
          </p>
          <p>
            Sent back by {earlier.sent_back_by} on {when(earlier.sent_back_at)}:
          </p>
          <blockquote className="story">{earlier.note}</blockquote>
        </div>
      ))}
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
