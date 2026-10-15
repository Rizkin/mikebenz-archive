"""Operator sign-in via REAL Google Chrome (Phase B, retry after Chromium refusal).

Launches the installed branded Chrome as a plain process (no automation flags)
on a dedicated profile dir with a remote-debugging port. The operator signs in.
This script connects over CDP and polls only for the PRESENCE of the
`auth_token` cookie name on x.com — cookie values are never read, printed,
or persisted by this script. On detection it writes a flag file, leaves Chrome
open for the acceptance test, and exits.
"""
import pathlib
import subprocess
import sys
import time

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PROFILE = r"D:\MikeBenz\archive\cache\chrome_profile"
FLAG = pathlib.Path(r"D:\MikeBenz\archive\cache\signed_in.flag")
CDP = "http://127.0.0.1:9222"
POLL_SECONDS = 5


def login_detected() -> bool:
    """Check cookie-name presence only, via CDP."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(CDP)
        try:
            for ctx in browser.contexts:
                names = {c["name"] for c in ctx.cookies("https://x.com")}
                if "auth_token" in names:
                    return True
            return False
        finally:
            browser.close()  # detaches from CDP; Chrome stays open


def main() -> int:
    FLAG.unlink(missing_ok=True)
    proc = subprocess.Popen(
        [
            CHROME,
            f"--remote-debugging-port=9222",
            f"--user-data-dir={PROFILE}",
            "--no-first-run",
            "--no-default-browser-check",
            "https://x.com/login",
        ]
    )
    print(f"Chrome launched (pid {proc.pid}) on dedicated profile.", flush=True)
    print("Sign into X and resolve any challenges.", flush=True)
    # wait for CDP endpoint to come up
    import urllib.request

    for _ in range(30):
        try:
            urllib.request.urlopen(CDP + "/json/version", timeout=2)
            break
        except Exception:
            time.sleep(1)
    else:
        print("ERROR: Chrome CDP endpoint never came up.", flush=True)
        return 1
    while True:
        if proc.poll() is not None:
            print("Chrome closed before login was detected.", flush=True)
            return 2
        try:
            if login_detected():
                FLAG.write_text("signed in\n")
                print("Login detected (auth_token name present; no values read).", flush=True)
                print("Leaving Chrome open for the acceptance test.", flush=True)
                return 0
        except Exception as e:
            print(f"poll error (retrying): {type(e).__name__}", flush=True)
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    sys.exit(main())
