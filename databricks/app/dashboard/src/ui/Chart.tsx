export interface ChartPoint {
  version: number;
  value: number | null;
  kept: boolean | null;
}

const WIDTH = 480;
const HEIGHT = 180;
const PAD = { left: 48, right: 16, top: 16, bottom: 32 };

function pointClass(kept: boolean | null): string {
  if (kept === null) return "chart-point baseline";
  return kept ? "chart-point kept" : "chart-point rolled-back";
}

/** One measure of each version tried, drawn in SVG: a dot for each version, joined
 * in order, with the kept ones and the rolled-back ones told apart. */
export function VersionChart({
  points,
  label,
  max,
  format,
}: Readonly<{
  points: ChartPoint[];
  label: string;
  max: number;
  format: (value: number) => string;
}>) {
  const shown = points.filter(
    (p): p is ChartPoint & { value: number } => p.value !== null,
  );
  const plotWidth = WIDTH - PAD.left - PAD.right;
  const plotHeight = HEIGHT - PAD.top - PAD.bottom;
  const x = (index: number) =>
    PAD.left +
    (shown.length <= 1
      ? plotWidth / 2
      : (index * plotWidth) / (shown.length - 1));
  const y = (value: number) => PAD.top + plotHeight * (1 - value / max);

  return (
    <figure className="chart">
      <figcaption>{label}</figcaption>
      {shown.length === 0 ? (
        <p className="note">No version has held-out scores yet.</p>
      ) : (
        <svg
          viewBox={`0 0 ${String(WIDTH)} ${String(HEIGHT)}`}
          role="img"
          aria-label={`${label}: ${shown
            .map((p) => `version ${String(p.version)} ${format(p.value)}`)
            .join(", ")}`}
        >
          {[0, max / 2, max].map((tick) => (
            <g key={tick}>
              <line
                className="chart-grid"
                x1={PAD.left}
                x2={WIDTH - PAD.right}
                y1={y(tick)}
                y2={y(tick)}
              />
              <text className="chart-axis" x={PAD.left - 8} y={y(tick) + 4}>
                {format(tick)}
              </text>
            </g>
          ))}
          <polyline
            className="chart-line"
            points={shown
              .map((p, i) => `${String(x(i))},${String(y(p.value))}`)
              .join(" ")}
          />
          {shown.map((p, i) => (
            <g key={p.version}>
              <circle
                className={pointClass(p.kept)}
                cx={x(i)}
                cy={y(p.value)}
                r={5}
              >
                <title>{`Version ${String(p.version)}: ${format(p.value)}`}</title>
              </circle>
              <text className="chart-label" x={x(i)} y={HEIGHT - 10}>
                v{p.version}
              </text>
            </g>
          ))}
        </svg>
      )}
    </figure>
  );
}
