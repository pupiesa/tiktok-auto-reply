import json
import asyncio
import random
import logging
import subprocess
import shutil
from datetime import datetime
from pathlib import Path
from playwright.async_api import async_playwright, Page, BrowserContext

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("auto_reply.log"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)

CONFIG_PATH = Path(__file__).parent / "config.json"
CHROME_PROFILE_DIR = Path(__file__).parent / "chrome_profile"
REPLIED_CACHE_PATH = Path(__file__).parent / "replied_cache.json"


def load_config() -> dict:
    with open(CONFIG_PATH) as f:
        return json.load(f)


def load_replied_cache() -> set:
    if REPLIED_CACHE_PATH.exists():
        with open(REPLIED_CACHE_PATH) as f:
            return set(json.load(f))
    return set()


def save_replied_cache(cache: set):
    with open(REPLIED_CACHE_PATH, "w") as f:
        json.dump(list(cache), f)


def match_reply(message_text: str, auto_replies: list[dict], default_reply: str) -> str:
    lower = message_text.lower().strip()
    for rule in auto_replies:
        trigger = rule["trigger"].lower()
        if trigger in lower:
            return rule["reply"]
    return default_reply


async def find_chrome_binary() -> str | None:
    paths = [
        "/usr/bin/google-chrome",
        "/usr/bin/google-chrome-stable",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/snap/bin/chromium",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
        "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
    ]
    for p in paths:
        if shutil.which(p):
            return p
    return shutil.which("google-chrome") or shutil.which("chromium")


async def step1_login_with_chrome():
    chrome_path = await find_chrome_binary()
    use_playwright_chromium = False

    if not chrome_path:
        log.warning("Chrome/Chromium not found on system.")
        log.info("Will use Playwright's Chromium with persistent profile.")
        log.info("(For best results, install Chrome: sudo apt install google-chrome-stable)")
        use_playwright_chromium = True

    print("\n" + "=" * 50)
    print("STEP 1: LOGIN VIA CHROME")
    print("=" * 50)
    print("A browser window will open.")
    print("Log into your TikTok account.")
    print("After logging in, CLOSE the browser window.")
    print("The script will detect when you close it.")
    print("=" * 50)

    CHROME_PROFILE_DIR.mkdir(exist_ok=True)

    if use_playwright_chromium:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                headless=False,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                ],
            )
            context = await browser.new_context(
                storage_state=str(CHROME_PROFILE_DIR / "state.json") if (CHROME_PROFILE_DIR / "state.json").exists() else None,
            )
            page = await context.new_page()
            await page.goto("https://www.tiktok.com/login")

            log.info("Waiting for you to log in and close the browser...")
            log.info("(The browser will stay open - log in, then close it manually)")

            try:
                await page.wait_for_event("close", timeout=300000)
            except Exception:
                pass

            try:
                await context.storage_state(path=str(CHROME_PROFILE_DIR / "state.json"))
            except Exception:
                pass

            try:
                await browser.close()
            except Exception:
                pass
    else:
        process = subprocess.Popen([
            chrome_path,
            f"--user-data-dir={CHROME_PROFILE_DIR}",
            "--no-first-run",
            "--no-default-browser-check",
            "https://www.tiktok.com/login",
        ])

        log.info("Waiting for you to log in and close Chrome...")
        process.wait()

    if CHROME_PROFILE_DIR.exists():
        log.info("Session saved.")
        return True
    return False


async def step2_run_bot():
    config = load_config()
    replied_cache = load_replied_cache()
    state_file = CHROME_PROFILE_DIR / "state.json"
    headless = not config.get("browser_headed", True)

    async with async_playwright() as pw:
        chrome_path = await find_chrome_binary()
        use_chrome = chrome_path is not None

        log.info("Launching bot with saved session...")

        if use_chrome:
            browser = await pw.chromium.launch_persistent_context(
                user_data_dir=str(CHROME_PROFILE_DIR),
                executable_path=chrome_path,
                headless=headless,
                viewport={"width": 1280, "height": 800},
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                ],
            )
            page = await browser.new_page()
        else:
            browser = await pw.chromium.launch(
                headless=headless,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                ],
            )
            if state_file.exists():
                context = await browser.new_context(
                    storage_state=str(state_file),
                    viewport={"width": 1280, "height": 800},
                )
            else:
                log.error("No saved session found. Run option 1 first.")
                await browser.close()
                return
            page = await context.new_page()
        await page.goto("https://www.tiktok.com/messages")
        await page.wait_for_timeout(3000)

        if "login" in page.url:
            log.error("Not logged in! Run step 1 first: uv run python auto_reply.py login")
            await browser.close()
            return

        log.info("Logged in successfully!")
        log.info(f"Auto-reply running. Polling every {config['poll_interval_seconds']}s")
        log.info("Press Ctrl+C to stop.\n")

        try:
            while True:
                try:
                    await page.goto("https://www.tiktok.com/messages")
                    await page.wait_for_timeout(3000)

                    if "login" in page.url:
                        log.warning("Session expired. Please login again.")
                        break

                    unread = await get_unread_conversations(page)
                    log.info(f"Found {len(unread)} unread conversation(s)")

                    for convo in unread:
                        msg_key = f"{convo['name']}_{datetime.now().strftime('%Y%m%d_%H')}"
                        if msg_key in replied_cache:
                            log.info(f"Skipping {convo['name']} (already replied this hour)")
                            continue

                        await open_conversation(page, convo["index"])
                        await page.wait_for_timeout(1500)

                        last_msg = await get_latest_message(page)
                        if not last_msg:
                            log.info(f"No message text from {convo['name']}")
                            continue

                        log.info(f"Message from {convo['name']}: {last_msg}")

                        reply_text = match_reply(last_msg, config["auto_replies"], config["default_reply"])

                        delay_ms = random.randint(config["reply_delay_min_ms"], config["reply_delay_max_ms"])
                        await asyncio.sleep(delay_ms / 1000)

                        if await send_reply(page, reply_text):
                            log.info(f"Replied to {convo['name']}: {reply_text}")
                            replied_cache.add(msg_key)
                            save_replied_cache(replied_cache)
                        else:
                            log.warning(f"Failed to reply to {convo['name']}")

                        await page.wait_for_timeout(1000)

                except Exception as e:
                    log.error(f"Error in polling cycle: {e}")

                await asyncio.sleep(config["poll_interval_seconds"])

        except KeyboardInterrupt:
            log.info("Stopped by user.")
        finally:
            await browser.close()


