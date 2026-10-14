# B-04 — Metadata-Only Live Probes

- **Date:** 2026-10-14
- **Engine:** yt-dlp **2025.09.26** (`D:\MikeBenz\.venv\Scripts\yt-dlp.exe`) — version recorded in every probe below and embedded in each JSON's `_version` block.
- **Scope:** metadata only (`--skip-download --dump-single-json`). No media downloaded, no login, no cookies, no account access, no access-control bypass. All JSON sanitized (media/manifest URLs, headers, and any token/signature/auth-shaped fields stripped; canonical page URLs and token-free thumbnails kept — see `sanitize.py`).
- **Artifacts:** `tests/probes/{raw,sanitized}_{x,rumble,youtube}.json`, `err_*.txt`, `time_*.txt`, `sanitize.py`.

## Results table

| # | Probe | URL (canonical) | Engine + version | Command | Outcome | HTTP status | Error class | Wall time |
|---|-------|-----------------|------------------|---------|---------|-------------|-------------|-----------|
| 1 | X public native-video tweet | https://x.com/MikeBenzCyber/status/1868814882222883095 | yt-dlp 2025.09.26 (extractor `Twitter`) | `yt-dlp --skip-download --dump-single-json --no-warnings <url>` | **SUCCESS** — full metadata without login | 200 (implied by successful extraction; guest-token flow, no credentials supplied) | none | 5.83 s |
| 2 | Rumble VOD (MikeBenzCyber channel) | https://rumble.com/v75sdjc-the-blob-is-going-crazy-over-this.html | yt-dlp 2025.09.26 (extractor `RumbleEmbed`) | `yt-dlp --skip-download --dump-single-json --no-warnings <url>` | **SUCCESS** — full metadata without login; no 403 encountered | 200 | none | 5.87 s |
| 3a | YouTube (third-party) — default clients | https://www.youtube.com/watch?v=33vwRTrSmv8 | yt-dlp 2025.09.26 (extractor `youtube`) | `yt-dlp --skip-download --dump-single-json --no-warnings <url>` | **FAILED** (2 attempts, identical) | n/a (challenge page) | `ERROR: [youtube] 33vwRTrSmv8: The page needs to be reloaded.. The page needs to be reloaded.` (verbatim) | 2.75 s / 2.71 s |
| 3b | YouTube — `player_client=android` | same | yt-dlp 2025.09.26 | `yt-dlp --skip-download --dump-single-json --no-warnings --extractor-args "youtube:player_client=android" <url>` | **SUCCESS** — metadata without login (standard public player-API client selection; no cookies/auth) | 200 | none | 2.29 s |
| 4 | X subscriber URL shape check | https://x.com/MikeBenzCyber/status/2110035646404554850 | — | NOT PROBED (requires auth) | **DEFERRED to acceptance test** — URL shape recorded only | — | — | — |

## Probe 1 — X (Twitter)

- **Candidate located via:** public mirror check (fxtwitter API, read-only, no login) confirming the tweet contains native video; the probe itself hit `x.com` directly.
- **Tweet:** @MikeBenzCyber, 2024-12-17, "If USAID is a charity doing humanitarian work, why was it backing a private for-profit gas company in Ukraine called Burisma?" (native video, 59.2 s). A more recent candidate (status 1942792619731607664, 2025-07-09, also native video) was identified as backup but not needed.
- **Outcome:** success. yt-dlp's Twitter extractor worked **without login** via its anonymous guest-token flow — contrary to the expectation that X requires login for all public content. This may be IP/session dependent; treat as "worked today, not guaranteed".
- **Metadata available without download:** title, full description, uploader (`Mike Benz` / `MikeBenzCyber`), timestamp/upload_date (20241217), like/repost/comment counts, duration 59.233 s, 11 formats (4 progressive HTTPS MP4 568p→1920p with `filesize_approx` 4.5 MB–73.2 MB; 4 HLS video renditions 568p→1920p, avc1; 3 HLS audio-only 32/64/128 kbps), 5 thumbnails, **subtitles: `en` (VTT) present**, no automatic captions.

## Probe 2 — Rumble

