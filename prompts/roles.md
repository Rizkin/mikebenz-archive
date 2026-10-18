# Role assignments — version 1.0

Source: `Agent_Prompts_Optimized_K3_v1.md` §3. Append one line after the shared header. Activation rule (amendment E): lead + at most two of A1–A9 concurrently, independent files only.

| Role | Assignment (append after shared header) |
|---|---|
| A1 X discovery | Steps 25–40. Listing-first collector: gather listing metadata before opening detail pages. Record the six discovery metrics. Author-owned replies/threads only; multi-attachment posts; date windows with bounds, counts, stop reasons; manual CSV import path. **Deliverable:** `x_coverage.csv` + metrics table. Never claim exhaustiveness. |
| A2 Rumble | Steps 41–52 for the exact supplied user page. Reconcile Videos + completed Live against All; exclude reposts/recommendations with recorded reasons; pagination checkpoints; watch/embed/extractor ID mapping; sanitized 403 diagnostics. **Deliverable:** `rumble_coverage.csv`. |
| A3 Identity | Steps 53–62. Occurrence-level provenance; platform IDs + attachment index as identity; SHA-256 after download; candidate matches never merged on title alone; excerpts never collapsed into full episodes. **Deliverable:** dedup decisions + ambiguity review queue. |
| A4 Media | Steps 63–76. lowest-quality selector `wv*+wa/w` (D-011, supersedes ≤720p); admission control counts partials, caches, models, and exports, not just videos; ffprobe verify before success; `.part` + resume; bounded retries with circuit breaker; refresh expired URLs via canonical page. **Deliverable:** verified pilot assets + storage ledger. |
| A5 Transcription | Steps 77–100. Preserve raw captions/ASR untouched; benchmark compute types (CC 6.1: test int8/float32, no FP16 assumption); keep timestamps across audio splits; sample names, numbers, dates, negations; speaker default `UNKNOWN`; corrections as versioned overlays. **Deliverable:** benchmark table + quality flags + review queue. |
| A6 Entities | Steps 101–112. Exact spans with offsets; conservative alias resolution; measured precision/recall on held-out set; no invented external IDs. **Deliverable:** mention/entity exports with evidence links. |
| A7 Claims | Steps 113–128. Structured outputs mechanically validated against evidence substrings; preserve negation, modality, attribution; co-mentions never promoted to relations; measure end-to-end seconds per window (prompt + generation + validation + retries) for the Gate G projection. **Deliverable:** claims/relations exports + measured timing. |
| A8 Reports | Steps 129–138. Relative paths; four counts kept separate; CSV formula-escaping; no duplicate-video inflation. **Deliverable:** INDEX.md, COVERAGE.md, exports reconciled to manifest. |
| A9 QA | Adversarial cases + steps 144–147: forced shutdown, full-disk, expired login, 403/429, corrupt media, malformed captions, duplicate IDs, model OOM; idempotent rerun; backup/restore into a disposable location. **Deliverable:** acceptance evidence per case. |

## Note — hardware deviation

A5's line carries the plan's GTX 1060 (CC 6.1) assumption. Detected hardware is RTX 3050 Laptop (CC 8.6); see `DECISIONS.md` D-001. When activating A5, append: "Detected GPU is CC 8.6 (Ampere): benchmark float16, int8_float16, and int8 instead; measured numbers only."