async def debug_page(page: Page):
    debug_dir = Path(__file__).parent / "debug"
    debug_dir.mkdir(exist_ok=True)
    await page.screenshot(path=str(debug_dir / "messages_page.png"), full_page=True)
    html = await page.content()
    with open(debug_dir / "messages_page.html", "w") as f:
        f.write(html)
    log.info(f"Debug saved to {debug_dir}/")


async def get_unread_conversations(page: Page) -> list:
    conversations = []

    selectors_to_try = [
        '[class*="DivListContent"] > div',
        '[class*="DivConversationListContainer"] a',
        '[class*="DivConversationListContainer"] [class*="UserContent"]',
        '[class*="DivConversationListContainer"] [class*="StyledUserContentLink"]',
        '[class*="DivMessageDrawerContainer"] a',
        '[class*="DivMessageDrawerContainer"] [class*="DivItemContainer"]',
    ]

    chat_items = None
    working_selector = None
    for sel in selectors_to_try:
        items = page.locator(sel)
        c = await items.count()
        if c > 0:
            first_text = await items.first.inner_text()
            if first_text.strip():
                chat_items = items
                working_selector = sel
                log.info(f"Found {c} items with selector: {sel}")
                log.info(f"  First item text: {first_text.strip()[:60]}")
                break
            else:
                log.info(f"Selector {sel} found {c} items but first is empty, skipping")

    if not chat_items:
        log.warning("No conversation items found. Running debug...")
        await debug_page(page)

        all_els = page.locator('[class*="DivConversationListContainer"] *')
        total = await all_els.count()
        log.info(f"Total elements in conversation container: {total}")
        for i in range(min(total, 50)):
            el = all_els.nth(i)
            try:
                tag = await el.evaluate("el => el.tagName")
                cls = await el.get_attribute("class") or ""
                text = await el.inner_text()
                if text.strip():
                    log.info(f"  [{i}] {tag} class={cls[:50]} text={text.strip()[:40]}")
            except Exception:
                pass
        return []

    for i in range(await chat_items.count()):
        item = chat_items.nth(i)
        try:
            item_text = await item.inner_text()
            item_html = await item.inner_html()

            is_unread = False

            new_badge = item.locator('[class*="SpanNewMessage2"], [class*="SpanNewMessage"]')
            badge_count = await new_badge.count()
            if badge_count > 0:
                for b in range(badge_count):
                    badge_text = await new_badge.nth(b).inner_text()
                    if badge_text.strip().isdigit() and int(badge_text.strip()) > 0:
                        is_unread = True
                        break

            if is_unread:
                lines = [l.strip() for l in item_text.split('\n') if l.strip()]
                import re
                name = f"chat_{i}"
                for line in lines:
                    if re.match(r'^\d{1,2}:\d{2}$', line):
                        continue
                    if re.match(r'^\d+$', line):
                        continue
                    if re.match(r'^Shared a', line):
                        continue
                    if re.match(r'^You sent', line):
                        continue
                    if re.match(r'^This message', line):
                        continue
                    if len(line) > 0:
                        name = line
                        break
                conversations.append({"index": i, "name": name})
                log.info(f"  Unread: {name}")
            else:
                lines = [l.strip() for l in item_text.split('\n') if l.strip()]
                import re
                name = "unknown"
                for line in lines:
                    if re.match(r'^\d{1,2}:\d{2}$', line):
                        continue
                    if re.match(r'^\d+$', line):
                        continue
                    if len(line) > 0:
                        name = line
                        break
                log.info(f"  Read: {name}")
        except Exception as e:
            log.debug(f"Error reading chat item {i}: {e}")

    return conversations


