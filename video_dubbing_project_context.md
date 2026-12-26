# Video Dubbing with Lipsync: Project Context

Purpose of this file: persistent context for an AI coding assistant working on this project. It records the goal, the decisions already made, the constraints, and the open questions, so earlier planning does not need to be repeated.

## 1. Goal

Build a demo product that takes an uploaded video of one person speaking English and returns a video where the same person appears to speak Spanish, with the voice cloned and the mouth movements regenerated to match the Spanish audio. The target language should be configurable later. Spanish is the first target.

Corrected on 2026-12-26: an earlier version of this file had the direction reversed (Spanish to English).

This is a demo, not a production system. It must work reliably inside a narrow input contract. It should not try to handle edge cases.

## 2. Input contract for the demo (locked)

* Resolution: 720p maximum
* Frame rate: 25 fps
* Length: 30 to 60 seconds (under 2 minutes at the absolute limit)
* One speaker, one continuous shot, no cutaways
* Face frontal and unobstructed for the whole clip
* No background music
* English to Spanish only

Everything in the sizing and timing estimates below assumes this contract.

## 3. Pipeline (sequential, one stage at a time)

1. Ingest: demux audio and extract frames with ffmpeg
2. ASR: transcribe English with segment timestamps
3. Translate English to Spanish (LLM API, or opus mt en es offline)
4. Voice cloning TTS: synthesize Spanish in the speaker's voice from a roughly 10 second reference
5. Timing fit: assemble dubbed segments onto the original timeline
6. Face detection per frame, plus skip checks (see section 6)
7. Lipsync: regenerate the mouth region from the dubbed audio
8. Optional face restoration (off by default)
9. Mux audio and video into the final file

Each stage is a separate script that reads and writes files on disk. Models are loaded, run, and unloaded per stage so peak VRAM stays near the largest single model.

## 4. Models

| Stage | Model | Disk | VRAM when active |
|---|---|---|---|
| ASR | faster whisper large v3 (float16) or original OpenAI Whisper | 3.1 GB | 4.5 GB |
| Alignment (optional, dropped for demo) | wav2vec2 Spanish via WhisperX | 1.2 GB | 1.5 GB |
| Translation | LLM API, or opus mt en es | 0 or 0.3 GB | 0 or 1 GB |
| Voice clone TTS | XTTS v2 (demo), Chatterbox (product candidate) | 1.9 GB | 4 GB |
| Face detect | s3fd (ships with Wav2Lip) | 0.09 GB | 2 GB |
| Lipsync | wav2lip_gan.pth | 0.44 GB | 2.5 GB |
| Restore (optional) | GFPGAN v1.4 | 0.35 GB | 2 GB |

Total download is about 8 GB. Peak VRAM with sequential load and unload is about 4.5 GB. Loading everything at once is about 16 GB.

## 5. Licensing (check before this becomes a product)

* Whisper and faster whisper: MIT, commercial use fine
* opus mt: CC BY 4.0, commercial use fine with credit
* GFPGAN: Apache 2.0, commercial use fine
* XTTS v2: Coqui Public Model License, non commercial only without a separate agreement
* Wav2Lip checkpoints: research and non commercial use only

Fine for an internal demo. For a product, replace XTTS with something like Chatterbox (permissive license, zero shot cloning, MPS support) and license a commercial lipsync API or train a model.

Consent: get written consent for the source video and the voice before demoing to anyone, even internally.

## 6. Key design decisions

### Timing (simplified for v1)

English to Spanish changes spoken duration by roughly 10 to 20 percent per utterance, in either direction, and the error is not constant. Because the mouth is regenerated from the dubbed audio, per line viseme matching is not needed. Length aware translation is dropped for v1.

What remains:

* Segment the source on silence with voice activity detection
* Pin each dubbed segment to the start time of its original segment
* Let the segment length float and absorb the difference into the pause after it
* Only intervene when a segment would run into the next one: apply mild time stretch (about 0.92x to 1.10x) or regenerate a shorter translation
* Total duration must still match the source video. Options if not: pad silence, trim or hold frames, or retime the video by under about 5 percent
* Time stretching cloned speech beyond about 10 to 15 percent sounds unnatural. F5 TTS is worth a look later because it accepts a target duration.

