# Analysis: Mike Benz Archive Execution Plan — v2 (revised per owner feedback)

**Status:** v1 of this analysis proposed five substantive amendments plus patches. The owner adjudicated each item: two omissions accepted, one strengthening accepted, two recommendations corrected rather than adopted. This v2 records the settled position. Accepted amendments are restated in corrected form; rejected v1 elements are preserved in §8 so the reasoning trail remains.

**Standing verdict:** The plan's architecture, provenance model, storage honesty, and failure-state design remain sound. The agreed revision is targeted, not wholesale: (1) specify the authentication handoff as an explicit adapter with acceptance tests; (2) benchmark discovery throughput with a metric set beyond posts/hour; (3) strengthen the full-analysis runtime gate using measured end-to-end cost per window, with v1's numeric forecasts withdrawn; (4) restructure delivery into three milestones without deferring core entity analysis; (5) reduce initial agent concurrency to a lead plus at most two fixture-independent agents.

## 1. What the plan gets right (unchanged from v1)

- Manifest-first architecture; discovered links retain value even when download fails; SQLite single-writer; per-stage states.
- Four-count honest reporting (observed / discovered / archived / transcribed); no completeness claims from scroll exhaustion.
- Explicit storage arithmetic with a named conflict and stop-and-choose behavior (§2.2).
- Experiment budgets with kill conditions (§8); failure state machine with operator boundaries (§9).
- Secrets hygiene; redacted fixtures; pilot-first strategy; classic pitfalls already covered (multi-attachment posts, pinned items, `blob:` URLs, virtualized lists, quote-post recursion, repost exclusion, Rumble ID mappings, resumability).

## 2. Accepted amendment A — Authentication handoff (restated)

**Problem (confirmed):** the plan tests authenticated subscriber retrieval but never defines how the downloader receives the authorized session. Real implementation gap; belongs early in Phase B.

**v1 overreach, corrected:** v1 presented "Firefox profile" vs "in-context capture" as the two options and recommended choosing before login. Owner feedback correctly qualifies both:

- Cookies-from-browser against a **Firefox profile** is a candidate, not a proven easiest path. Playwright ships a patched Firefox build and does not support ordinary branded Firefox directly; profile interoperability and subscriber playback still need testing. Also, the operative risk variable is the actual browser/platform/encryption configuration — "Chrome/Edge ≥127" is too broad as a version rule, though Chrome's App-Bound Encryption is a documented upstream breakage class.
- **Playwright's APIRequestContext** shares browser cookies but holds responses in memory; it does not by itself solve segmented video, resumability, expired URLs, or required headers. Using it as the downloader for long recordings could create the problem it avoids.
- **Third approach (preferred starting hypothesis):** obtain relevant cookies from the running authorized Playwright context (`browser_context.cookies()`) and pass them to yt-dlp via a controlled, local-only cookie jar. This avoids relying on decryption of any on-disk cookie database and keeps credentials out of files that persist.

**Agreed amendment:** make the authentication handoff an explicit adapter with an acceptance test proving, as separate checks: subscriber playback, metadata extraction, download completion, and session refresh after URL expiry. Evaluate the three mechanisms against the live pilot; do not lock the project to Firefox — or any single mechanism — before the subscriber-video test succeeds.

## 3. Accepted amendment B — Discovery throughput benchmark (expanded)

Accepted as v1's strongest addition, and widened: posts/hour alone can reward an inefficient collector. Agreed metric set:

- Unique posts discovered per hour; new in-scope videos discovered per hour.
- Detail-page visits required per useful video — drive this down via listing-first collection: gather listing metadata first; open detail pages only where information is missing or thread expansion is needed.
- Duplicate yield across Posts / Replies / Media / search.
- Challenge, throttling, and failure frequency; operator intervention time.

Add bounded sessions, checkpoints, conservative pacing, and stop conditions. Do not invent a universally "safe" request rate, and do not conclude that account restrictions are impossible at low speed; treat pacing as an operator-agreed policy.

## 4. Accepted amendment C — Analysis runtime gate (strengthened, numerics removed)

**Accepted concern; v1's numbers rejected as facts.** "Whisper 2–4× realtime", "LLM 5–12 tok/s", "days-to-weeks per pass" are workload-dependent forecasts and must not appear as claims. ("2–4× realtime" is itself ambiguous unless expressed as processing-hours per audio-hour.)