async def open_conversation(page: Page, index: int):
    selectors_to_try = [
        '[class*="DivListContent"] > div',
        '[class*="DivConversationListContainer"] a',
        '[class*="DivConversationListContainer"] [class*="UserContent"]',
        '[class*="DivConversationListContainer"] [class*="StyledUserContentLink"]',
        '[class*="DivMessageDrawerContainer"] a',
        '[class*="DivMessageDrawerContainer"] [class*="DivItemContainer"]',
    ]

    chat_items = None
    for sel in selectors_to_try:
        items = page.locator(sel)
        c = await items.count()
        if c > 0:
            first_text = await items.first.inner_text()
            if first_text.strip():
                chat_items = items
                break

    if not chat_items:
        log.warning("Cannot find items to click")
        return

    item = chat_items.nth(index)

    text = await item.inner_text()
    name = [l.strip() for l in text.split('\n') if l.strip() and not l.strip().isdigit() and ':' not in l.strip()][0] if text else f"item_{index}"

    try:
        name_locator = item.locator(f'text="{name}"')
        if await name_locator.count() > 0:
            await name_locator.first.click()
            log.info(f"Clicked on name: {name}")
        else:
            await item.click()
            log.info(f"Clicked on item directly")
    except Exception as e:
        log.warning(f"Click failed: {e}, trying force click")
        await item.click(force=True)

    await page.wait_for_timeout(3000)

    debug_dir = Path(__file__).parent / "debug"
    debug_dir.mkdir(exist_ok=True)
    await page.screenshot(path=str(debug_dir / "after_click.png"), full_page=False)
    log.info("Debug screenshot saved: debug/after_click.png")


async def get_latest_message(page: Page) -> str | None:
    selectors = [
        '[class*="DivChatBox"] [class*="message"] span',
        '[class*="chat-message"] span',
        '[class*="MessageBubble"] span',
        '[class*="message-content"]',
        '[class*="chat"] [class*="bubble"]',
        '[data-e2e="message-container"] span',
        '[class*="DivChatBox"] span',
        '[class*="chatbox"] span',
        '[class*="ChatBox"] span',
    ]

    for sel in selectors:
        msgs = page.locator(sel)
        count = await msgs.count()
        if count > 0:
            for i in range(count - 1, -1, -1):
                text = await msgs.nth(i).inner_text()
                if text.strip() and len(text.strip()) > 1:
                    return text.strip()

    all_spans = page.locator('span')
    count = await all_spans.count()
    log.info(f"Total spans on page: {count}")

    chat_area = page.locator('[class*="DivChatBox"], [class*="chatBox"], [class*="ChatBox"]')
    chat_count = await chat_area.count()
    log.info(f"Chat box areas found: {chat_count}")

    if chat_count > 0:
        for c in range(chat_count):
            box = chat_area.nth(c)
            spans_in_box = box.locator('span')
            span_count = await spans_in_box.count()
            log.info(f"  Chat box {c} has {span_count} spans")
            for s in range(span_count):
                text = await spans_in_box.nth(s).inner_text()
                if text.strip() and len(text.strip()) > 2:
                    log.info(f"    Span text: {text[:50]}")

    return None


async def send_reply(page: Page, text: str):
    input_box = page.locator(
        '[class*="DivChatBox"] [contenteditable="true"], '
        '[class*="message-input"], '
        '[contenteditable="true"][class*="input"], '
        'div[role="textbox"], '
        '[data-e2e="message-input"]'
    )
    if await input_box.count() == 0:
        log.warning("Could not find message input box.")
        return False

    await input_box.first.click()
    await page.wait_for_timeout(300)
    await input_box.first.fill(text)
    await page.wait_for_timeout(random.randint(300, 700))

    send_btn = page.locator(
        '[class*="send"], '
        'button[aria-label="Send"], '
        '[data-e2e="message-send"]'
    )
    if await send_btn.count() > 0:
        await send_btn.first.click()
    else:
        await input_box.first.press("Enter")

    await page.wait_for_timeout(500)
    return True


async def main():
    import sys

    print("\n" + "=" * 50)
    print("TikTok DM Auto-Reply")
    print("=" * 50)
    print("1. Login (first time or re-login)")
    print("2. Start auto-reply bot")
    print("=" * 50)

    choice = input("Choose (1/2): ").strip()

    if choice == "1":
        success = await step1_login_with_chrome()
        if success:
            print("\nNow run: uv run python auto_reply.py")
            print("Choose option 2 to start the bot.")
    elif choice == "2":
        if not CHROME_PROFILE_DIR.exists():
            log.error("No saved session. Run option 1 first to login.")
            return
        await step2_run_bot()
    else:
        print("Invalid choice.")


if __name__ == "__main__":
    asyncio.run(main())
