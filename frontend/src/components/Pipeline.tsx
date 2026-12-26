import type { Job } from "../types";

const LABELS: Record<string, string> = {
  ingest: "Prepare video",
  asr: "Transcribe English",
  translate: "Translate",
  tts: "Speak Spanish",
  voice: "Apply your voice",
  timing: "Fit timing",
  faces: "Find face",
  lipsync: "Lipsync",
  mux: "Assemble video",
  quality: "Quality check",
};
const ORDER = Object.keys(LABELS);

export function Pipeline({ job }: { job: Job }) {
  return (
    <ol className="pipeline">
      {ORDER.filter((name) => job.stages[name]).map((name) => {
        const stage = job.stages[name];
        const live = job.progress?.stage === name && stage.status === "running" ? job.progress : null;
        return (
          <li key={name} className={stage.status}>
            <span className="dot" />
            <span className="name">{LABELS[name]}</span>
            <span className="muted">
              {live ? `${Math.round(live.fraction * 100)}% ${live.detail}` : ""}
              {stage.seconds !== undefined ? `${stage.seconds.toFixed(1)}s` : ""}
              {stage.status === "failed" || stage.status === "skipped" ? ` ${stage.status}` : ""}
            </span>
            {live && <progress value={live.fraction} max={1} />}
          </li>
        );
      })}
    </ol>
  );
}
