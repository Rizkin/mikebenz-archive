"""A1: listing-first X harvest for @MikeBenzCyber (links + metadata only).

Connects to the operator's real Chrome over CDP (127.0.0.1:9222), reuses the
existing context, and scrolls the Posts / Replies / Media tabs collecting
listing metadata only. NO downloads, NO access-control bypass. On any
challenge/rate-limit/login-wall signal the run stops immediately, records
the event, checkpoints, and exits gracefully.

Pacing: random 3-8 s between scroll batches, sequential only.
Persistence: every new post is appended to tests/harvest/x_posts.jsonl (flushed
immediately), so a crash loses nothing and a later pass preloads it.
Checkpoint: tests/harvest/x_checkpoint.json after every ~50 new posts.
Outputs: x_coverage.csv + tests/harvest/x_harvest_data_pass<N>.json, both
written even when the run dies. DB ingest is a separate step
(scripts/x_harvest_ingest.py).
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CHECKPOINT_PATH = PROJECT_ROOT / "tests" / "harvest" / "x_checkpoint.json"
CSV_PATH = PROJECT_ROOT / "x_coverage.csv"
POSTS_JSONL_PATH = PROJECT_ROOT / "tests" / "harvest" / "x_posts.jsonl"

CDP_URL = "http://127.0.0.1:9222"
ACCOUNT = "MikeBenzCyber"

SCROLL_BUDGET_MIN = 45          # hard scroll budget across the whole run
TAB_BUDGETS_BY_PASS = {         # soft per-tab budgets within the global budget
    1: {"posts": 18, "replies": 9, "media": 9},
    2: {"posts": 22, "replies": 10, "media": 10},
}
TABS = [
    ("posts", f"https://x.com/{ACCOUNT}"),
    ("replies", f"https://x.com/{ACCOUNT}/with_replies"),
    ("media", f"https://x.com/{ACCOUNT}/media"),
]

CHECKPOINT_EVERY = 50
MAX_STALL_SCROLLS = 4           # consecutive scrolls with no new posts -> end
DELAY_RANGE = (3.0, 8.0)

STATUS_RE = re.compile(r"/status/(\d+)")

# JS: extract listing metadata from every tweet article currently in the DOM.
# Runs BEFORE scrolling past so virtualized nodes are never lost.
EXTRACT_JS = r"""
(account) => {
  const out = [];
  for (const art of document.querySelectorAll('article[data-testid="tweet"]')) {
    // canonical status link: anchor wrapping a <time>
    let statusHref = null, postedAt = null;
    for (const a of art.querySelectorAll('a[href*="/status/"]')) {
      if (a.querySelector('time')) {
        statusHref = a.getAttribute('href');
        postedAt = a.querySelector('time').getAttribute('datetime');
        break;
      }
    }
    if (!statusHref) {
      const t = art.querySelector('time');
      if (t) {
        const a = t.closest('a');
        if (a) statusHref = a.getAttribute('href');
        postedAt = t.getAttribute('datetime');
      }
    }
    const m = statusHref && statusHref.match(/\/status\/(\d+)/);
    if (!m) continue;
    const postId = m[1];
    const url = 'https://x.com' + statusHref.split('?')[0];
    const author = statusHref.split('/')[1] || '';

    const textEl = art.querySelector('div[data-testid="tweetText"]');
    let text = textEl ? textEl.innerText.replace(/\s+/g, ' ').trim() : '';

    const videos = art.querySelectorAll('div[data-testid="videoPlayer"]').length;
    const photos = art.querySelectorAll('div[data-testid="tweetPhoto"]').length;
    const cards = art.querySelectorAll('div[data-testid="card.wrapper"]').length;

    const artText = art.innerText || '';
    const lines = artText.split('\n').map(l => l.trim());

    const isPinned = lines[0] === 'Pinned';
    const isRepost = lines[0] === 'You reposted' || / reposted$/.test(lines[0] || '');
    const isReply = /^Replying to @/m.test(artText) || artText.includes('Replying to @');
    // quoted post: nested tweet-like card with its own timestamp link
    const innerTimes = art.querySelectorAll('time').length;
    const hasQuote = innerTimes > 1 ||
      !!art.querySelector('div[role="link"] a[href*="/status/"] time');
    // subscriber lock: "Subscribers" pill line after the timestamp row
    const subLocked = lines.includes('Subscribers') ||
      /Subscribers only|Subscriber-only|Only subscribers/i.test(artText) ||
      !!art.querySelector('[data-testid="icon-lock"], [aria-label*="Subscriber" i]');

    out.push({
      post_id: postId, url, author, posted_at: postedAt,
      text: text.slice(0, 300),
      videos, photos, cards,
      attachment_count: videos + photos,
      is_reply: isReply, is_pinned: isPinned, is_repost: isRepost,
      has_quote: hasQuote, subscriber_locked: subLocked,
    });
  }
  return out;
}
"""

# Challenge/wall detection. Runs after every scroll batch.
CHALLENGE_JS = r"""
() => {
  const body = document.body ? document.body.innerText : '';
  if (document.querySelector('iframe[src*="captcha"], iframe[src*="arkose"], iframe[src*="recaptcha"]'))
    return 'captcha';
  if (/Rate limit exceeded|Too many requests|Try again later/i.test(body))
    return 'rate_limit';
  if (/Sign in to X|Log in to X|Don't miss what's happening/i.test(body) &&
      document.querySelector('input[name="text"], input[name="username"]'))
    return 'login_wall';
  if (/Something went wrong/i.test(body) && document.querySelector('div[data-testid="error-detail"]'))
    return 'error_detail';
  return null;
}
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_checkpoint(state: dict) -> None:
    CHECKPOINT_PATH.parent.mkdir(parents=True, exist_ok=True)
    state["checkpoint_at"] = now_iso()
    CHECKPOINT_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


