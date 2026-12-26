import { useState } from "react";
import { api } from "../api/client";
import { usePolling } from "../hooks/usePolling";
import { isActive, type Job } from "../types";

export function LogViewer({ job }: { job: Job }) {
  const [selected, setSelected] = useState("");
  const interval = isActive(job) ? 3000 : null;
  const key = `${job.id}:${job.status}`;
  const files = usePolling(() => api.files(job.id), interval, key);
  const content = usePolling(
    async () => (selected && !/\.(wav|mp4)$/.test(selected) ? api.text(job.id, selected) : ""),
    interval,
    `${key}:${selected}`,
  );

  return (
    <div className="logs">
      <select value={selected} onChange={(e) => setSelected(e.target.value)}>
        <option value="">Choose a log or stage output…</option>
        {files.data?.map((f) => (
          <option key={f.path} value={f.path}>
            {f.path} ({(f.bytes / 1024).toFixed(1)} KB)
          </option>
        ))}
      </select>
      {selected.endsWith(".wav") && <audio controls src={`/api/jobs/${job.id}/files/${selected}`} />}
      {selected && <a href={api.fileUrl(job.id, selected)}>Download this file</a>}
      {content.data && <pre>{content.data}</pre>}
    </div>
  );
}
