import type { Report } from "../types";

export function QualityReport({ report }: { report: Report }) {
  const stats = [
    ["Speech clarity error (WER)", `${Math.round(report.round_trip_wer * 100)}%`],
    ["Frames redrawn", `${Math.round(report.face.usable_ratio * 100)}%`],
    ["Largest speed-up", `${report.max_stretch.toFixed(2)}x`],
    ["Largest line delay", `${report.max_start_delay_s.toFixed(2)}s`],
    ["Held final frame", `${report.held_frame_s.toFixed(2)}s`],
  ];
  return (
    <div>
      <h3>Quality</h3>
      <dl className="stats">
        {stats.map(([label, value]) => (
          <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
        ))}
      </dl>
      <table>
        <thead><tr><th>English</th><th>Spanish</th><th>Δ length</th></tr></thead>
        <tbody>
          {report.lines.map((line) => (
            <tr key={line.index}>
              <td>{line.source}</td>
              <td lang="es">{line.translation}</td>
              <td>{line.delta_s > 0 ? "+" : ""}{line.delta_s.toFixed(2)}s</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
