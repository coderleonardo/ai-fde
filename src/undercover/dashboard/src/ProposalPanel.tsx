import { useEffect, useState } from "react";
import { api, type Proposal, type ProposalDiff, type Round } from "./api";
import { consequence, effort } from "./rounds";
import { ConfirmDialog } from "./ui/ConfirmDialog";
import { DiffView } from "./ui/DiffView";
import { Loading } from "./ui/States";

export function WaitingProposal({
  round,
  proposal,
  canAnswer,
  onAnswered,
}: Readonly<{
  round: Round;
  proposal: Proposal;
  canAnswer: boolean;
  onAnswered: (problem: string | null) => void;
}>) {
  const [shown, setShown] = useState<ProposalDiff | null>(null);
  const [asking, setAsking] = useState<"approve" | "reject" | null>(null);
  const [reason, setReason] = useState("");
  const what = proposal.kind === "change" ? "change" : "recipe";

  useEffect(() => {
    void api.proposalDiff(round.round_id, proposal.proposal_id).then(setShown);
  }, [round.round_id, proposal.proposal_id]);

  const send = (decision: "approve" | "reject") => {
    setAsking(null);
    void api
      .answerProposal(round.round_id, proposal.proposal_id, decision, reason)
      .then(onAnswered);
  };

  return (
    <section className="panel" aria-labelledby="proposal">
      <h2 id="proposal">
        {proposal.kind === "change"
          ? "The improver's change"
          : "The improver's new recipe"}
      </h2>
      <p>
        <strong>Its reason:</strong> {proposal.reason}
      </p>
      {shown?.kind === "change" && (
        <p className="note">
          Model: <span className="mono">{shown.before_model}</span>,{" "}
          {effort(shown.before_effort)} to{" "}
          <span className="mono">{shown.after_model}</span>,{" "}
          {effort(shown.after_effort)}
        </p>
      )}
      {shown ? (
        <DiffView
          lines={shown.lines}
          label={
            proposal.kind === "change"
              ? "Changes to the instructions"
              : "Changes to the recipe"
          }
        />
      ) : (
        <Loading what="the changes" />
      )}
      {canAnswer ? (
        <div className="answer">
          <label className="field">
            <span>Your reason, if you reject it</span>
            <textarea
              value={reason}
              rows={2}
              onChange={(event) => {
                setReason(event.target.value);
              }}
            />
          </label>
          <div className="actions">
            <button
              type="button"
              disabled={!reason.trim()}
              onClick={() => {
                setAsking("reject");
              }}
            >
              Reject
            </button>
            <button
              type="button"
              className="primary"
              onClick={() => {
                setAsking("approve");
              }}
            >
              Approve
            </button>
          </div>
        </div>
      ) : (
        <p className="notice" role="note">
          Only a handler who can sign off payouts over the limit can approve or
          reject it.
        </p>
      )}
      {asking && (
        <ConfirmDialog
          title={
            asking === "approve"
              ? `Approve the ${what}?`
              : `Reject the ${what}?`
          }
          confirm={asking === "approve" ? "Approve" : "Reject"}
          onConfirm={() => {
            send(asking);
          }}
          onCancel={() => {
            setAsking(null);
          }}
        >
          <p>{consequence(asking, proposal.kind)}</p>
        </ConfirmDialog>
      )}
    </section>
  );
}
