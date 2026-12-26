import type { Health, Job, JobFile } from "../types";

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : `HTTP ${response.status}`);
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

export const api = {
  health: () => request<Health>("/api/health"),
  jobs: () => request<Job[]>("/api/jobs"),
  job: (id: string) => request<Job>(`/api/jobs/${id}`),
  cancel: (id: string) => request<Job>(`/api/jobs/${id}/cancel`, { method: "POST" }),
  retry: (id: string) => request<Job>(`/api/jobs/${id}/retry`, { method: "POST" }),
  remove: (id: string) => request<void>(`/api/jobs/${id}`, { method: "DELETE" }),
  files: (id: string) => request<JobFile[]>(`/api/jobs/${id}/files`),
  text: async (id: string, path: string) => (await fetch(`/api/jobs/${id}/files/${path}`)).text(),
  videoUrl: (id: string, kind: "input" | "output", download = false) =>
    `/api/jobs/${id}/video?kind=${kind}${download ? "&download=true" : ""}`,
  fileUrl: (id: string, path: string) => `/api/jobs/${id}/files/${path}?download=true`,

  /** XMLHttpRequest because fetch cannot report upload progress. */
  upload(file: File, watermark: boolean, onProgress: (fraction: number) => void): Promise<Job> {
    const form = new FormData();
    form.append("video", file);
    form.append("consent", "true");
    form.append("watermark", String(watermark));
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", "/api/jobs");
      xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
      xhr.onerror = () => reject(new Error("Upload failed: is the server running?"));
      xhr.onload = () => {
        let body: any = null;
        try {
          body = JSON.parse(xhr.responseText);
        } catch {
          /* non-JSON error page */
        }
        if (xhr.status === 201) resolve(body as Job);
        else reject(new Error(body?.detail ?? `HTTP ${xhr.status}`));
      };
      xhr.send(form);
    });
  },
};