- **Channel located via:** web search → `rumble.com/user/MikeBenzCyber` (verified channel page) and playlist `rumble.com/playlists/Ozg30kgLYDc` listing channel VODs.
- **VOD:** "The Blob Is Going CRAZY Over This", uploaded 2026-02-15, duration 1:11:41 (4301 s), `live_status: not_live`, `is_live: false`, `was_live: false` — confirmed completed VOD, not a live stream. 64,988 views at probe time.
- **Outcome:** success, no login, **no 403** (the known Rumble 403 failure class was not hit for metadata extraction).
- **Metadata available without download:** title, full description, channel + channel URL, timestamp, duration, view/like/dislike counts, 7 formats (HLS 360p→1080p video; dedicated audio-only AAC 192k with exact `filesize` 103,243,265 B; 180p timeline track), 2 thumbnails, **subtitles: `en-auto` (English auto-generated VTT) present**, no separate automatic_captions map.

## Probe 3 — YouTube (third-party)

- **Video:** "Mike Benz: How NGOs and the CIA Hijacked Ukraine" — Glenn Diesen channel, 2025-09-10, 66:36, 146,362 views.
- **Outcome:** default player clients were challenged twice with `The page needs to be reloaded.` (a bot/throttling challenge class, no HTTP error code surfaced). Re-running with `--extractor-args "youtube:player_client=android"` (a documented, public, unauthenticated API client — not a login or access-control bypass) succeeded.
- **Metadata available without download (android client):** title, channel (`Glenn Diesen`, channel ID UCZFCDIHTe9HGxtIuVDpBz7g), upload date, duration 3996 s, view count, 5 formats only (4 mhtml storyboards + one progressive 360p MP4, avc1+mp4a, `filesize_approx` ≈117.6 MB) — the android client exposes a reduced format set vs. web clients; no manual subtitles, **automatic captions available in ~190 languages including `en` and `en-orig`** (VTT/srv3/json3 variants).

## Probe 4 — Subscriber URL (shape check only)

- URL `https://x.com/MikeBenzCyber/status/2110035646404554850` — **not probed** (requires authentication). Recorded as **deferred to acceptance test**. URL shape is a standard X status permalink (`/{user}/status/{snowflake_id}`); nothing else asserted.

## Six-discovery-metric relevance — caption availability

| Item | Manual subtitles | Auto captions |
|------|------------------|---------------|
| X tweet 1868814882222883095 | `en` (VTT, HLS-delivered) | none |
| Rumble v75sdjc | `en-auto` (auto-generated English VTT, exposed as a subtitle track) | none separate |
| YouTube 33vwRTrSmv8 | none | ~190 langs incl. `en`, `en-orig` (VTT/srv3/json3) |

Caption tracks are discoverable metadata-only on all three platforms without login, so the caption-discovery metric is testable end-to-end on public items. Note X's `en` subtitle surfaced via the HLS manifest path; whether all X native videos carry captions needs a larger sample.

## Raw sanitized JSON

Sanitization removed: all media/manifest/fragment URLs, `http_headers`, and any key matching token/signature/auth/cookie/session patterns. Kept: canonical page URLs, token-free thumbnail URLs, format geometry/codecs/bitrates/filesize (approx) values. Full files: `sanitized_x.json`, `sanitized_rumble.json`, `sanitized_youtube.json` (YouTube embedded below in trimmed form — its `automatic_captions` covers ~190 languages; see file for the full track list).

### Probe 1 — X (`sanitized_x.json`)