**Hardware facts safe to state:** the GTX 1060 is Pascal (compute capability 6.1) with no tensor cores; CTranslate2's documented behavior for CC 6.1 supports `int8_float32` and converts unsupported FP16 configurations — so explicitly test INT8/FP32 rather than assuming modern-GPU FP16 behavior. Everything else is a measurement, not a prediction.

**Note:** the existing plan already requires hardware benchmarks, supported-compute-type checks, Gate G measured projections, and analysis windows/hour. This amendment strengthens existing safeguards; it does not add a parallel regime.

**Agreed strengthening:** before any full-analysis batch, measure end-to-end **seconds per transcript window**, including prompt processing, generation, schema validation, and retries — then project the entire remaining corpus from that measurement. The projection is a required, explicit Gate G output.

## 5. Accepted amendment D — Delivery milestones (replaces the A–G+K fence)

**v1's literal boundary rejected.** The requested entity analysis is core scope and remains a committed objective. The "Stage 1 = A–G + K" fence had real defects: Phase K report work partly depends on I–J outputs; Phase L holds essential recovery/idempotency/backup/manual-update tests that must not be deferred; Phase H mixes optional diarization with essential transcript QA.

**Agreed structure:**

| Milestone | Scope | Plan phases |
|---|---|---|
| **1 — Reliable archive** | Discovery, authentication, downloads, captions/ASR, basic transcript QA, archive exports, recovery, backups, manual updates | A–G, the QA half of H, K (archive portions), L |
| **2 — Transcript intelligence** | Entity resolution, concepts, claims, relations, evidence checks, analysis reports | I, J, K (analysis reports) |
| **3 — Optional enhancements** | Automated diarization; later RAG implementation | diarization half of H, M |

Milestones are delivery ordering, not priority demotion: Milestone 2 stays committed; Milestone 3 remains optional until measurements justify it. This does not change the start sequence — execution still begins with Phases A–B and pauses at Gate B for real access/storage results.

## 6. Accepted amendment E — Agent concurrency (reduced, not discarded)

**v1's conclusion overgeneralized.** "One browser" limits live scraping, not coding parallelism — X discovery, Rumble parsing, storage guards, and fixture-based tests can genuinely proceed independently.

**Agreed:** one lead agent plus at most two additional coding agents initially, engaged only when they hold independent files and work from fixtures. Keep the ten roles as ownership categories, not running processes. Browser control and GPU processing remain serialized throughout.

## 7. Smaller patches — final dispositions

| Patch | Disposition |
|---|---|
| Install ffmpeg/ffprobe in Phase A | **Accepted** — detection alone is insufficient; install (e.g., winget static build) and verify in `doctor`. |
| Pin one Python environment approach | **Accepted** — a pinned Python version and reproducible dependencies matter more than the uv-vs-venv choice. |
| Avoid synced live-state folders | **Accepted with scope** — applies to SQLite, browser profiles, and temporary/partial downloads; copying finished exports to a synced folder is not prohibited. |
| Routine database backups | **Accepted with bounds** — run after meaningful committed batches and before migrations, with bounded retention; not an unbounded backup after every tiny batch. |
| Subscription-lapse note | **Restated** — clarify that future subscriber retrieval may become inaccessible on lapse; existing manifest records are preserved and blocked retrieval is reported, not silently dropped. |
| "Personal use only" wording | **Accepted as wording only** — reasonable intended-use language, not a technical fix or blanket assurance about permissions. |
| Gate G full-corpus estimate | **Already present in plan** — make the required output (projected remaining-corpus processing time from measured throughput) explicit in the gate criteria. |

## 8. Record of rejected v1 elements (for the trail)

- The Firefox-vs-in-context either/or and the pre-login engine lock — replaced by the adapter hypothesis with three candidate mechanisms (§2).
- Numeric speed/throughput forecasts stated as near-facts — withdrawn; only documented hardware behavior may be stated in advance (§4).
- The literal "Stage 1 = A–G + K" boundary and any deferral of entity analysis — replaced by the three-milestone structure (§5).
- The implication that waves 1–2 should simply run serially with no parallel development — corrected; parallelism is real where files and fixtures are independent (§6).
- "Chrome/Edge ≥127" as a universal version rule for cookie-decryption failure — the operative variable is the actual browser/platform/encryption configuration (§2).
