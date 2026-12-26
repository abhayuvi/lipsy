import { useState } from "react";
import { api } from "./api/client";
import { JobDetail } from "./components/JobDetail";
import { NewVideo } from "./components/NewVideo";
import { usePolling } from "./hooks/usePolling";

export function App() {
  const [selected, setSelected] = useState<string | null>(null);
  const health = usePolling(api.health, 15000, "health");
  const jobs = usePolling(api.jobs, 3000, "jobs");
  const missing = Object.entries(health.data?.assets ?? {}).filter(([, ok]) => !ok);

  return (
    <main>
      <h1>Lipsy</h1>
      <p className="muted">Upload or record an English video and get it back in Spanish, in your own voice.</p>
      {health.error && <p className="error">Cannot reach the server: {health.error}</p>}
      {missing.length > 0 && (
        <p className="error">
          Models missing: {missing.map(([name]) => name).join(", ")}. Run scripts/download_models.sh.
        </p>
      )}
      <div className="layout">
        <aside>
          <NewVideo health={health.data} onCreated={(job) => { setSelected(job.id); void jobs.refresh(); }} />
          <section className="card">
            <h2>History</h2>
            {jobs.data?.length === 0 && <p className="muted">No videos yet.</p>}
            <ul className="history">
              {jobs.data?.map((job) => (
                <li key={job.id}>
                  <button className={job.id === selected ? "active" : ""} onClick={() => setSelected(job.id)}>
                    <span>{job.filename}</span>
                    <span className={`badge ${job.status}`}>{job.status}</span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        </aside>
        {selected ? (
          <JobDetail
            key={selected}
            id={selected}
            onChanged={() => void jobs.refresh()}
            onDeleted={() => { setSelected(null); void jobs.refresh(); }}
          />
        ) : (
          <section className="card empty">Your dubbed video will appear here.</section>
        )}
      </div>
    </main>
  );
}
