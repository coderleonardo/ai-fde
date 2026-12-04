import { useEffect, useState } from "react";
import { api, type ConfigDiff, type VersionRecord } from "./api";
import { when } from "./format";
import { DiffView } from "./ui/DiffView";
import { PageHeader } from "./ui/PageHeader";
import { Loading } from "./ui/States";

function effort(reasoning: string): string {
  return reasoning === "default" ? "default effort" : `${reasoning} effort`;
}

export function Configuration() {
  const [versions, setVersions] = useState<VersionRecord[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [shown, setShown] = useState<ConfigDiff | null>(null);

  useEffect(() => {
    api.versions().then(setVersions, () => {
      setFailed(true);
    });
  }, []);

  const current = versions?.find((v) => v.current);

  return (
    <>
      <PageHeader
        title="Configuration"
        description="What the claim agent works from: its instructions, model and reasoning effort. The improver proposes new versions, and a handler approves each one. Read only."
      />
      {failed && (
        <p className="run-error" role="alert">
          The configuration didn't load. Reload the page to try again.
        </p>
      )}
      {!versions && !failed && <Loading what="the configuration" />}
      {current && (
        <section className="panel" aria-labelledby="current-version">
          <h2 id="current-version">
            Current version{" "}
            <span className="mono">{String(current.version)}</span>
          </h2>
          <p className="note">
            <span className="mono">{current.model}</span> at{" "}
            {effort(current.reasoning_effort)}
          </p>
          <div className="instructions">{current.instructions}</div>
        </section>
      )}
      {versions && (
        <section className="panel table-wrap" aria-labelledby="versions">
          <h2 id="versions">Versions</h2>
          <table aria-label="Configuration versions">
            <thead>
              <tr>
                <th className="amount">Version</th>
                <th>Model</th>
                <th>Reason</th>
                <th>Proposed by</th>
                <th>Approved</th>
                <th>Changes</th>
              </tr>
            </thead>
            <tbody>
              {versions.map((v) => (
                <tr key={v.version}>
                  <td className="amount mono">
                    {String(v.version)}
                    {v.current ? " (current)" : ""}
                  </td>
                  <td>
                    <span className="mono">{v.model}</span>,{" "}
                    {effort(v.reasoning_effort)}
                  </td>
                  <td>{v.reason}</td>
                  <td>{v.proposed_by === "seed" ? "As built" : "Improver"}</td>
                  <td>
                    {v.approved_by && v.approved_at
                      ? `${v.approved_by}, ${when(v.approved_at)}`
                      : "Not needed"}
                  </td>
                  <td>
                    <button
                      type="button"
                      onClick={() => {
                        void api.versionDiff(v.version).then(setShown);
                      }}
                    >
                      Show changes
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
      {shown && (
        <section className="panel" aria-labelledby="version-diff">
          <h2 id="version-diff">
            Version <span className="mono">{String(shown.version)}</span>{" "}
            {shown.before
              ? `against version ${String(shown.before.version)}`
              : "as first built"}
          </h2>
          <p className="note">
            Model:{" "}
            {shown.before
              ? `${shown.before.model}, ${effort(shown.before.reasoning_effort)}`
              : "none"}{" "}
            to {shown.after.model}, {effort(shown.after.reasoning_effort)}
          </p>
          <DiffView lines={shown.lines} label="Changes to the instructions" />
        </section>
      )}
    </>
  );
}
