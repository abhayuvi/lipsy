"""HTTP endpoints."""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse

from ..logging_setup import log
from ..pipeline.store import TERMINAL, now
from ..stages.base import STAGES, stage_dirname
from ..utils import read_json

router = APIRouter()
logger = logging.getLogger("lipsy.api")

ALLOWED_SUFFIXES = {".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi"}
ARTIFACT_SUFFIXES = {".json", ".csv", ".wav", ".log", ".mp4"}
LOG_TAIL_BYTES = 200_000


def _job_or_404(request: Request, job_id: str) -> tuple[dict, Path]:
    store = request.app.state.store
    try:
        return store.get(job_id), store.path(job_id)
    except KeyError:
        raise HTTPException(404, "Job not found") from None


def _view(request: Request, job: dict) -> dict:
    directory = request.app.state.store.path(job["id"])
    progress = directory / "progress.json"
    if job["status"] == "running" and progress.exists():
        job = {**job, "progress": read_json(progress)}
    report = directory / "work" / stage_dirname("quality") / "report.json"
    if report.exists():
        job = {**job, "report": read_json(report)}
    return job


@router.get("/health")
def health(request: Request) -> dict:
    cfg = request.app.state.settings
    assets = {name: path.exists() for name, path in cfg.required_assets().items()}
    return {
        "ready": all(assets.values()),
        "assets": assets,
        "limits": {"max_duration_s": cfg.max_duration_s, "max_upload_mb": cfg.max_upload_mb,
                   "recommended_duration_s": cfg.recommended_duration_s},
    }


@router.post("/jobs", status_code=201)
def create_job(
    request: Request,
    video: UploadFile = File(...),
    consent: bool = Form(False),
    watermark: bool = Form(True),
) -> dict:
    cfg, store = request.app.state.settings, request.app.state.store
    if not consent:
        raise HTTPException(400, "Confirm you have consent to clone this voice and face")
    filename = Path(video.filename or "video.mp4").name[:120]
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(415, f"Unsupported file type. Use {sorted(ALLOWED_SUFFIXES)}")

    job, target = store.create(filename, suffix,
                               {"watermark": watermark, "consent_given_at": now()})
    size, limit = 0, cfg.max_upload_mb * 1024 * 1024
    try:
        with open(target, "wb") as handle:
            while chunk := video.file.read(1 << 20):
                size += len(chunk)
                if size > limit:
                    raise HTTPException(413, f"File exceeds {cfg.max_upload_mb} MB")
                handle.write(chunk)
        if size == 0:
            raise HTTPException(400, "The file is empty")
    except BaseException:
        store.delete(job["id"])
        raise
    job = store.update(job["id"], status="queued")
    log(logger, "job created", job=job["id"], file=filename, bytes=size)
    request.app.state.worker.submit(job["id"])
    return job


@router.get("/jobs")
def list_jobs(request: Request) -> list[dict]:
    return request.app.state.store.list()


@router.get("/jobs/{job_id}")
def get_job(request: Request, job_id: str) -> dict:
    job, _ = _job_or_404(request, job_id)
    return _view(request, job)


@router.post("/jobs/{job_id}/cancel")
def cancel_job(request: Request, job_id: str) -> dict:
    job, directory = _job_or_404(request, job_id)
    if job["status"] in TERMINAL:
        raise HTTPException(409, "Job has already finished")
    (directory / "cancel").touch()
    if job["status"] == "queued":
        job = request.app.state.store.update(job_id, status="cancelled", finished_at=now())
    return job


@router.post("/jobs/{job_id}/retry")
def retry_job(request: Request, job_id: str, from_stage: str | None = None) -> dict:
    job, _ = _job_or_404(request, job_id)
    if job["status"] not in TERMINAL:
        raise HTTPException(409, "Job is still active")
    if from_stage is None:
        from_stage = next(
            (s for s in STAGES if job["stages"].get(s, {}).get("status") != "done"), STAGES[0])
    if from_stage not in STAGES:
        raise HTTPException(400, "Unknown stage")
    # A stage can only restart if everything before it succeeded.
    earlier = STAGES[: STAGES.index(from_stage)]
    if any(job["stages"].get(s, {}).get("status") != "done" for s in earlier):
        raise HTTPException(409, "An earlier stage has not completed")
    job = request.app.state.store.reset_from(job_id, from_stage)
    request.app.state.worker.submit(job_id)
    return job


@router.delete("/jobs/{job_id}", status_code=204)
def delete_job(request: Request, job_id: str) -> None:
    job, _ = _job_or_404(request, job_id)
    if job["status"] not in TERMINAL:
        raise HTTPException(409, "Cancel the job before deleting it")
    request.app.state.store.delete(job_id)


@router.get("/jobs/{job_id}/video")
def get_video(request: Request, job_id: str, kind: str = "output", download: bool = False):
    job, directory = _job_or_404(request, job_id)
    if kind == "output":
        path = directory / "output" / "result.mp4"
        if job["status"] != "completed" or not path.exists():
            raise HTTPException(404, "The dubbed video is not ready")
    elif kind == "input":
        # The untouched upload, for side by side comparison.
        path = next((directory / "input").glob("original.*"), None)
        if path is None:
            raise HTTPException(404, "Input not found")
    else:
        raise HTTPException(400, "kind must be 'input' or 'output'")
    name = f"{Path(job['filename']).stem}_spanish{path.suffix}" if download else None
    return FileResponse(path, filename=name)


@router.get("/jobs/{job_id}/files")
def list_files(request: Request, job_id: str) -> list[dict]:
    _, directory = _job_or_404(request, job_id)
    return [
        {"path": str(p.relative_to(directory)), "bytes": p.stat().st_size}
        for folder in ("logs", "work")
        for p in sorted((directory / folder).rglob("*"))
        if p.is_file() and p.suffix in ARTIFACT_SUFFIXES
    ]


@router.get("/jobs/{job_id}/files/{file_path:path}")
def get_file(request: Request, job_id: str, file_path: str, download: bool = False):
    _, directory = _job_or_404(request, job_id)
    path = (directory / file_path).resolve()
    if (not path.is_relative_to(directory.resolve()) or not path.is_file()
            or path.suffix not in ARTIFACT_SUFFIXES):
        raise HTTPException(404, "File not found")
    if download or path.suffix in {".wav", ".mp4"}:
        return FileResponse(path, filename=path.name if download else None)
    with open(path, "rb") as handle:
        handle.seek(max(0, path.stat().st_size - LOG_TAIL_BYTES))
        return PlainTextResponse(handle.read().decode("utf-8", errors="replace"))
