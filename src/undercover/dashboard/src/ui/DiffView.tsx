import type { DiffLine } from "../api";

const marks: Record<DiffLine["kind"], string> = {
  same: " ",
  added: "+",
  removed: "−",
  gap: "…",
};

const labels: Record<DiffLine["kind"], string> = {
  same: "Unchanged",
  added: "Added",
  removed: "Removed",
  gap: "Lines left out",
};

/** A diff, with additions and removals marked in color and with a sign. */
export function DiffView({
  lines,
  label,
}: Readonly<{ lines: DiffLine[]; label: string }>) {
  if (lines.length === 0) return <p className="note">No change to the text.</p>;
  return (
    <ol className="diff" aria-label={label}>
      {lines.map((line, index) => (
        <li
          // A diff's lines never move, so their position is their identity.
          key={index}
          className={`diff-${line.kind}`}
          title={labels[line.kind]}
        >
          <span className="diff-mark" aria-label={labels[line.kind]}>
            {marks[line.kind]}
          </span>
          <span className="diff-text">
            {line.kind === "gap" ? "Unchanged lines" : line.text || " "}
          </span>
        </li>
      ))}
    </ol>
  );
}
