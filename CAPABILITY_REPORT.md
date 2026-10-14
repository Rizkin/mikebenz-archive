# Capability Report — Phase A (sanitized)

Date: 2026-10-14. No credentials, cookies, or account data in this file.

## Toolchain

| Tool | Version | Path / note |
|---|---|---|
| Python | 3.13.3 | `C:\Python313\python.exe` |
| uv | installed (winget, astral-sh) | available for pinned env |
| ffmpeg | 9.0.1-essentials (gyan.dev) | already installed; no install needed |
| ffprobe | 9.0.1-essentials | verification tool present |
| winget | 1.29.380 | available for future installs |
| Node.js | 25.6.0 | for Playwright (Phase B) |
| yt-dlp | 2025.09.26 (venv) | installed in Phase B — see below |

## GPU — DEVIATION FROM PLAN

- **Detected: NVIDIA GeForce RTX 3050 Laptop GPU**, driver 592.00, 4096 MiB VRAM, **compute capability 8.6 (Ampere)**.
- The plan/prompts assumed GTX 1060 (Pascal, CC 6.1, no FP16 speedup → test int8/float32 first).
- CC 8.6 has tensor cores; CTranslate2 supports `float16` and `int8_float16` on CC ≥ 7.5. Benchmark plan must therefore test `float16`, `int8_float16`, and `int8` rather than the Pascal-specific int8/float32 pair.
- 4 GB VRAM constrains model size; expect `small`/`medium` class Whisper models only. **Measured numbers only — no forecasts.**

## Disk

- Working drive `D:`: 1.9 TB total, 1.4 TB used, **469 GB free** (75% used).
- Archive destination: pending operator input. Admission-control thresholds to be set against the confirmed destination's real free space.

## Network / accounts

- No live network calls made in Phase A. No credentials requested or stored.

## Phase B env

Date: 2026-10-14. Pinned environment created with `uv venv --python 3.13` (CPython 3.13.3) + `uv pip install -e ".[phase_b]"`. Both pins in `pyproject.toml` resolved exactly as written — **no pin changes**.

| Package | Resolved version | Verification |
|---|---|---|
| yt-dlp | 2025.09.26 | `.venv/Scripts/yt-dlp.exe --version` → `2025.09.26` |
| playwright | 1.55.0 | `importlib.metadata.version('playwright')` → `1.55.0` (note: the `playwright` module has no `__version__` attribute) |

Transitive deps installed: greenlet 3.5.6, pyee 13.0.1, typing-extensions 4.16.0. No lockfile generated (`uv pip install` does not write `uv.lock`).

Browsers (`playwright install chromium`):
- **Chromium 140.0.7339.16** (build 1187, matches playwright 1.55.0) — already present in the machine's ms-playwright cache; no new download needed. Launch verified locally (`about:blank` only, no live sites).
- **Firefox 141.0** (build 1490) is *available* for this playwright version but **not installed** — only Chromium was installed, per plan.
- No yt-dlp or Playwright activity against live sites; no cookies, no login.

## Open items

1. Operator: archive destination path.
2. Operator: confirm 469 GB (D:) is the destination free space, or supply the other drive's number.
3. Operator: one known subscriber post URL (for Phase B acceptance test; stored as a manifest seed, never with credentials).
