import type { Round } from "./api";
import { grade, modelCost, share } from "./format";
import { verdict } from "./rounds";

function BeforeAfter({
  round,
  measure,
}: Readonly<{ round: Round; measure: "accuracy" | "grade" }>) {
  const show = (value: number | null | undefined) => {
    if (value === undefined || value === null) return "–";
    return measure === "accuracy" ? share(value) : grade(value);
  };
  return (
    <>
      {show(round.held_out_before?.[measure])} to{" "}
      {show(round.held_out_after?.[measure])}
    </>
  );
}

export function RoundsTable({ rounds }: Readonly<{ rounds: Round[] }>) {
  return (
    <section className="panel table-wrap" aria-labelledby="rounds">
      <h2 id="rounds">Rounds</h2>
      {rounds.length === 0 ? (
        <p className="note">
          No rounds yet. A senior handler starts the first one above.
        </p>
      ) : (
        <table aria-label="Rounds">
          <thead>
            <tr>
              <th className="amount">Round</th>
              <th className="amount">Recipe</th>
              <th className="amount">Version tried</th>
              <th>Reason</th>
              <th>Held-out accuracy</th>
              <th>Held-out grade</th>
              <th>Verdict</th>
              <th className="amount">Cost</th>
              <th>Answers</th>
            </tr>
          </thead>
          <tbody>
            {rounds.map((round) => (
              <tr key={round.round_id}>
                <td className="amount mono">{round.number}</td>
                <td className="amount mono">v{round.recipe_version}</td>
                <td className="amount mono">
                  {round.version_tried === null
                    ? "None"
                    : `v${String(round.version_tried)}`}
                </td>
                <td>{round.reason ?? ""}</td>
                <td className="mono">
                  <BeforeAfter round={round} measure="accuracy" />
                </td>
                <td className="mono">
                  <BeforeAfter round={round} measure="grade" />
                </td>
                <td>
                  <span
                    className={`chip verdict-${verdict(round).toLowerCase().replaceAll(" ", "-")}`}
                  >
                    {verdict(round)}
                  </span>
                  {round.why && <div className="note">{round.why}</div>}
                  {round.stop_reason && (
                    <div className="note">{round.stop_reason}</div>
                  )}
                </td>
                <td className="amount mono">{modelCost(round.cost)}</td>
                <td className="answers">
                  {round.proposals.map((p) => (
                    <div key={p.proposal_id}>
                      {p.kind === "change" ? "Change" : "Recipe"}: {p.status}
                      {p.decided_by ? ` by ${p.decided_by}` : ""}
                      {p.rejection ? ` (${p.rejection})` : ""}
                    </div>
                  ))}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
