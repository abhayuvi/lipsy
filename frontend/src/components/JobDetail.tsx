import { useState } from "react";
import { api } from "../api/client";
import { usePolling } from "../hooks/usePolling";
import { isActive, type Job } from "../types";
import { LogViewer } from "./LogViewer";
import { Pipeline } from "./Pipeline";
import { QualityReport } from "./QualityReport";

export function JobDetail({ id, onChanged, onDeleted }: {
  id: string;
  onChanged: () => void;
  onDeleted: () => void;
}) {
  const [busy, setBusy] = useState(true);
  const [actionError, setActionError] = useState("");
  const { data: job, error, refresh } = usePolling<Job>(
    async () => {
      const next = await api.job(id);
      setBusy(isActive(next));
      return next;
    },
    busy ? 1500 : null,
    id,
  );

  if (!job) return <section className="card">{error || "Loading…"}</section>;

  const act = async (action: () => Promise<unknown>, after?: () => void) => {
    setActionError("");
    try {
      await action();
      setBusy(true);
      after ? after() : (await refresh(), onChanged());
    } catch (e) {
      setActionError((e as Error).message);
    }
  };

  return (
    <section className="card">
      <header className="row between">
        <h2>{job.filename}</h2>
        <span className={`badge ${job.status}`}>{job.status}</span>
      </header>
      {job.error && <p className="error">{job.error}</p>}
      {(error || actionError) && <p className="error">{error || actionError}</p>}

      {job.status === "completed" ? (
        <>
          <div className="compare">
            <figure>
              <video controls playsInline src={api.videoUrl(job.id, "input")} />
              <figcaption>Original (English)</figcaption>
            </figure>
            <figure>
              <video controls playsInline src={api.videoUrl(job.id, "output")} />
              <figcaption>Dubbed (Spanish)</figcaption>
            </figure>
          </div>
          <a className="button" href={api.videoUrl(job.id, "output", true)}>Download Spanish video</a>
        </>
      ) : null}

      <Pipeline job={job} />
      {job.report && <QualityReport report={job.report} />}

      <div className="row">
        {isActive(job) ? (
          <button className="ghost" onClick={() => act(() => api.cancel(job.id))}>Cancel</button>
        ) : (
          <>
            {job.status !== "completed" && (
              <button onClick={() => act(() => api.retry(job.id))}>Retry</button>
            )}
            <button
              className="ghost"
              onClick={() =>
                window.confirm("Delete this video, its result and its logs?") &&
                act(() => api.remove(job.id), onDeleted)
              }
            >
              Delete
            </button>
          </>
        )}
      </div>

      <details>
        <summary>Logs and stage outputs</summary>
        <LogViewer job={job} />
      </details>
    </section>
  );
}
