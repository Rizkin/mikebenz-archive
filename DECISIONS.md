# DECISIONS.md

Numbered, dated, newest last. Format: ID | date | decision | reason | reversibility.

| ID | Date | Decision | Reason | Reversibility |
|---|---|---|---|---|
| D-001 | 2026-10-14 | GPU benchmark plan targets CC 8.6 (RTX 3050 Laptop detected), not the plan's CC 6.1 (GTX 1060) assumption | Live detection contradicts plan hardware assumption; prompts' "test int8/float32 first" rule is Pascal-specific | Reversible — re-detect if hardware changes; benchmarks still measured-only |
| D-002 | 2026-10-14 | No ffmpeg install; existing gyan.dev 9.0.1 essentials build adopted | Patch "install ffmpeg in Phase A" is satisfied by detection — build already present and verified | Reversible — winget install remains available |
| D-003 | 2026-10-14 | Python env approach: `uv` with pinned Python 3.13 + lockfile | Patch "pin one Python environment approach"; uv already installed; reproducible deps | Low cost to switch to venv+pip before Phase B |
| D-004 | 2026-10-14 | No download engine locked before Phase B auth-handoff tests pass | Amendment A: adapter with three candidate mechanisms (Playwright context cookies → local-only jar for yt-dlp; cookies-from-browser persistent profile; Playwright in-context fetch) | Locked only after subscriber acceptance test |
| D-005 | 2026-10-14 | Live state (SQLite DB, browser profiles, partial downloads) stays out of synced folders; only finished exports may be copied to synced locations | Accepted patch: synced-folder corruption risk for live state | Reversible per-path |
| D-006 | 2026-10-14 | DB backups after meaningful committed batches and before migrations, bounded retention | Accepted patch with bounds; avoids unbounded backup churn | Reversible |
| D-007 | 2026-10-14 | Subscriber-lapse handling: blocked future retrieval is reported, existing manifest records preserved, nothing silently dropped | Accepted restatement of subscription-lapse patch | Policy, reversible |
