import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import type { Health, Job } from "../types";
import { Recorder } from "./Recorder";

const TIPS = [
  "One person speaking English, one continuous shot",
  "Face the camera, with nothing covering your mouth",
  "No background music",
  "30 to 60 seconds works best",
];

export function NewVideo({ health, onCreated }: { health: Health | null; onCreated: (j: Job) => void }) {
  const [mode, setMode] = useState<"upload" | "record">("upload");
  const [file, setFile] = useState<File | null>(null);
  const [consent, setConsent] = useState(false);
  const [watermark, setWatermark] = useState(true);
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState("");
  const preview = useMemo(() => (file ? URL.createObjectURL(file) : ""), [file]);
  useEffect(() => () => void (preview && URL.revokeObjectURL(preview)), [preview]);

  const maxMb = health?.limits.max_upload_mb ?? 500;

  const choose = (next: File | null) => {
    setError("");
    setConsent(false);
    if (next && next.size > maxMb * 1024 * 1024) {
      setError(`File is larger than ${maxMb} MB`);
      next = null;
    }
    setFile(next);
  };

  const submit = async () => {
    if (!file) return;
    setError("");
    setProgress(0);
    try {
      const job = await api.upload(file, watermark, setProgress);
      setFile(null);
      setConsent(false);
      onCreated(job);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setProgress(null);
    }
  };

  return (
    <section className="card">
      <h2>New video</h2>
      <ul className="tips">{TIPS.map((t) => <li key={t}>{t}</li>)}</ul>
      <div className="tabs">
        {(["upload", "record"] as const).map((m) => (
          <button
            key={m}
            className={mode === m ? "tab active" : "tab"}
            onClick={() => { setMode(m); choose(null); }}
          >
            {m === "upload" ? "Upload a video" : "Record a video"}
          </button>
        ))}
      </div>

      {!file && mode === "upload" && (
        <label
          className="dropzone"
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => { e.preventDefault(); choose(e.dataTransfer.files[0] ?? null); }}
        >
          Drop a video here or click to choose
          <input
            type="file"
            accept="video/*,.mkv"
            onChange={(e) => choose(e.target.files?.[0] ?? null)}
          />
        </label>
      )}
      {!file && mode === "record" && (
        <Recorder maxSeconds={health?.limits.recommended_duration_s ?? 60} onDone={choose} />
      )}

      {file && (
        <>
          <video src={preview} controls playsInline className="preview" />
          <p className="muted">{file.name} ({(file.size / 1e6).toFixed(1)} MB)</p>
          <label className="check">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            The person in this video has agreed to have their voice cloned and face edited.
          </label>
          <label className="check">
            <input type="checkbox" checked={watermark} onChange={(e) => setWatermark(e.target.checked)} />
            Add an “AI dubbed” label to the output.
          </label>
          <div className="row">
            <button disabled={!consent || progress !== null || health?.ready === false} onClick={submit}>
              {progress === null ? "Dub into Spanish" : `Uploading ${Math.round(progress * 100)}%`}
            </button>
            <button className="ghost" disabled={progress !== null} onClick={() => choose(null)}>
              Discard
            </button>
          </div>
        </>
      )}
      {error && <p className="error">{error}</p>}
    </section>
  );
}
