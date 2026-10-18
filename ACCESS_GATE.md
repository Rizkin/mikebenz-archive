# Gate B - access & measurements (2026-10-18)

**Operator go:** given 2026-10-18 for the transcript pipeline (`GATE_B_APPROVED`). Scope: videos >= 15 min only; platform captions first, else lowest-quality audio -> Whisper; media deleted after transcription; X subscriber first.

## Versions
yt-dlp 2025.09.26; faster-whisper (uv-pinned, see pyproject); CUDA OK on RTX 3050 4 GB in WSL2; ffmpeg/ffprobe system.

## Measured (pilot, 12 items; `pilot_probe_results.csv`, `pilot_download_results.csv`, `caption_fetch_results.csv`)
| Metric | Value |
|---|---|
| Probe success | 12/12 (Rumble anonymous, X public anonymous, X subscriber via cookie jar) |
| Captions present | 7/12 (3 Rumble auto, 4 X); 1 item had no video |
| Auto-caption vs Whisper agreement | 96% word-sequence similarity (Rumble v6s6rpl) |
| Whisper speed | small float16 35x, medium int8_float16 18-21x real time |
| Rumble min-quality size | ~90 MB/hour (combined stream; no audio-only format) |
| Rumble download speed | 8-27 Mbps |
| Bitrate-based size estimates | unreliable (up to 50x off) - not used |

## Storage
Media is deleted after transcription; peak = one file per worker (<= ~0.3 GB/hour of video). Transcripts are text (MBs). Free: ~919 GB; D-009 floor (50 GB / 15%) enforced before every fetch (`guards.check_admission`).

## Blockers / caveats
- X durations unknown until probed (pipeline probes first). X video counts from harvest include non-video posts.
- X harvest is not exhaustive (passes 1-2 only: 1,785 posts); more history needs further passes.
- Parallelism: X is one sequential worker (account safety); Rumble up to 4 workers; one GPU job at a time (flock).
- Challenge/rate-limit signals stop a worker after 3 in a row; nothing is bypassed.