### Occlusion (in scope for v1, handled by exclusion)

Lipsync redraws only a cropped mouth region and will paint a mouth onto a hand, microphone, or turned head. Handle it with two checks from the face detector:

* Skip frames where face detection confidence drops sharply
* Skip frames where head yaw exceeds about 30 degrees from frontal

On skipped frames, pass the original pixels through. Hand gestures beside the face (not crossing it) are ignored in v1.

### Out of scope for v1

Diarization, active speaker detection, source separation, gesture handling, shot cuts, overlapping speech, multiple languages, music preservation.

### GFPGAN

Face restoration fixes the soft mouth caused by Wav2Lip working on a 96x96 crop. It adds about 100 to 150 seconds per minute of video, can introduce flicker, and can slightly alter identity. Leave it off by default and enable only if raw output looks too soft.

## 7. Hardware and runtime

Estimates for a 60 second 720p clip (1500 frames), on an RTX 4090 class GPU:

| Stage | Time |
|---|---|
| Demux | 5 to 10 s |
| Whisper large v3 | 5 to 12 s |
| Translation (API) | 2 to 6 s |
| XTTS v2 | 15 to 35 s |
| Timing fit | 2 s |
| Face detection | 40 to 75 s |
| Wav2Lip | 25 to 50 s |
| Mux and encode | 5 to 10 s |
| Total | 100 to 200 s (about 2x to 3.5x realtime) |

* With GFPGAN: about 4x to 6x realtime
* On a T4 or RTX 3060: 2x to 3x slower than the above
* Cold start: 30 to 60 seconds on first request, so keep a warm worker
* Face detection, not lipsync, is the largest single cost. Later, detect every fifth frame and interpolate.
* Cloud cost is roughly 3 cents of compute per minute of video on an L4 or A10G

Requirements:

* Minimum: 8 GB VRAM, 16 GB system RAM, 60 GB SSD
* Recommended: 16 to 24 GB VRAM, 32 GB RAM, 100 GB NVMe
* CPU only is not viable
* Wav2Lip holds raw frames in RAM: about 2.7 MB per 720p frame, about 4.1 GB for a 60 second clip (two copies during compositing). At 1080p it is about 9.3 GB. Cap input at 720p or process in chunks of 250 frames.
* Disk per job: 3 to 6 GB per minute of source. Clean up after each job.

## 8. Dependency trap

Wav2Lip (2020) pins old librosa 0.9.x and numpy below 2.0. XTTS v2 and faster whisper need current numpy and transformers. They cannot share one environment.

Solution: two Python 3.10 virtual environments (or containers). The orchestrator calls each as a subprocess and passes files on disk. Do not try to unify them. Base stack: Python 3.10, CUDA 12.1, torch 2.1 or later, ffmpeg with libx264.

## 9. Where to run it

| Machine | Verdict |
|---|---|
| Dell Pro 14 (Intel Core Ultra 7 255U, 16 GB RAM, integrated Intel graphics, no CUDA) | Not viable for the GPU stages. CPU only would take 30 to 60 minutes per one minute clip. Good for writing orchestrator, API, frontend, and testing ASR and translation. |
| Kaggle notebook (free T4, dual T4, or P100, 30 GPU hours per week, 12 hour sessions, about 20 GB working disk) | Good for weeks 1 and 2. No persistent public server, so no FastAPI demo UI. Shared Python environment, so split into two notebooks: one for ASR, translation, TTS (outputs audio file), one for face detection and Wav2Lip. |
| Google Colab | Works, but free tier disconnects often and GPU is not guaranteed. |
| Rented GPU (RTX 4090, L4, A10G on RunPod or similar, about 40 to 90 cents per hour) | Best for week 3 and the demo UI. Roughly 20 to 40 dollars for three weeks of intermittent use. |
| Apple MacBook M1 | Workable for development with short clips. See below. |

### Apple M1 notes

