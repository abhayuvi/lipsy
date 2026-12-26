# Lipsy

Upload or record a video of one person speaking **English** and get back the same person
speaking **Spanish**: translated, in an approximation of their own voice, with the mouth
redrawn to match.

Everything runs locally after setup. No cloud APIs and no HuggingFace access are needed.

> **Status: day-one prototype.** The pipeline works end to end, but output quality is still
> poor and has only been tested with synthetic clips and system voices. See
> [Known limitations](#known-limitations) and [Roadmap](#roadmap).

## Features

- Web app (React): upload or record from the webcam, watch each stage, compare original and
  dub side by side, download the result
- Command line interface for scripted runs
- Every stage logs its inputs, outputs, scores and timings, viewable in the UI
- Quality report per video (round-trip word error rate, timing drift, frames redrawn)
- Retry from the failed stage, cancel, delete
- Consent confirmation and an optional "AI dubbed" label on the output

## How it works

```
video ─> prepare ─> transcribe ─> translate ─> speak Spanish ─> apply speaker's voice
                                                                        │
result <─ assemble <─ lipsync <─ find face <─ fit timing <──────────────┘
```

| Step | Model | Source |
|---|---|---|
| Speech to text | Whisper large-v3-turbo | OpenAI |
| Translation | OPUS-MT en-es | Helsinki-NLP (pouta.csc.fi) |
| Spanish speech | Piper `es_MX-claude-high` via sherpa-onnx | GitHub releases |
| Voice conversion | kNN-VC (WavLM + HiFi-GAN) | GitHub releases |
| Face detection | YuNet | OpenCV Zoo |
| Lipsync | Wav2Lip GAN | GitHub |

Each stage runs in its own process, so only one model is in memory at a time.

## Requirements

- macOS (Apple Silicon tested) or Linux
- 16 GB RAM recommended
- About 10 GB free disk (model weights are about 6 GB)
- [uv](https://docs.astral.sh/uv/) and git

Python 3.10, Node.js and ffmpeg are installed inside the project folder by `make setup`.

## Quick start

```bash
git clone https://github.com/abhayuvi/lipsy.git
cd lipsy
make setup    # Python environment, ffmpeg, Node.js, frontend build
make models   # download model weights (checksummed)
make serve    # http://127.0.0.1:8000
```

Stop the server with `Ctrl+C`.

### Command line

```bash
backend/.venv/bin/lipsy check
backend/.venv/bin/lipsy run input.mp4 -o spanish.mp4 --i-have-consent
```

### Development

```bash
make serve     # API on :8000
make dev-ui    # hot-reloading UI on :5173
make test
make lint
make sample    # synthetic test clip (macOS only)
```

## Input requirements

| | |
|---|---|
| Speaker | one person, speaking English |
| Shot | continuous, no cuts |
| Face | frontal and unobstructed |
| Audio | no background music |
| Length | 30 to 60 seconds is best; 120 seconds maximum |
| Resolution | up to 720p (larger is scaled down) |

## Project layout

```
backend/lipsy/
  core/       pure logic with unit tests (segmentation, timing, pose, mel, WER)
  stages/     one module per pipeline step
  pipeline/   job store, orchestrator, background worker
  api/        FastAPI app and routes
  media/      ffmpeg and audio helpers
backend/tests/
frontend/src/ React + TypeScript UI
scripts/      setup, model download, sample clip
docs/         architecture notes
```

Runtime data is not committed: `models/`, `jobs/`, `third_party/`, `samples/`.

## Configuration

Every setting in [backend/lipsy/config.py](backend/lipsy/config.py) can be overridden with a
`LIPSY_<NAME>` environment variable:

```bash
LIPSY_QUALITY_CHECK=false make serve      # skip the second Whisper pass
LIPSY_MAX_YAW_DEG=25 make serve           # stricter head-turn skipping
```

To use a Spain Spanish voice, set `LIPSY_SPANISH_VOICE=es_ES-davefx-medium` for both
`make models` and `make serve`.

## Logs

Each job writes to `jobs/<id>/`: readable logs, JSON-lines logs, captured stdout/stderr and
the output of every stage. Details are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

Job folders contain voice and face data and are kept until you delete the job.

## Known limitations

- Output quality is not yet good enough to demo
- The voice is converted rather than natively cloned: rhythm and accent come from the stock
  voice, and audio is 16 kHz
- The mouth area is soft (Wav2Lip works on a 96x96 crop)
- English to Spanish only; the translator can mix Spain and Latin American forms
- One face only; hands or objects over the mouth are not reliably detected
- No authentication: the server listens on `127.0.0.1` only and must not be exposed

## Roadmap

- [ ] Test with real footage and record baseline quality
- [ ] Better voice cloning (for example XTTS v2, if its weights can be obtained)
- [ ] Sharper mouth (face restoration or a higher resolution lipsync model)
- [ ] Consistent Latin American or Spain translation
- [ ] Faster runs on Apple Silicon

## Consent and licensing

Only process a video if the person in it has agreed to have their voice and face edited.

**Non-commercial, internal demo use only.** The Wav2Lip code and checkpoint are restricted
to research and non-commercial use. Check each model's licence before any other use. This
repository does not include model weights or third-party model code.