def csv_escape(text: str) -> str:
    # spreadsheet formula-injection guard (project convention)
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


def write_csv(posts: dict[str, dict]) -> None:
    fields = ["post_id", "url", "tab", "posted_at", "text_snippet", "has_video",
              "attachment_count", "is_reply", "parent_post_id", "is_pinned",
              "subscriber_locked", "detail_visited"]
    with CSV_PATH.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for p in sorted(posts.values(), key=lambda x: int(x["post_id"])):
            row = {k: p.get(k, "") for k in fields}
            row["text_snippet"] = csv_escape(str(row["text_snippet"]))
            w.writerow(row)


def load_known_posts() -> dict[str, dict]:
    """Rows from earlier passes: CSV first, then the append-only JSONL on top
    (the JSONL also holds posts from a pass that died before writing the CSV)."""
    posts: dict[str, dict] = {}
    if CSV_PATH.exists():
        for row in csv.DictReader(CSV_PATH.open(encoding="utf-8")):
            for k in ("has_video", "attachment_count", "is_reply", "is_pinned",
                      "subscriber_locked", "detail_visited"):
                row[k] = int(row[k] or 0)
            posts[row["post_id"]] = row
    if POSTS_JSONL_PATH.exists():
        for line in POSTS_JSONL_PATH.open(encoding="utf-8"):
            if line.strip():
                row = json.loads(line)
                posts[row["post_id"]] = row
    return posts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pass-num", type=int, default=1)
    args = ap.parse_args()
    pass_num = args.pass_num
    tab_budgets = TAB_BUDGETS_BY_PASS.get(pass_num, TAB_BUDGETS_BY_PASS[2])

    run_start = time.monotonic()
    run_started_iso = now_iso()
    scroll_deadline = run_start + SCROLL_BUDGET_MIN * 60

    posts: dict[str, dict] = {}          # post_id -> csv row
    preloaded: set[str] = set()
    if pass_num >= 2:
        # resume: preload prior-pass rows so overlap is skipped, not re-recorded
        posts = load_known_posts()
        preloaded = set(posts)
        print(f"preloaded {len(preloaded)} known post IDs", flush=True)
    POSTS_JSONL_PATH.parent.mkdir(parents=True, exist_ok=True)
    jsonl = POSTS_JSONL_PATH.open("a", encoding="utf-8")

    seen_per_tab: dict[str, set[str]] = {}
    new_ids: list[str] = []
    duplicate_across_tabs = 0
    known_traversed = 0
    challenges: list[dict] = []
    windows: list[dict] = []
    detail_visits = 0
    skipped_reposts = 0
    skipped_foreign = 0
    stop_reason_global = "budget_exhausted"

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.connect_over_cdp(CDP_URL)
            contexts = browser.contexts
            if not contexts:
                print("FATAL: no existing browser context over CDP", file=sys.stderr)
                return 2
            context = contexts[0]
            page = context.new_page()
            page.set_default_timeout(30_000)

            for tab, tab_url in TABS:
                tab_start = time.monotonic()
                tab_deadline = min(scroll_deadline, tab_start + tab_budgets[tab] * 60)
                seen_per_tab[tab] = set()
                tab_new = 0
                since_checkpoint = 0
                stall = 0
                last_scroll_y = -1
                stop_reason = "budget_exhausted"
                oldest = None
                newest = None

                print(f"[{now_iso()}] navigating to tab={tab} {tab_url}", flush=True)
                try:
                    page.goto(tab_url, wait_until="domcontentloaded")
                    page.wait_for_selector('article[data-testid="tweet"]', timeout=30_000)
                except Exception as exc:  # navigation/render failure -> record + next tab
                    challenges.append({"ts": now_iso(), "tab": tab,
                                       "class": "nav_or_render_failure",
                                       "detail": type(exc).__name__})
                    stop_reason = "nav_or_render_failure"
                    windows.append({"tab": tab, "window_start": oldest, "window_end": newest,
                                    "posts_observed": 0, "stop_reason": stop_reason})
                    continue

                time.sleep(random.uniform(*DELAY_RANGE))

                while time.monotonic() < tab_deadline:
                    challenge = page.evaluate(CHALLENGE_JS)
                    if challenge:
                        challenges.append({"ts": now_iso(), "tab": tab, "class": challenge})
                        print(f"CHALLENGE detected: {challenge} on tab={tab} — stopping run", flush=True)
                        stop_reason = challenge
                        stop_reason_global = challenge
                        break

                    try:
                        batch = page.evaluate(EXTRACT_JS, ACCOUNT)
                    except Exception as exc:
                        challenges.append({"ts": now_iso(), "tab": tab,
                                           "class": "extract_failure",
                                           "detail": type(exc).__name__})
                        break

                    new_in_batch = 0
                    for item in batch:
                        pid = item["post_id"]
                        if item["author"].lower() != ACCOUNT.lower():
                            skipped_foreign += 1
                            continue
                        if item["is_repost"]:
                            skipped_reposts += 1
                            continue
                        if pid in seen_per_tab[tab]:
                            continue
                        seen_per_tab[tab].add(pid)
                        if pid in preloaded:
                            known_traversed += 1
                            continue
                        # cross-tab duplicate yield (new-this-pass IDs only)
                        if pid in posts:
                            duplicate_across_tabs += 1
                            # merge: a post seen on another tab may carry extra info
                            row = posts[pid]
                            if item["videos"] > 0:
                                row["has_video"] = 1
                            if item["attachment_count"] > row["attachment_count"]:
                                row["attachment_count"] = item["attachment_count"]
                            continue
                        new_in_batch += 1
                        tab_new += 1
                        since_checkpoint += 1
                        new_ids.append(pid)
                        ts = item["posted_at"]
                        if ts:
                            oldest = ts if oldest is None or ts < oldest else oldest
                            newest = ts if newest is None or ts > newest else newest
                        posts[pid] = {
                            "post_id": pid,
                            "url": item["url"],
                            "tab": tab,
                            "posted_at": ts or "",
                            "text_snippet": item["text"][:80],
                            "has_video": 1 if item["videos"] > 0 else 0,
                            "attachment_count": item["attachment_count"],
                            "is_reply": 1 if item["is_reply"] else 0,
                            "parent_post_id": "",
                            "is_pinned": 1 if item["is_pinned"] else 0,
                            "subscriber_locked": 1 if item["subscriber_locked"] else 0,
                            "detail_visited": 0,
                            "_uncertain": item["videos"] > 0 and item["attachment_count"] == 0,
                        }
                        jsonl.write(json.dumps(posts[pid]) + "\n")
                    jsonl.flush()

                    cur_scroll_y = page.evaluate("window.scrollY")
                    if new_in_batch == 0 and cur_scroll_y <= last_scroll_y:
                        stall += 1
                    else:
                        stall = 0
                    last_scroll_y = cur_scroll_y
                    if stall >= MAX_STALL_SCROLLS:
                        # a stall is not proof of the account start; never claim exhaustive
                        stop_reason = "scroll_stalled_unverified"
                        break

                    if since_checkpoint >= CHECKPOINT_EVERY:
                        write_checkpoint({
                            "pass": pass_num,
                            "tab": tab, "last_post_id": batch[-1]["post_id"] if batch else None,
                            "scroll_y": cur_scroll_y,
                            "posts_total": len(posts), "tab_new": tab_new,
                            "known_traversed": known_traversed,
                            "status": "running",
                        })
                        since_checkpoint = 0

                    # deeper steps while re-traversing known territory (same pacing);
                    # shallow steps once NEW post IDs appear, to avoid gaps
                    step = random.randint(1200, 2200) if new_in_batch else random.randint(2200, 3200)
                    page.mouse.wheel(0, step)
                    time.sleep(random.uniform(*DELAY_RANGE))

                if stop_reason_global in ("rate_limit", "captcha", "login_wall"):
                    windows.append({"tab": tab, "window_start": oldest, "window_end": newest,
                                    "posts_observed": tab_new, "stop_reason": stop_reason})
                    break  # global stop: no further tabs
                if time.monotonic() >= scroll_deadline and stop_reason == "budget_exhausted":
                    stop_reason = "time_budget_global"
                elif stop_reason == "budget_exhausted":
                    stop_reason = "time_budget_tab"
                windows.append({"tab": tab, "window_start": oldest, "window_end": newest,
                                "posts_observed": tab_new, "stop_reason": stop_reason})
                print(f"[{now_iso()}] tab={tab} done: {tab_new} new, stop={stop_reason}", flush=True)
                write_checkpoint({"pass": pass_num, "tab": tab, "last_post_id": None,
                                  "scroll_y": page.evaluate("window.scrollY"),
                                  "posts_total": len(posts), "tab_new": tab_new,
                                  "known_traversed": known_traversed,
                                  "status": "tab_done"})
                if time.monotonic() >= scroll_deadline:
                    stop_reason_global = "time_budget_global"
                    break

            page.close()
    except Exception as exc:  # keep what was collected; outputs below still get written
        stop_reason_global = f"crashed:{type(exc).__name__}"
        challenges.append({"ts": now_iso(), "tab": None, "class": "crash",
                           "detail": f"{type(exc).__name__}: {exc}"[:200]})
        print(f"CRASH: {stop_reason_global}; saving collected posts", file=sys.stderr, flush=True)
    finally:
        jsonl.close()

    elapsed_min = (time.monotonic() - run_start) / 60
    write_csv(posts)
    write_checkpoint({"pass": pass_num, "tab": None, "last_post_id": None, "scroll_y": None,
                      "posts_total": len(posts), "tab_new": 0,
                      "known_traversed": known_traversed,
                      "status": "run_complete", "stop_reason": stop_reason_global})

    new_posts = [posts[i] for i in new_ids]
    video_posts = [p for p in new_posts if p["has_video"]]
    report_path = PROJECT_ROOT / "tests" / "harvest" / f"x_harvest_data_pass{pass_num}.json"
    report_path.write_text(json.dumps({
        "pass": pass_num,
        "run_started": run_started_iso, "run_finished": now_iso(),
        "elapsed_min": round(elapsed_min, 2),
        "stop_reason_global": stop_reason_global,
        "preloaded": len(preloaded),
        "known_traversed": known_traversed,
        "posts_total_cumulative": len(posts),
        "posts_new": len(new_posts),
        "video_posts_new": len(video_posts),
        "detail_visits": detail_visits,
        "duplicate_across_tabs": duplicate_across_tabs,
        "skipped_reposts": skipped_reposts,
        "skipped_foreign": skipped_foreign,
        "challenges": challenges,
        "windows": windows,
        "posts": new_posts,
    }, indent=1), encoding="utf-8")
    print(f"[{now_iso()}] pass {pass_num} complete: {len(new_posts)} new posts "
          f"({len(video_posts)} with video), {len(posts)} cumulative, "
          f"{known_traversed} known re-traversed, in {elapsed_min:.1f} min; "
          f"stop={stop_reason_global}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