* No CUDA. PyTorch uses the Metal backend (MPS). Set `PYTORCH_ENABLE_MPS_FALLBACK=1` for Wav2Lip.
* faster whisper does not use the Mac GPU. Use whisper.cpp or MLX Whisper.
* XTTS v2 runs but many operations fall back to CPU, so synthesis is slow. Chatterbox has MPS support.
* Estimated (not measured) time for a 60 second 720p clip: about 10 to 25 minutes. Test with 20 to 30 second clips (4 to 10 minutes per run).
* 8 GB RAM is very tight (strict sequential loading, 20 to 30 second clips). 16 GB is comfortable.
* An Air has no fan and will throttle on long runs.
* Use native arm64 Python 3.10, not Rosetta. Install ffmpeg with Homebrew. Use two virtual environments as in section 8.
* Open question: how much RAM the M1 has.

## 10. HuggingFace restrictions (user cannot use HuggingFace)

User cannot access HuggingFace. Library behavior:

* faster whisper: pulls weights from HuggingFace by default when given a model name. Fix: download the CTranslate2 weights folder elsewhere and load from a local path, or use the original OpenAI Whisper package (weights from `openaipublic.azureedge.net`, slower).
* opus mt through transformers `from_pretrained`: uses HuggingFace. Raw checkpoints are at `object.pouta.csc.fi/OPUS-MT-models` and need non transformers tooling to load.
* XTTS v2 through Coqui TTS: own model manager, not HuggingFace.
* Wav2Lip and GFPGAN: plain `torch.load` on local files, no hub.

Safety net: set `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1` so any hidden HuggingFace call fails loudly instead of hanging.

Non HuggingFace sources:

* Whisper: Kaggle Models hub (attach via sidebar) or OpenAI's own host
* XTTS v2: Coqui's own storage, or Kaggle Models community uploads
* Wav2Lip checkpoint and s3fd: official repo Google Drive links, GitHub release forks, or Kaggle Models
* GFPGAN: GitHub releases at `github.com/TencentARC/GFPGAN`

Open question: whether HuggingFace is blocked at the organization network level or avoided by preference. That decides whether download once then run offline is viable.

## 11. Plan (3 weeks)

* Week 1, stages in isolation: five standalone scripts (transcribe, translate, TTS clone, face detection plus Wav2Lip, mux) each tested on one clip from the command line. Find the weakest stage (often TTS).
* Week 2, wire together: one orchestrator (input path to output path, temp dir per job, load and unload models per stage), the simple timing logic, the two skip checks. Run a five clip regression set after every change.
* Week 3, make it demoable: FastAPI upload and job status endpoints, a job queue, a plain HTML page with file picker, progress, and side by side player. Spend remaining time on the biggest visible quality issue (usually mouth blur or voice similarity).

## 12. Quality metrics (for later)

* LSE D and LSE C from SyncNet for lip to audio alignment
* Round trip WER (transcribe the dub, compare to intended translation)
* Speaker embedding cosine similarity for voice fidelity
* COMET or an LLM judge for translation quality
* Duration delta per segment
* Keep 20 to 30 hard clips as a hand scored regression suite

## 13. Later phases (not v1)

Real footage handling (diarization, active speaker detection, source separation, shot cuts), a transcript editor with per line retakes and glossary, async queue with progress and versioning, provenance metadata (C2PA) and audio watermarking, consent capture, retention policy, and compliance with synthetic media rules (for example the EU AI Act transparency obligations).

## 14. Open questions

1. Which machine is the primary dev environment (M1 with how much RAM, Kaggle, or a rented GPU)?
2. Is HuggingFace blocked at the network level or avoided by choice?
3. Demo audience and target content type: short form marketing (forgiving) or long form corporate (one glitch ruins it)?
4. Will the demo ever become a commercial product? If yes, swap XTTS and Wav2Lip early.
5. A mention of "Wispr Flow" came up. If it means the dictation app, it has no public API and does not fit inside the pipeline (it is useful only for dictating notes and prompts while building). If it meant Whisper, see section 4. Not yet clarified.
