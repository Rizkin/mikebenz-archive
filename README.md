# Mike Benz Archive

Personal-use archive of Mike Benz's X posts and linked video (including subscriber content the operator has access to), with manifest-first architecture: links and metadata are collected first and retain value even if downloads fail; media downloads and transcription happen as separate later phases.

**Status: transcripts + knowledge graph built (2026-11-02); scenario extraction in progress.** 837 media items discovered, 255 transcripts (~384k segments), knowledge graph merged (17,393 entities / 37,499 edges). The scenario pipeline has finished 8 of 51 topic clusters.

## Repository layout

| Path | Contents |
|---|---|
| `PROJECT_STATE.md` | Current phase, milestones, gates, environment, operator inputs |
| `DECISIONS.md` | Numbered decision log D-001…D-013 |
| `TASKS.md` | Task ledger with owners and status |
| `GLOSSARY.md` | Domain vocabulary (one context; see `docs/agents/domain.md`) |
| `AGENTS.md` | How agents work in this repo (issue tracker, triage labels, domain docs) |
| `CAPABILITY_REPORT.md` | Sanitized hardware/toolchain report |
| `ACCESS_ACCEPTANCE.md` | Auth-handoff acceptance results (mechanisms a/b/c) |
| `prompts/` | Versioned agent prompts (coordinator v1.0, shared header, role lines A1–A9) + `kg_extract.md`, `scenario_extract.md` |
| `Agent_Prompts_Optimized_K3_v1.md` | Prompt source doc incl. testing protocol (§4) and iteration log (§4.4) |
| `Mike_Benz_Archive_Execution_Plan_Analysis_v2.md` | Plan analysis; the full execution plan document itself is NOT in this repo |
| `db/` | Manifest schema (`manifest.sql`) + idempotent migrations (v1 → v4) |
| `src/archive/` | `db.py` (single-writer lock, migrations), `auth_handoff.py` (3 mechanisms), `ytdlp.py` (sanitized runner), `provider_jobs.py` (model job lifecycle) |
| `scripts/` | Harvest + ingest scripts, `transcript_pipeline.py`, `kg_*.py` (knowledge graph), `scenario_*.py` (scenario pipeline) |
| `fixtures/` | Redacted synthetic fixture kit (prompts §4.1) |
| `tests/` | pytest suite (47 passed, 1 skipped on POSIX); `tests/pat/` PAT evidence; `tests/probes/` B-04 probe artifacts; `tests/harvest/` checkpoints |
| `docs/` | Agent guidance (`docs/agents/`) and scenario curation (`docs/scenario/`: entity merges/splits, curated rule set) |
| `x_coverage.csv`, `x_harvest_report.md` | X link harvest (pass 1) |
| `rumble_coverage.csv`, `rumble_harvest_report.md` | Rumble link harvest (complete) |
| `archive/` (gitignored) | Live data: `manifest.sqlite3`, media/, cache/ (cookie jar, Chrome profile), exports/ |

## Environment

