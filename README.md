# TikTok DM Auto-Reply Bot

Python + Playwright bot that auto-replies to TikTok direct messages. Uses real browser session for login.

## Features

- Auto-reply to new DMs based on keyword triggers
- Configurable reply messages
- Random delay before replying (looks natural)
- Tracks replied conversations to avoid duplicates
- Headless mode support
- Debug screenshots for troubleshooting

## Requirements

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) package manager
- Chrome or Chromium browser installed

## Installation

```bash
# Clone the repo
git clone https://github.com/pupiesa/tiktok-auto-reply.git
cd tiktok-auto-reply

# Install dependencies
uv sync

# Install Playwright browsers
uv run playwright install chromium
```

## Usage

### Step 1: Login (first time only)

```bash
uv run python auto_reply.py
# Choose option 1
```

- Browser opens to TikTok login page
- Log in with your TikTok account
- Close the browser window when done
- Session is saved to `chrome_profile/`

### Step 2: Start the bot

```bash
uv run python auto_reply.py
# Choose option 2
```

The bot will:
1. Open your TikTok messages page
2. Check for unread conversations
3. Auto-reply based on your configured rules

## Configuration

Edit `config.json`:

```json
{
  "poll_interval_seconds": 15,
  "reply_delay_min_ms": 1000,
  "reply_delay_max_ms": 3000,
  "browser_headed": false,
  "auto_replies": [
    {"trigger": "hello", "reply": "Hi! How can I help?"},
    {"trigger": "price", "reply": "Check my bio for details!"},
    {"trigger": "link", "reply": "Here's the link: [your link]"}
  ],
  "default_reply": "Thanks for your message! I'll get back to you soon."
}
```

| Setting | Description |
|---|---|
| `poll_interval_seconds` | How often to check for new messages |
| `reply_delay_min_ms` / `reply_delay_max_ms` | Random delay before replying |
| `browser_headed` | `true` = visible browser, `false` = headless |
| `auto_replies` | List of trigger/reply pairs |
| `default_reply` | Reply when no trigger matches |

## How It Works

1. Uses Playwright with persistent Chrome profile
2. Navigates to `tiktok.com/messages`
3. Finds conversation list using TikTok's DOM structure
4. Detects unread badges (`SpanNewMessage2` class)
5. Opens conversation and reads last message
6. Matches message against trigger keywords
7. Sends reply with random delay

## Troubleshooting

### "No conversation list found"
- Check `debug/messages_page.png` screenshot
- Make sure you're logged in (run step 1 again)

### "No message text"
- Check `debug/after_click.png` screenshot
- TikTok may have changed their DOM structure

### Bot not finding unread messages
- Delete `replied_cache.json` and restart
- Check the debug screenshots

## Files

| File | Purpose |
|---|---|
| `auto_reply.py` | Main bot script |
| `config.json` | Reply rules and settings |
| `export_cookies.py` | Helper to export browser cookies |
| `chrome_profile/` | Saved Chrome session (gitignored) |
| `debug/` | Debug screenshots (gitignored) |
| `replied_cache.json` | Tracks replied conversations (gitignored) |
| `auto_reply.log` | Activity log (gitignored) |

## Disclaimer

This project is for educational purposes only. Use at your own risk. The author is not responsible for any account restrictions or violations of TikTok's Terms of Service.

## License

MIT
