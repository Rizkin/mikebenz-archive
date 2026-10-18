# A1 — X listing-first harvest report (@MikeBenzCyber)

- **Date:** 2026-10-14 (run 20:37–21:14 local / 15:07–15:43 UTC)
- **Session:** operator's real Chrome via CDP `http://127.0.0.1:9222`, existing context, one new tab; subscriber session active throughout.
- **Method:** listing-first scroll harvest of Posts / Replies (author-owned only) / Media tabs. DOM batch extracted **before** each scroll (virtualized-list safe), continuous dedupe by post ID, random 3–8 s pacing, sequential requests only. **No media downloaded. No detail pages opened. No access-control bypass.**
- **Scripts:** `scripts/x_harvest.py` (collector), `scripts/x_harvest_ingest.py` (manifest ingest). Checkpoint: `tests/harvest/x_checkpoint.json`; raw run data: `tests/harvest/x_harvest_data_pass<N>.json`.
- **Deliverable CSV:** `x_coverage.csv` — 1,152 rows (one per unique author-owned post).

## Counts per tab (unique posts first-seen on that tab)

| Tab | Unique posts | With video | Subscriber-locked | Window scrolled (non-pinned bounds) | Stop reason |
|---|---|---|---|---|---|
| Posts | 783 | 273 | 256 | 2026-10-13 → 2026-02-10 (+ pinned post 2024-09-24) | `time_budget_tab` (18 min) |
| Replies | 250 | 9 | 61 | 2026-10-13 → 2026-05-02 | `time_budget_tab` (9 min) |
| Media | 119 | 119 | 14 | 2026-02-09 → 2025-11-15 (unique-to-tab items; Oct 2026 items were dupes of Posts) | `time_budget_tab` (9 min) |
| **Total** | **1,152** | **401** | **331** | — | global: `budget_exhausted` |

Tab-level observations (including cross-tab repeats): Posts 783, Replies 408, Media 325 = 1,516 listing observations; 1,152 unique after cross-tab dedupe.

## Four counts from the manifest DB (`archive/manifest.sqlite3`)

| Count | Value |
|---|---|
| `posts` rows, platform='x' | 1,152 |
| `posts` with `is_subscriber=1` | 331 |
| `media` rows, platform='x', status='discovered' | 402 |
| `coverage_windows` rows, platform='x' (this run) | 3 |

Media rows: 401 from this harvest (one per video post, `attachment_index=0`, `media_type='video'`, `platform_media_id`=post ID surrogate) + 1 pre-existing acceptance-test row for the seed post. **Known overlap for A3:** the acceptance-test row carries the true X media entity ID (`2110035086045216768`) for seed post `2110035646404554850`, while the harvest row uses the post ID as surrogate — same underlying video, not merged here (dedup is A3's call, never on title alone).

## Six discovery metrics (this-session measurements, not projections)

| Metric | Value | Basis |
|---|---|---|
| Posts/hour | **1,914** | 1,152 unique posts / 36.1 min scroll |
| In-scope videos/hour | **666** | 401 video posts / 36.1 min |
| Detail-page visits per useful video | **0** | 0 detail visits / 401 video posts (listing metadata sufficient) |
| Duplicate yield (across tabs) | **24.0%** | 364 cross-tab duplicates / 1,516 tab observations |
| Challenge rate | **0** | 0 challenges / 36.1 min (no rate limit, captcha, login wall, or error-detail) |
| Operator time | **0 min** | no operator intervention requested |

## Coverage windows (also in `coverage_windows` table)

| Tab | window_start | window_end | posts_observed | stop_reason |
|---|---|---|---|---|
| posts | 2024-09-24T05:22:48Z (pinned) | 2026-10-13T15:51:15Z | 783 | time_budget_tab |
| replies | 2026-05-01T21:48:01Z | 2026-10-13T15:51:15Z | 408 | time_budget_tab |
| media | 2025-11-15T02:48:48Z | 2026-10-13T15:48:43Z | 325 | time_budget_tab |

Note: the Posts `window_start` is the pinned post's date; the contiguous scroll-depth bound is 2026-02-10 (oldest non-pinned post observed).

## Challenge events

**None.** Challenge detection (captcha iframe, rate-limit text, login wall, error-detail) ran after every scroll batch; zero hits. Session remained logged in for the entire run.

## Honest coverage statement — what was enumerated vs. what may remain

- **Enumerated:** all author-owned posts visible in the scrolled windows: Posts back to **2026-02-10**, Replies back to **2026-05-02**, Media back to **2025-11-15** (plus the pinned 2024-09-24 post). 1,152 unique posts; 401 carrying native video; 331 marked subscriber-locked via the listing "Subscribers" pill.
- **NOT enumerated (may remain):** all posts older than the per-tab lower bounds — i.e. anything before Feb 2026 on Posts, May 2026 on Replies, Nov 2025 on Media. The account predates these windows (pinned post is from Sep 2024), so older content definitely exists. All three tab passes stopped on the per-tab time budget, not on end-of-list. **This harvest is not exhaustive and makes no completeness claim.**
- **Replies scope:** author-owned only. Non-author articles encountered (720: context posts, reposts of others, recommendations/ads) were skipped by design.
- **Reposts:** zero author-owned reposts observed in the windows; reposts of others' content were filtered as non-author items.

## Data-quality caveats

- `attachment_count` in the CSV counts `videoPlayer` + `tweetPhoto` containers. X renders the video player **inside** a tweetPhoto container, so video posts typically read one higher than the true media count (e.g. the verified seed video post reads 2). Consequently 400 of 401 video-post media rows carry `failure_reason='attachments_uncertain'` and exactly one media row each; true attachment counts need detail-page or extractor confirmation at download time.
- `parent_post_id` is empty throughout: parent linkage is not exposed in listing rows (only a "Replying to @user" line). Resolving parents needs detail visits — deferred; 37 posts are flagged `is_reply=1`.
- `is_pinned`: 1 post (detected via leading "Pinned" line in the article).
- `posted_at` present for 100% of rows.
- `subscriber_locked` relies on the "Subscribers" pill visible to the subscribed operator session; non-subscriber sessions would see lock placeholders instead.

## Resume instructions

Checkpoint `tests/harvest/x_checkpoint.json` shows `status: run_complete`, `stop_reason: budget_exhausted`. To extend coverage, re-run `scripts/x_harvest.py` with larger tab budgets (older windows only — dedupe by post ID makes re-runs safe; ingest is `INSERT OR IGNORE`-idempotent).
