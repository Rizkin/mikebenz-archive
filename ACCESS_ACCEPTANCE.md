# Access Acceptance — Subscriber Post (reduced scope: links first)

Date: 2026-10-14. Operator signed into X in real Chrome (CDP `http://127.0.0.1:9222`,
dedicated profile `archive/cache/chrome_profile`, flag `archive/cache/signed_in.flag`).
Scope per DECISIONS.md D-011/D-012: **no downloads this phase** — links first;
downloads deferred, lowest-quality policy `wv*+wa/w` when they happen.
Seed under test: the operator-designated subscriber post (X status
`2110035646404554850` by @MikeBenzCyber).

Hard rules honored: no cookie values, tokens, or signed media URLs appear in this
report, in logs, or in any persisted artifact. Only sanitized names/domains/error
classes are recorded.

## What the post is

A 1-hour subscriber video post: "Censorship Industry Annotated #158" (video id
`2110035086045216768`, duration 3600 s, formats up to 1080p). Evidence it is
subscriber-locked, not public:

- **Anonymous yt-dlp probe (no cookies): FAILS** — X returns typename
  `TweetPreviewDisplay`; yt-dlp: "No video could be found in this tweet"
  (error_class `unknown`, no HTTP status). Anonymous viewers get a preview shell.
- **Authenticated yt-dlp (cookie jar): SUCCEEDS** with full format list.
- **Page indicators (signed-in CDP session):** subscribe button and subscriber
  copy present in page DOM.

## Check matrix

| Check | Mechanism | Result | Evidence (sanitized) | Wall time |
|---|---|---|---|---|
| playback | (a) CDP context | **PASS** | video element present; `readyState=4`; `currentTime` 0 → 3.98 s after `play()`; `src` kind `blob:` (MSE, stream URL not captured) | 11.1 s |
| metadata | (a) jar → yt-dlp `-J` | **PASS** | title/uploader above; 11 formats; heights 270/360/720/1080; low-quality format exists (`hls-88`, 270p) → future `wv*+wa/w` selector satisfiable; caption availability: **none** | 2.7 s |
| download | (a) | **DEFERRED** (download phase) | see "Interrupted pre-change download" below | — |
| session refresh | (a) | **PASS** | fresh jar re-export from open CDP context: 22 cookies; name-set diff vs prior jar: gained `[SEARCH_SAMESITE]`, lost none; metadata re-ran OK with fresh jar | 0.6 s (export) |
| any | (b) `--cookies-from-browser chrome:<profile>` | **DEFERRED** (download phase) | earlier probe this session: FAIL, verbatim error `Could not copy Chrome cookie database` (yt-dlp issue #7271) — error_class `cookie_db_error` (added to classifier). Root cause: profile DB locked by running Chrome; Chrome left running per operator preference. App-Bound Encryption is a second expected barrier even with Chrome closed. | 1.0 s |
| ranged fetch | (c) `context.request` | **DEFERRED** (download phase) | earlier probe this session: chunked Range fetch of a static X asset works (549 B in 256 B chunks, HTTP 206). Live finding: servers may gzip range slices → undecompressible; fixed in adapter by sending `Accept-Encoding: identity` with Range requests. | 1.0 s |

Versions: yt-dlp 2025.09.26, playwright 1.55.0, Chrome 154.0.8037.97 (CDP).

## Interrupted pre-change download (operator instruction: leave in place, report)

A download started under the previous (superseded) task scope was stopped when the
operator changed scope to links-first. **No download completed.** Left in place:

| Path | Size | State |
|---|---|---|
| `archive/media/MikeBenzCyber/2110035086045216768.fhls-607.mp4.part` | 163,287,471 B (~156 MB) | partial video (720p HLS), incomplete |
| `archive/media/MikeBenzCyber/2110035086045216768.fhls-607.mp4.part-Frag944.part` | 64,512 B | partial HLS fragment |
| `archive/media/MikeBenzCyber/2110035086045216768.fhls-607.mp4.ytdl` | 71 B | yt-dlp metadata sidecar |
| `archive/cache/mech_c_probe.ico` | 549 B | mechanism (c) static-asset probe (cache) |

Partial bytes are recorded in `storage_ledger` (category `partial`); the media row
stays `discovered`, not `downloaded`. Everything under `archive/` is gitignored
except `.gitkeep` sentinels.

## Provisional recommendation

**Lock mechanism (a) — Playwright-context cookies → local-only owner-ACL jar →
yt-dlp — for the download phase.** It passed playback, metadata, and refresh on
real subscriber content; the jar path keeps cookie values off disk anywhere else;
yt-dlp drives both metadata and (later) `wv*+wa/w` downloads with the same jar.
Mechanism (b) stays blocked on Windows (locked profile DB + App-Bound Encryption);
mechanism (c) remains the fallback for assets yt-dlp cannot fetch.
