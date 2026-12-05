import type { LookupFile, RefusedBy, Step } from "./api";

const refusedBy: Record<RefusedBy, string> = {
  app: "Refused by the app",
  context: "Refused by the context layer",
  gateway: "Refused by the Gateway",
  memory: "Refused by the memory",
};

function where(found: LookupFile[]): string {
  return found.length === 0
    ? "and found nothing"
    : `in ${found.map((f) => f.file).join(", ")}`;
}

function StepText({ step }: Readonly<{ step: Step }>) {
  switch (step.kind) {
    case "refusal":
      return (
        <>
          <span className="refused">{refusedBy[step.detail.by]}</span>{" "}
          {step.text}
        </>
      );
    case "lookup":
      return (
        <>
          Looked up {step.text}{" "}
          <span className="note">{where(step.detail.files)}</span>
        </>
      );
    case "memory_search":
      return (
        <>
          {step.text}:{" "}
          {step.detail.found.length === 0
            ? "nothing found"
            : step.detail.found.join(" ")}
        </>
      );
    default:
      return <>{step.text}</>;
  }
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
            <li key={step.step_id} className={step.kind}>
              <span className="mono time">{step.at.slice(11, 19)}</span>
              <StepText step={step} />
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

interface FileUsed {
  source: LookupFile["source"];
  lookups: string[];
}

/** Each file the agent looked something up in, with what it looked up, once. */
function byFile(steps: Step[]): [string, FileUsed][] {
  const found = new Map<string, FileUsed>();
  for (const step of steps) {
    if (step.kind !== "lookup") continue;
    for (const { file, source } of step.detail.files) {
      const used = found.get(file) ?? { source, lookups: [] };
      if (!used.lookups.includes(step.text)) used.lookups.push(step.text);
      found.set(file, used);
    }
  }
  return [...found.entries()];
}

export function ContextUsed({ steps }: Readonly<{ steps: Step[] }>) {
  const used = byFile(steps);
  return (
    <section className="panel" aria-labelledby="context-used">
      <h2 id="context-used">Context used</h2>
      {used.length === 0 ? (
        <p className="note">The agent hasn't looked anything up yet.</p>
      ) : (
        used.map(([file, { source, lookups }]) => (
          <div key={file} className="context-file">
            <h3 className="mono">{file}</h3>
            <p className="note">
              From {source.system}, owned by {source.owner}, reviewed{" "}
              {source.reviewed}
            </p>
            <ul aria-label={`Looked up in ${file}`}>
              {lookups.map((lookup) => (
                <li key={lookup}>{lookup}</li>
              ))}
            </ul>
          </div>
        ))
      )}
    </section>
  );
}
