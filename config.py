"""
Legacy Trading - Autonomous Bot Configuration
Fill in your details before deploying.
"""

import os

# ── Telegram Bot Configuration ──
BOT_TOKEN = os.getenv("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")

# Your Telegram user ID (get from @userinfobot on Telegram)
# This is YOU — the admin who controls the bot
ADMIN_USER_ID = int(os.getenv("ADMIN_USER_ID", "123456789"))

# ── Channel Configuration ──
# Your Legacy Trading channel invite link
CHANNEL_LINK = os.getenv("CHANNEL_LINK", "https://t.me/+humT7V-e-6YwZDQ9")

# Your channel's public username (e.g., @LegacyTrading)
# Set this in Telegram > Channel Settings > Set Public Username
CHANNEL_USERNAME = os.getenv("CHANNEL_USERNAME", "@LegacyTrading")

# ── Quotex Affiliate Link ──
# Your Quotex affiliate link — sent to qualified users
QUOTEX_AFFILIATE_LINK = os.getenv("QUOTEX_AFFILIATE_LINK", "https://quotex.io/register/YOUR_AFFILIATE_ID")

# ── Landing Page URL ──
# Your deployed landing page (bridge page) URL for ad tracking
LANDING_PAGE_URL = os.getenv("LANDING_PAGE_URL", "")

# ── Bot Configuration ──
# Timezone for scheduling
TIMEZONE = os.getenv("TIMEZONE", "Asia/Kolkata")

# Minimum lead score to consider a member "qualified" (0-100)
MIN_LEAD_SCORE = int(os.getenv("MIN_LEAD_SCORE", "50"))

# Auto-notify admin when a member has balance >= this threshold
VIP_BALANCE_THRESHOLD = os.getenv("VIP_BALANCE_THRESHOLD", "$5,000")

# Daily budget cap (max the bot will spend per day)
MAX_DAILY_BUDGET = float(os.getenv("MAX_DAILY_BUDGET", "500"))

# ── Cross-Promotion Settings ──
# How often to suggest new channels for outreach (in days)
OUTREACH_SUGGEST_INTERVAL_DAYS = 3

# Auto-follow-up after (hours) if no response
FOLLOW_UP_HOURS = 48

# ── Content Settings ──
# Tips file path (optional — bot will use defaults if not found)
TIPS_FILE = os.getenv("TIPS_FILE", "")

# ── Feature Flags ──
ENABLE_AUTO_CONTENT = os.getenv("ENABLE_AUTO_CONTENT", "true").lower() == "true"
ENABLE_AUTO_SCREENING = os.getenv("ENABLE_AUTO_SCREENING", "true").lower() == "true"
ENABLE_DAILY_REPORTS = os.getenv("ENABLE_DAILY_REPORTS", "true").lower() == "true"

# ── Channel Suggestions ──
# Path to channels.json for cross-promotion suggestions
CHANNELS_FILE = os.path.join(os.path.dirname(__file__), "channels.json")

# ── Logging ──
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