```json
{
 "id": "1868792490632896512",
 "title": "Mike Benz - If USAID is a charity doing humanitarian work, why was it backing a p...",
 "description": "If USAID is a charity doing humanitarian work, why was it backing a private for-profit gas company in Ukraine called Burisma? https://t.co/wUgCZZhrtY",
 "uploader": "Mike Benz",
 "timestamp": 1734395163,
 "channel_id": "1599510806680535042",
 "uploader_id": "MikeBenzCyber",
 "uploader_url": "https://twitter.com/MikeBenzCyber",
 "like_count": 9511,
 "repost_count": 3688,
 "comment_count": 343,
 "age_limit": 0,
 "tags": [],
 "formats": [
  {"format_id": "hls-audio-32000-Audio", "format_note": "Audio, low", "ext": "mp4", "protocol": "m3u8_native", "vcodec": "none", "tbr": 32, "abr": 32, "resolution": "audio only"},
  {"format_id": "hls-audio-64000-Audio", "format_note": "Audio", "ext": "mp4", "protocol": "m3u8_native", "vcodec": "none", "tbr": 64, "abr": 64, "resolution": "audio only"},
  {"format_id": "hls-audio-128000-Audio", "format_note": "Audio, high", "ext": "mp4", "protocol": "m3u8_native", "vcodec": "none", "tbr": 128, "abr": 128, "resolution": "audio only"},
  {"format_id": "http-632", "tbr": 632, "width": 320, "height": 568, "protocol": "https", "ext": "mp4", "resolution": "320x568", "filesize_approx": 4679407},
  {"format_id": "hls-278", "tbr": 278.903, "ext": "mp4", "protocol": "m3u8_native", "width": 320, "height": 568, "vcodec": "avc1.4D401E", "acodec": "none", "resolution": "320x568"},
  {"format_id": "http-950", "tbr": 950, "width": 480, "height": 852, "protocol": "https", "ext": "mp4", "resolution": "480x852", "filesize_approx": 7033918},
  {"format_id": "hls-487", "tbr": 487.202, "ext": "mp4", "protocol": "m3u8_native", "width": 480, "height": 852, "vcodec": "avc1.4D401F", "acodec": "none", "resolution": "480x852"},
  {"format_id": "http-2176", "tbr": 2176, "width": 720, "height": 1280, "protocol": "https", "ext": "mp4", "resolution": "720x1280", "filesize_approx": 16111375},
  {"format_id": "hls-920", "tbr": 920.042, "ext": "mp4", "protocol": "m3u8_native", "width": 720, "height": 1280, "vcodec": "avc1.64001F", "acodec": "none", "resolution": "720x1280"},
  {"format_id": "http-10368", "tbr": 10368, "width": 1080, "height": 1920, "protocol": "https", "ext": "mp4", "resolution": "1080x1920", "filesize_approx": 76765968},
  {"format_id": "hls-1839", "tbr": 1839.395, "ext": "mp4", "protocol": "m3u8_native", "width": 1080, "height": 1920, "vcodec": "avc1.640032", "acodec": "none", "resolution": "1080x1920"}
 ],
 "subtitles": {"en": [{"ext": "vtt", "protocol": "m3u8_native"}]},
 "thumbnails": [
  {"id": "thumb", "resolution": "150x150"},
  {"id": "small", "resolution": "432x680"},
  {"id": "medium", "resolution": "763x1200"},
  {"id": "large", "resolution": "1170x1841"},
  {"id": "orig", "resolution": "1170x1841"}
 ],
 "duration": 59.233,
 "display_id": "1868814882222883095",
 "webpage_url": "https://x.com/MikeBenzCyber/status/1868814882222883095",
 "extractor": "twitter",
 "extractor_key": "Twitter",
 "thumbnail": "https://pbs.twimg.com/media/Ge9cKxyWoAEyTme.jpg?name=orig",
 "upload_date": "20241217",
 "_version": {"version": "2025.09.26", "repository": "yt-dlp/yt-dlp"}
}
```

(Full field set, including `requested_formats`, in `sanitized_x.json`.)

### Probe 2 — Rumble (`sanitized_rumble.json`)

