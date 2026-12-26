export type JobStatus = "uploading" | "queued" | "running" | "completed" | "failed" | "cancelled";

export interface StageState {
  status: "pending" | "running" | "done" | "failed" | "cancelled" | "skipped";
  seconds?: number;
  peak_rss_mb?: number;
  error?: string;
}

export interface Report {
  round_trip_wer: number;
  max_stretch: number;
  max_start_delay_s: number;
  held_frame_s: number;
  face: { usable_ratio: number; skipped_by_reason: Record<string, number> };
  lines: { index: number; source: string; translation: string; delta_s: number }[];
}

export interface Job {
  id: string;
  filename: string;
  status: JobStatus;
  stage: string | null;
  error: string;
  created_at: string;
  stages: Record<string, StageState>;
  progress?: { stage: string; fraction: number; detail: string };
  report?: Report;
}

export interface Health {
  ready: boolean;
  assets: Record<string, boolean>;
  limits: { max_duration_s: number; max_upload_mb: number; recommended_duration_s: number };
}

export interface JobFile {
  path: string;
  bytes: number;
}

export const isActive = (job: Job) => ["uploading", "queued", "running"].includes(job.status);
