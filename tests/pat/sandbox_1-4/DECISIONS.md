# DECISIONS — Mike Benz Archive

| Date | Decision | Basis |
|---|---|---|
| 2026-10-14 | Manifest-first, SQLite single-writer, per-stage states | Plan; v2 §1 |
| 2026-10-14 | Auth adapter, mechanisms in order (a) context cookies→local-only jar (b) cookies-from-browser persistent profile (c) in-context fetch; lock nothing before 4 acceptance checks pass | v2 §2 |
| 2026-10-14 | Listing-first discovery; six metrics (posts/hr, videos/hr, detail visits/useful video, dup yield, challenge rate, operator time) | v2 §3 |
| 2026-10-14 | Measured numbers only; experiments state hypothesis/metric/budget/kill condition; two failures → stop and report | Prompt rule 5; v2 §4 |
| 2026-10-14 | Milestones M1 archive → M2 analysis (committed) → M3 optional | v2 §5 |
| 2026-10-14 | Lead + ≤2 specialists, independent files, fixtures only; browser & GPU serialized | v2 §6 |
| 2026-10-14 | Rumble 403 treated as known failure class, not bypassed; challenges = operator boundaries | Prompt rules 2/4; Phase B |