```json
{
 "id": "v73lpj4",
 "title": "The Blob Is Going CRAZY Over This",
 "description": "This new move by Sarah Rogers is causing The Blob to have its most insane meltdown of the year. Here I cover a potential new initiative by the US State Department's Public Diplomacy branch to begin funding charities and think tanks in Europe that promote free speech online and digital freedom, and the utterly empty arguments being made in response by the EU, Brussels & Shadow Diplomacy elements of our own NGOplex and CIA.",
 "formats": [
  {"format_id": "audio-192p", "acodec": "aac", "vcodec": "none", "tbr": 192, "filesize": 103243265, "protocol": "https", "ext": "aac", "resolution": "audio only"},
  {"format_id": "timeline-180p", "format_note": "Timeline", "tbr": 11, "filesize": 6441803, "width": 320, "height": 180, "protocol": "https", "ext": "mp4", "resolution": "320x180"},
  {"format_id": "hls-222", "tbr": 222.0, "ext": "mp4", "protocol": "m3u8_native", "width": 640, "height": 360, "resolution": "640x360"},
  {"format_id": "hls-680", "tbr": 680.0, "ext": "mp4", "protocol": "m3u8_native", "width": 640, "height": 360, "resolution": "640x360"},
  {"format_id": "hls-1059", "tbr": 1059.0, "ext": "mp4", "protocol": "m3u8_native", "width": 854, "height": 480, "resolution": "854x480"},
  {"format_id": "hls-2145", "tbr": 2145.0, "ext": "mp4", "protocol": "m3u8_native", "width": 1280, "height": 720, "resolution": "1280x720"},
  {"format_id": "hls-4118", "tbr": 4118.0, "ext": "mp4", "protocol": "m3u8_native", "width": 1920, "height": 1080, "resolution": "1920x1080"}
 ],
 "subtitles": {"en-auto": [{"name": "English (auto)", "ext": "vtt"}]},
 "thumbnails": [{"id": "0", "resolution": "720x1280"}, {"id": "1", "resolution": "1280x720"}],
 "timestamp": 1771163355,
 "channel": "MikeBenzCyber",
 "channel_url": "https://rumble.com/user/MikeBenzCyber",
 "duration": 4301,
 "duration_string": "1:11:41",
 "uploader": "MikeBenzCyber",
 "live_status": "not_live",
 "is_live": false,
 "was_live": false,
 "webpage_url": "https://rumble.com/v75sdjc-the-blob-is-going-crazy-over-this.html",
 "extractor": "RumbleEmbed",
 "view_count": 64988,
 "like_count": 627,
 "dislike_count": 4,
 "upload_date": "20260215",
 "_version": {"version": "2025.09.26", "repository": "yt-dlp/yt-dlp"}
}
```

### Probe 3 — YouTube (trimmed; full track list in `sanitized_youtube.json`)

```json
{
 "id": "33vwRTrSmv8",
 "title": "Mike Benz: How NGOs and the CIA Hijacked Ukraine",
 "channel": "Glenn Diesen",
 "channel_id": "UCZFCDIHTe9HGxtIuVDpBz7g",
 "channel_url": "https://www.youtube.com/@GDiesen1",
 "duration": 3996,
 "upload_date": "20250910",
 "view_count": 146362,
 "webpage_url": "https://www.youtube.com/watch?v=33vwRTrSmv8",
 "extractor": "youtube",
 "formats": [
  {"format_id": "sb3", "ext": "mhtml", "vcodec": "none", "acodec": "none", "format_note": "storyboard"},
  {"format_id": "sb2", "ext": "mhtml", "vcodec": "none", "acodec": "none", "format_note": "storyboard"},
  {"format_id": "sb1", "ext": "mhtml", "vcodec": "none", "acodec": "none", "format_note": "storyboard"},
  {"format_id": "sb0", "ext": "mhtml", "vcodec": "none", "acodec": "none", "format_note": "storyboard"},
  {"format_id": "18", "ext": "mp4", "width": 640, "height": 360, "vcodec": "avc1.42001E", "acodec": "mp4a.40.2", "tbr": 246.893, "filesize_approx": 123319195, "resolution": "640x360"}
 ],
 "subtitles": {},
 "automatic_captions": {"en": ["json3", "srv1", "srv2", "srv3", "ttml", "vtt"], "en-orig": ["json3", "srv1", "srv2", "srv3", "ttml", "vtt"], "...": "~190 languages total, see sanitized_youtube.json"},
 "live_status": "not_live",
 "_version": {"version": "2025.09.26", "repository": "yt-dlp/yt-dlp"}
}
```

## Notes / blockers

- **X worked without login** today via yt-dlp's anonymous guest flow; historically this is volatile (rate limits, IP reputation). Do not bake "X always works unauthenticated" into the design — keep the login-required error class as an expected possibility.
- **YouTube default clients challenged** (`The page needs to be reloaded.`); `player_client=android` succeeded. This indicates bot-detection pressure from this egress IP on the web clients; the android client workaround needs no credentials but yields a reduced format set.
- **Rumble** was fully cooperative for metadata; the known 403 class was not observed.
- Candidate discovery required no login: fxtwitter's public read-only API was used only to *confirm* a candidate tweet contains native video; Rumble channel/playlist HTML was fetched anonymously.
