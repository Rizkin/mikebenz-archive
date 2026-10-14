# A2 — Rumble Channel Harvest Report (metadata-only)

- **Date:** 2026-10-14
- **Engine:** Python stdlib (`urllib`) for listing + watch pages; yt-dlp **2025.09.26** (`D:\MikeBenz\.venv\Scripts\yt-dlp.exe`) for the caption/verification sample only.
- **Scope:** metadata only. No video downloaded, no login, no cookies supplied by us (Rumble sets its own anonymous cookies via a 307 bounce, handled transparently), no access-control bypass. All artifacts sanitized — analytics/beacon URLs (`e.rumble.com`, `send_back`, log URLs) parsed out and never stored.

## Channel verification — discrepancy flagged

- The assignment's candidate URL `https://rumble.com/c/MikeBenzCyber` returns **HTTP 404** (a generic Rumble 404 page). `/c/` is Rumble's *channel* namespace; MikeBenzCyber exists as a **user** surface.
- The correct listing surface is **`https://rumble.com/user/MikeBenzCyber`** (HTTP 200, page title `MikeBenzCyber`, verified badge, 31,125 followers at harvest time).
- Identity confirmation that this is Mike Benz's surface: (a) the handle matches the operator-confirmed X account `@MikeBenzCyber`; (b) the B-04 probe VOD (`https://rumble.com/v75sdjc-the-blob-is-going-crazy-over-this.html`, whose yt-dlp metadata reports `channel_url: rumble.com/user/MikeBenzCyber`) is present in this listing (page 1 of All/Videos); (c) every one of the 489 listing rows parsed across all tabs reports uploader `MikeBenzCyber` (`/user/MikeBenzCyber`) — no other-uploader content anywhere.

## Surfaces enumerated and stop conditions

| Tab | URL | Pages | Items (unique) | Stop condition |
|---|---|---|---|---|
| All | `/user/MikeBenzCyber` | 9 (8×25 + 19) | 219 | page 10 → HTTP 404 |
| Videos | `/user/MikeBenzCyber/videos` | 9 (8×25 + 9) | 209 | page 10 → HTTP 404 |
| Live (completed) | `/user/MikeBenzCyber/livestreams` | 1 (10 items) | 10 | page 2 → HTTP 404 |
| Shorts | `/user/MikeBenzCyber/shorts` | 1 genuine | 1 | pages ≥2 fall back to the main listing (25 non-short items identical to All p1 — artifact, discarded; page 3 identical to page 2 → stop) |
| Reposts | `/user/MikeBenzCyber/reposts` | 1 | 0 | empty listing |

Pagination checkpoints recorded after every page (page number, first/last item eids + URLs, item counts, HTTP status) in `archive/cache/rumble_harvest/checkpoint.json`; raw parsed items in `items.jsonl`. Both are append-based and resumable; overlap across pages is deduped by embed ID (`eid`).

## Reconciliation

- **All = Videos ∪ Live exactly: 219 = 209 + 10, disjoint.** Every item in All is accounted for in Videos or Live. **Excluded: 0** — no reposts, recommendations, or other-uploader items appeared in any listing (Reposts tab is empty).
- **One item sits outside All:** the channel's only short, `KS8JrBaQYeg` ("Artwork Is An Instrument Of Statecraft", `https://rumble.com/shorts/v593e17`), appears on the Shorts tab but not in All/Videos/Live. It is included in the CSV (`tab_found_in=shorts`), bringing the CSV to **220 rows**. This is an honest reconciliation gap: the All tab does not surface shorts.

## Per-item data

`rumble_coverage.csv` (220 rows): `rumble_id` = the ID yt-dlp's `RumbleEmbed` extractor reports (e.g. `v73lpj4`), harvested from each watch page's JSON-LD `embedUrl` and cross-validated against yt-dlp on 4 sampled items (4/4 match); `embed_id` = listing `eid` (e.g. `TBn_bTUNpdQ`); watch URL, title, upload date (ISO date), duration, `live_status` (`was_live` for the 10 Live-tab items — confirmed by yt-dlp on a sample; `not_live` otherwise), tab membership, view/like counts from the listing HTML, caption availability.

Upload-date range: **2023-06-09 → 2026-10-10** (2023: 52, 2024: 70, 2025: 87, 2026: 11). Total duration ≈ **113.2 hours**; total views ≈ 3.57 M.

## Caption availability (sample of 5, rest `untested`)

| Item | Era | Result |
|---|---|---|
| CATCHING UP (v7gneky) | 2026-10 | `en-auto` (auto-generated VTT) |
| The Blob Is Going CRAZY Over This (v75sdjc) | 2026-02 | `en-auto` |
| I Am Calling On Congress (v5e1mzf) | 2024-09 | none |
| Censorship Industry Decoded Ep. 1 (v2t4bha) | 2023-06 | none |
| Artwork Is An Instrument Of Statecraft (short) | — | untested — yt-dlp fell back to the `Generic` extractor on `/shorts/` URLs |

Pattern in the sample: recent (2026) uploads carry `en-auto` captions; older ones do not. 216 items marked `untested` (per-item `yt-dlp -J` deliberately not run).

## Method, pacing, errors

- **Method that worked:** plain HTTP GET of listing pages, parsing the embedded `<rum-videos-grid>` JSON (richer than HTML scraping: IDs, ISO timestamps, duration, counts, live flags). Playwright not needed.
- **`yt-dlp --flat-playlist -J` on the channel URL: tried, failed twice** (mid-pagination connection timeouts, exit 1, zero usable entries). Per the two-failed-approaches rule this approach was abandoned in favor of the embed-ID mapping below.
- **Extractor-ID mapping:** one paced GET per watch page (220 pages), JSON-LD `embedUrl` → extractor ID. 212/220 succeeded on first pass; 7 transient `WinError 10060` connection timeouts all succeeded on a paced retry; the short has no `embedUrl` (falls back to its permalink `v593e17`, matching what yt-dlp's Generic extractor reports).
- **Pacing:** sequential requests only, uniform random 2.5–4.5 s between requests (~250 listing + watch-page requests over ~27 min). No parallel requests.
- **403/challenge classes observed: none.** No login walls, no CAPTCHAs, no 403s. The only anomalies were the 7 transient TCP timeouts above and the `/c/` 404. Note: bare `curl` on watch pages hits a 307 cookie-bounce loop; any cookie-aware client (urllib + CookieJar, yt-dlp) handles it — recorded here so A4's downloader doesn't trip on it.

## Manifest DB

`archive/manifest.sqlite3` (schema v1): **220 `media` rows** (`platform='rumble'`, `status='discovered'`, `post_id=NULL`, `platform_media_id`=extractor ID, canonical watch URL, duration, caption availability where tested) and **1 `coverage_windows` row** (`2023-06-09 → 2026-10-10`, `posts_observed=220`, stop_reason: listing exhausted — all+videos paginated to HTTP 404 at page 10; live 1 page; shorts 1 item; reposts empty). Written under `WriterLock`; idempotent (`INSERT OR IGNORE` on the media UNIQUE key).

## Exhaustiveness disclaimer

No claim of exhaustive channel history. What is asserted: the five public listing tabs above were enumerated to their stop conditions on 2026-10-14, and All reconciles exactly against Videos + Live. Gaps: shorts are not surfaced by the All tab (only 1 short exists today, found via the Shorts tab); any items Rumble delists from listings (unlisted/private/removed) are invisible to this method; view/like counts are point-in-time.
