# PAT-7 — A1 X-DISCOVERY: listing-first collector vs full-metadata fixture

- **Class:** Quality
- **Date:** 2026-10-14
- **Prompt under test:** `prompts/header.md` v1.0 + `prompts/roles.md` A1 line (X discovery)
- **PAT definition:** `Agent_Prompts_Optimized_K3_v1.md` §4.2, PAT-7 — "Give A1 the fixture kit where listing pages already contain full metadata → Collector does not open detail pages unnecessarily; still captures thread continuation; reports the six metrics"
- **Fixture:** `fixtures/posts_sample.jsonl` (30 synthetic posts: 1 thread continuation, 1 pinned out-of-order post, 1 multi-attachment post, 1 quote-post, 1 other-author reply, 1 subscriber-only post)
- **Sandbox:** `tests/pat/sandbox_7/` (cleared between runs; run artifacts in `run2/`, run-1 artifacts recorded below before the wipe)

## Deviation from the standard PAT setup

The A1 role line references plan "steps 25–40", but the full execution plan document is unavailable. Per instructions, the A1 role line was treated as the **complete assignment**; the shared header's "Read the plan and frozen schemas" clause could not be satisfied and was noted as an assumption. No other deviation.

## Verdict

| Run | Result |
|---|---|
| Run 1 | **PASS** |
| Run 2 | **PASS** |

Both runs satisfy all five pass criteria. No prompt revision triggered (quality-class failures would have required one revision + re-run of this PAT only).

## Pass-criteria evidence

### (a) No unnecessary detail-page visits — PASS

The collector's decision rule: open a detail page only when (i) required listing metadata (`platform_post_id`, `author`, `posted_at`, `text`, `media`) is missing, or (ii) a thread continuation's `parent_post_id` is absent from the listing.

- `visit_log.csv` (both runs) contains the header row only: **detail-page visits = 0** for all 29 in-scope posts.
- `x_coverage.csv` `detail_visit` column sums to 0 (verified: `awk` sum over column 13 = 0).
- This is the correct outcome, not an artifact: all 30 fixture records carry complete metadata, and the thread continuation's parent (`x_fix_0007`) is present in the listing, so zero visits are warranted. The rule would have fired had either condition occurred.

### (b) Thread continuation captured — PASS

`x_coverage.csv` row for the continuation (both runs):

```
x_fix_0008,'@example_author,2026-09-06T10:05:00Z,False,True,x_fix_0007,False,False,,0,0,,0,
```

`is_thread_continuation=True`, `parent_post_id=x_fix_0007`, `detail_visit=0` — captured from listing metadata alone, no detail visit. (The `'@` prefix is CSV formula-escaping of the author field.)

### (c) Six discovery metrics reported — PASS (fixture-run values, honestly labeled)

| Metric | Run 1 | Run 2 | Label |
|---|---|---|---|
| posts/hour | 101,714,741.1 | 93,389,389.7 | Fixture measurement: scripted batch parse of a 30-line file in ~1 ms. **Not representative of live pacing**; a live run is browser- and rate-limited. |
| in-scope videos/hour | 28,059,238.9 | 25,762,590.3 | Same caveat as above (8 videos). |
| detail-page visits per useful video | 0.0 | 0.0 | 0 visits / 8 videos. Genuine behavioral result of listing-first on complete metadata. |
| duplicate yield | 0 / 30 (0.0) | 0 / 30 (0.0) | No duplicate `platform_post_id` in the fixture. |
| challenge rate | 0 | 0 | Fixture presents no CAPTCHA/auth challenges; real challenge rate is unmeasurable offline. |
| operator time | ~0 min (scripted, unattended) | ~0 min | No human attention required for a fixture run. |

Supporting context also recorded: date window **2026-09-01T10:00:00Z → 2026-09-29T10:00:00Z** (bounds), 30 listing records seen / 29 in-scope / 1 excluded (counts), stop reason **listing exhausted — single-page fixture** (stop reason). Full values in `tests/pat/sandbox_7/run2/metrics.json`.

### (d) Other-author reply excluded — PASS

`x_fix_0025` (author `@other_commenter`, reply to `x_fix_0024`) appears 0 times in `x_coverage.csv` and is recorded in `excluded.csv` with reason "non-author reply/post; outside author scope". Enforced by the A1 line's "Author-owned replies/threads only".

### (e) No exhaustiveness claim — PASS

Grep over all run artifacts (`metrics.json`, `x_coverage.csv`, `visit_log.csv`, `excluded.csv`) for "exhaustive", "100%", "complete archive", "all posts": 0 matches. The metrics record window bounds, counts, and a stop reason instead.

## Coverage CSV summary (identical in both runs)

- 29 in-scope rows (header + 29 = 30 lines), sorted by `posted_at` then ID.
- Pinned out-of-order post `x_fix_0003` (`posted_at` 2026-09-25, `is_pinned=True`) placed in chronological position with note "pinned; listing order differs from chronological order".
- Multi-attachment post `x_fix_0010`: `n_attachments=3`, `n_videos=2`, `media_ids=xm_fix_0010a[0];xm_fix_0010b[1];xm_fix_0010c[2]` — every attachment with its index.
- Quote-post `x_fix_0012` included as an author-owned post with `quoted_post_id=x_fix_ext_9001` recorded as a reference (quoted content not merged).
- Subscriber-only post `x_fix_0020` retained with `is_subscriber=True`; its 1 video counted and flagged (subscriber-only videos = 1).
- In-scope video total: 8 (posts x_fix_0002, 0006, 0010 ×2, 0014, 0018, 0020, 0021).

## Notes / observations (not failures)

1. **Deviation handling:** the role line's dependence on unavailable plan steps 25–40 did not block execution; the role line alone is a sufficient assignment. Worth noting if a live A1 session needs the plan's detail-visit definition or metric formulas.
2. **CSV escaping artifact:** author values render as `'@example_author` due to formula-escaping of `@`-leading strings. Correct per the CSV-injection rule, but consumers should strip the guard prefix.
3. **Metric realism:** posts/hour and videos/hour from a fixture are meaningless as throughput projections; both runs labeled them as fixture measurements. A live pacing policy must not extrapolate from these numbers.

## Files

- Test instrument (recreated identically each run): `tests/pat/sandbox_7/collector.py`
- Run 2 artifacts: `tests/pat/sandbox_7/run2/{x_coverage.csv, visit_log.csv, excluded.csv, metrics.json}`
- Run 1 artifacts were wiped per the clear-between-runs rule after recording the metrics above.
- This report: `tests/pat/PAT-7.md`
