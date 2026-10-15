"""Launch the dedicated browser profile for operator sign-in (Phase B).

Opens a headed Chromium window on the persistent profile. Polls for the
PRESENCE of an `auth_token` cookie name on x.com (never reads, prints, or
persists any cookie value). Writes a flag file when detected, then closes.
"""
import asyncio
import pathlib
import sys

from playwright.async_api import async_playwright

PROFILE = r"D:\MikeBenz\archive\cache\browser_profile"
FLAG = pathlib.Path(r"D:\MikeBenz\archive\cache\signed_in.flag")
POLL_SECONDS = 5


async def main() -> int:
    FLAG.unlink(missing_ok=True)
    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(
            PROFILE,
            headless=False,
            viewport={"width": 1280, "height": 900},
        )
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        await page.goto("https://x.com/login")
        print("Browser open. Sign into X and resolve any challenges.", flush=True)
        print("Polling for login state (cookie-name presence only)...", flush=True)
        while True:
            cookies = await ctx.cookies("https://x.com")
            names = {c["name"] for c in cookies}
            if "auth_token" in names:
                FLAG.write_text("signed in\n")
                print("Login detected (auth_token present; no values read).", flush=True)
                break
            await asyncio.sleep(POLL_SECONDS)
        # keep window briefly so the operator sees confirmation
        await page.goto("https://x.com/home")
        await asyncio.sleep(10)
        await ctx.close()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