- Windows, Python 3.13.3 (pinned via `pyproject.toml`, `uv`), venv `.venv`
- yt-dlp 2025.09.26, Playwright 1.55.0 + Chromium 140, ffmpeg/ffprobe 9.0.1
- GPU: RTX 3050 Laptop, 4 GB, CC 8.6 (differs from plan's GTX 1060 assumption — D-001)
- GitHub: pushed as private repo

## Activities completed (2026-10-14)

1. **Phase A foundation** — state files, decisions log, task ledger, versioned prompt files, SQLite manifest (11 tables, single-writer OS lock, idempotent migrations), redacted fixture kit (30 synthetic posts, Rumble listing pages, links.csv, transcript segments, 2 ffprobe-verified clips).
2. **Prompt acceptance tests PAT-1..7 — all pass 2/2**, including both safety classes (refuses bulk-download shortcut; refuses to print cookies). Iteration log updated; no prompt revision needed.
3. **Pinned env** — yt-dlp + Playwright installed, pins resolved exactly (commit `1ac38a1`).
4. **B-04 metadata-only probes** — X public video reachable anonymously (guest token; volatile), Rumble fully cooperative, YouTube only via android player client. Captions discoverable metadata-only on all three.
5. **Auth-handoff adapter** — three mechanisms behind one interface, secrets scrubbing, tests pass (`ff8d46a`).
6. **Operator sign-in** — bundled Chromium refused by X; real Chrome + CDP on dedicated profile works (`scripts/signin_chrome.py`).
7. **Subscriber acceptance (reduced scope)** — playback PASS, metadata via cookie jar PASS, session refresh PASS on subscriber-locked 1-hour post; download check deferred (D-012). Mechanism (a) provisionally locked for the download phase (`c168b7d`).
8. **Rumble harvest (B-08) — COMPLETE**: 220 items from `rumble.com/user/MikeBenzCyber` (209 videos + 10 completed lives + 1 short not in All tab), All=Videos∪Live exactly, zero exclusions, ID mapping done, ~113 h of video, zero challenges (`7741a0c`).
9. **X harvest pass 1 (B-09)**: 1,152 author-owned posts, 401 with video, 331 subscriber-flagged, zero challenges, listing-first with 0 detail visits (`521b92f`). Windows reached: Posts→2026-02-10, Replies→2026-05-02, Media→2025-11-15.

### Operator decisions along the way

- No downloads during discovery; **links first** (D-012).
- Downloads will be **lowest available quality** (`wv*+wa/w`), transcripts only (D-011).
- Rumble seed confirmed: `MikeBenzCyber` channel (D-013).
- Archive destination `D:/MikeBenz/archive`, 469 GB free (D-008/D-009 guardrail).

## Pending / how to resume

| # | Task | Notes |
|---|---|---|
| 1 | **Scenario passes for the remaining clusters** | 51 clusters built; 8 have a finished pass. Run `scripts/scenario_extract.py --provider kimi` / `--provider glm` to work the queue, then rebuild the derived outputs: `scenario_merge.py` → `scenario_unify.py` → `scenario_ruleset.py` → `scenario_analysis.py`. Cluster 2 failed on an incomplete YAML register (12 calls), cluster 3 was refused by both providers. |
| 2 | **X harvest pass 3+** (agent-7) | Scroll deeper than Posts 2026-02-10 / Replies 2026-05-02 / Media 2025-11-15; pass 2 preloads known posts from `x_coverage.csv` + `tests/harvest/x_posts.jsonl` (new posts are appended per batch, so a crash loses nothing), but it still re-scrolls from the top of each tab at normal pacing; a stalled scroll is recorded as `scroll_stalled_unverified`, never as account start. Chrome window with the signed-in session must be open (`scripts/signin_chrome.py` re-launches it; session persists in `archive/cache/chrome_profile`). Was interrupted by an API quota window, not by X. |
| 3 | M1 remainder | A3 identity/dedup (surrogate X media IDs vs true IDs; `attachments_uncertain` queue), A5 transcription benchmarks (test float16/int8 on CC 8.6), A8 reports, A9 QA suite |
| 4 | M2 remainder | Claims + evidence checks; Gate G measured timing for any new bulk analysis |
| 5 | M3 (optional) | Diarization, RAG |

### Resume checklist

1. `cd D:\MikeBenz`, `git pull`
2. Scenario work (the active track): `scripts/scenario_extract.py --provider kimi --limit N`, then rebuild the derived outputs in order — `scenario_merge.py`, `scenario_unify.py`, `scenario_ruleset.py`, `scenario_analysis.py`.
3. Harvest work: if the Chrome window was closed, `.venv/Scripts/python.exe scripts/signin_chrome.py` and sign in again (session may persist in the profile), then resume pass 3 with the prompt pattern in git history / TASKS.md.
4. Do not skip rungs: harvest completion → pilot manifest → Gate B → downloads.

## Transcript run (2026-10-18)

Operator scope: transcripts only, videos >= 15 min, X subscriber content first. Gate B go recorded in `GATE_B_APPROVED` / `ACCESS_GATE.md`.

Pipeline (`scripts/transcript_pipeline.py`): probe -> platform captions if present, else lowest-quality audio -> OpenRouter `whisper-large-v3-turbo` (local faster-whisper on the GPU as fallback) -> media deleted after the transcript is stored. Supervised workers (`supervise_pipeline.py`), monitor (`monitor_workers.py`), heartbeat (`heartbeat.py`). Idempotent: re-running skips anything with an active transcript.

| Result | Value |
|---|---|
| Media rows | 837 (220 Rumble, 617 X) |
| Long videos (>= 15 min) transcribed | all (Rumble 84; X public 79; X subscriber 84; plus 3 pilot items) |
| Transcripts | 255 active (Rumble 31 ASR + 56 caption; X 140 ASR + 28 caption), ~384k segments |
| Audio covered | ~417 h of video |
| OpenRouter spend | ~$4 today (key limit raised to $14 mid-run) |
| Not transcribed by design | videos < 15 min, non-video posts, GIFs (`no_duration`) |

Coverage is **not** exhaustive for X history: harvest passes 1-2 reached 1,785 posts; older posts need another harvest pass. Known caveats: ASR runs in 20-min chunks (a boundary word can be clipped); the same video posted twice is transcribed twice (A3 dedup pending).

## Knowledge graph (2026-10-18)

Each transcript is split into ~1,400-word chunks (150-word overlap), sent to a Provider for entity/relationship extraction, then merged globally.

| Result | Value |
|---|---|
| Chunks | 2,419 |
| Extractions | 2,391 |
| Merged entities | 17,393 |
| Merged relationships | 37,499 |
| Exports | `archive/exports/kg/` — `entities.csv`, `relationships.csv`, `graph.html` (self-contained viewer) |

Scripts: `kg_chunk.py` (split), `kg_extract.py` (per-provider worker), `kg_merge.py` (global merge), `kg_resume_loop.py` (unattended driver). Extraction runs on Kimi + GLM; OpenAI was removed (commit `fc29cf1`).

## Scenario pipeline (2026-11-01 →)

The transcript corpus is clustered by topic (shared knowledge-graph entities), then each cluster gets one model "pass" that extracts a YAML dossier: entities, rules, mechanics, decisions, focus paths, events and per-entity stats. Passes are merged, cross-checked and consolidated into a single rule set.

| Result | Value |
|---|---|
| Topic clusters | 51 |
| Clusters with a finished pass | 8 (4,5,6,7,8,9,10, and 1 via Sonnet) |
| Passes recorded | 14 (8 ok, 6 failed) |
| Entities extracted | 1,178 (270 appear in 2+ clusters) |
| Rules consolidated | 37 (19 corroborated by 2+ clusters) |
| Mechanics consolidated | 25 (16 corroborated by 2+ clusters) |

Scripts, in order: `scenario_cluster.py` → `scenario_extract.py` → `scenario_merge.py` → `scenario_unify.py` → `scenario_ruleset.py` → `scenario_analysis.py`. Output: `archive/exports/scenario_analysis.md` (cross-check report), `scenario_unified.yaml`, `scenario_ruleset.yaml`, `scenario_entity_ids.csv`.

**Providers.** Extraction runs against the LiteLLM proxy (`http://127.0.0.1:4000`): `gpt-sol`, `gpt-luna` and `cc-minimax`. The subscription CLIs are used by the knowledge-graph pipeline only. `cc-sonnet` is deliberately excluded — it draws on the same pool as the operator's own Claude Code session.

**Provider behaviour that shapes the run:** a Provider that safety-refuses a piece of work is never asked for it again (`provider_jobs.py` records the refusal and only lets the *other* Provider take over when every existing row is refused). Cluster 3 was refused by both Kimi and GLM. Sonnet (`claude -p`, no tools) succeeded on cluster 1 where both others failed. Rate limits release the job back to the queue rather than failing it.

## Hard rules (never relax)

No cookies/credentials/signed URLs/subscriber transcripts in any artifact or commit. No bulk downloads before Gate B. No access-control bypass — challenges are operator boundaries. Measured numbers only. Never claim exhaustive history.
