# Architecture

```
React UI ─HTTP─> FastAPI ─> job queue (one worker) ─> orchestrator
                                                        └─ one subprocess per stage
```

Each stage is its own process, reads and writes files in the job directory, and frees its
model on exit, so only one model is in memory at a time.

```
backend/lipsy/
  core/      pure logic, unit tested (segmentation, timing, pose, mel, WER)
  stages/    one module per pipeline step, plus the shared runner
  pipeline/  job store, orchestrator, worker
  api/       HTTP layer
  media/     ffmpeg and audio helpers
frontend/src/  api client, hooks, components
```

## Stages and what each one records

| Folder in `work/` | Does | Recorded output |
|---|---|---|
| `01_ingest` | validate, scale to 720p, 25 fps | `video_info.json`, normalised video, WAVs |
| `02_asr` | Whisper with word timestamps, split on pauses | `whisper_raw.json`, `segments.json`, `reference.wav`; per segment confidence in the log |
| `03_translate` | opus-mt English to Spanish | `translations.json` with every candidate and score |
| `04_tts` | Piper speaks Spanish in a stock voice | one WAV per line, `synthesised.json`; speed, duration, inference time |
| `05_voice` | kNN-VC converts to the speaker's voice | converted WAVs, `voiced.json`; frame counts, loudness, inference time |
| `06_timing` | place lines on the timeline | `plan.json`, `dubbed.wav`; stretch and delay per line |
| `07_faces` | YuNet detection and skip checks | `detections.csv` (every frame), `boxes.json`, `summary.json` |
| `08_lipsync` | Wav2Lip GAN, feathered blend | mel statistics, per batch timing and output statistics |
| `09_mux` | join video and audio | `result.json` |
| `10_quality` | transcribe the dub, compare | `report.json` (WER, timing drift) |

Every folder also has `metrics.json` (seconds, peak memory, error).

## Logs

In `jobs/<id>/logs/`, for each stage:

- `NN_stage.log`: readable
- `NN_stage.jsonl`: the same records as JSON lines
- `NN_stage.out.log`: everything printed to stdout/stderr, including library warnings

`DEBUG` records (ffmpeg commands, every word, every frame) go to the files, not the console.
Server and request logs are in `jobs/_server/`. The UI shows all job logs.

## Timing rules

1. Each line starts where the original started.
2. If it is too long for its slot, the voice speaks up to 1.15x faster, then shorter
   translation candidates are tried.
3. Then speed it up by at most 1.10x.
4. Then delay later lines into their pauses (1.15x only if the video end would be passed).
5. If it still does not fit, the last frame is held. Speech is never cut.

## Configuration

Any field in `backend/lipsy/config.py` can be set with `LIPSY_<NAME>`, for example
`LIPSY_MAX_YAW_DEG=25`, `LIPSY_QUALITY_CHECK=false`, `LIPSY_WHISPER_MODEL=medium`
(run `make models` with the same variable first).

## Changes from the original plan

| Plan | Built | Why |
|---|---|---|
| XTTS v2 | Piper Spanish voice + kNN-VC conversion | XTTS downloads redirect to HuggingFace; no other direct Spanish cloning model was found |
| faster-whisper large-v3 | openai-whisper large-v3-turbo | Weights from OpenAI's host; smaller |
| s3fd detector | YuNet | Much smaller, and gives landmarks for the head angle check |
| two virtual environments | one | Only Wav2Lip's model definition is imported, so its old pins do not apply |
| extract all frames | stream frames | Flat memory and disk use |

## Known limitations

- English to Spanish only.
- The voice is converted, not natively cloned: timbre follows the speaker, but rhythm and
  accent come from the stock voice, and sounds missing from the English sample may be
  approximated. Under about 30 s of speech the match is noticeably weaker.
- Dubbed audio is 16 kHz (the converter's rate), so it sounds slightly less crisp.
- One face: the largest one is dubbed.
- Head angle is an estimate from five landmarks; it only measures left/right turn.
- Hands or objects crossing the mouth are only caught if detection confidence drops.
- Wav2Lip works on a 96x96 crop, so the mouth is soft. GFPGAN restoration is not included.
- Background sound is replaced by the dubbed track.
- The server has no login and listens on 127.0.0.1 only. Do not expose it as is.
