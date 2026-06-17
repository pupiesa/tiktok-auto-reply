#!/usr/bin/env python3
"""
Helper script to export cookies from your browser.
Install the browser extension "EditThisCookie" or use this script.

Two methods:
1. Copy cookies from browser DevTools (manual)
2. Use this script to open a browser, log in, and auto-export cookies
"""

import json
import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

COOKIE_PATH = Path(__file__).parent / "cookies.json"


async def export_via_browser():
    print("=" * 50)
    print("COOKIE EXPORT TOOL")
    print("=" * 50)
    print("\nA browser window will open.")
    print("1. Log in to TikTok")
    print("2. Once logged in, come back here and press ENTER")
    print("=" * 50)

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=False)
        context = await browser.new_context()
        page = await context.new_page()
        await page.goto("https://www.tiktok.com/login")

        input("\nAfter logging in, press ENTER here... ")

        cookies = await context.cookies()
        tiktok_cookies = [c for c in cookies if "tiktok" in c.get("domain", "")]

        with open(COOKIE_PATH, "w") as f:
            json.dump(tiktok_cookies, f, indent=2)

        print(f"\nExported {len(tiktok_cookies)} cookies to {COOKIE_PATH}")
        await browser.close()


def export_manual():
    print("=" * 50)
    print("MANUAL COOKIE EXPORT")
    print("=" * 50)
    print("""
Steps:
1. Open TikTok in your browser (Chrome/Firefox)
2. Log in to your account
3. Open DevTools (F12 or Ctrl+Shift+I)
4. Go to Application tab (Chrome) or Storage tab (Firefox)
5. Click on Cookies > https://www.tiktok.com
6. Copy ALL cookies as JSON

For Chrome, you can use the Console:
  copy(document.cookie.split(';').map(c => {
    let [n,...v] = c.trim().split('=');
    return {name:n, value:v.join('='), domain:'.tiktok.com', path:'/'}
  }))

Then paste the output into cookies.json
""")


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "manual":
        export_manual()
    else:
        asyncio.run(export_via_browser())
