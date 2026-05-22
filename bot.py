"""
╔══════════════════════════════════════════════════════════════╗
║              LEGACY TRADING - AUTONOMOUS BOT                ║
║  Fully automated channel growth, member screening,          ║
║  cross-promotion management, budget tracking, campaigns     ║
╚══════════════════════════════════════════════════════════════╝

This bot runs 24/7 and handles:
  ✅ Daily budget management (deposit → allocate → track spend)
  ✅ Auto member screening (Quotex, balance, experience, score)
  ✅ VIP detection & instant alerts ($5k+ balance members)
  ✅ Auto content scheduling (outlooks, tips, analysis)
  ✅ Cross-promotion deal management & suggestions
  ✅ Campaign tracking & ROI analysis
  ✅ Referral system with deep links
  ✅ Daily performance reporting
  ✅ Spam filtering & member analytics
"""

import json
import logging
import random
import sqlite3
import asyncio
from datetime import datetime, date, timedelta, time as dt_time
from pathlib import Path
from typing import Optional

import pytz
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ParseMode
from telegram.ext import (
    Application, CommandHandler, MessageHandler, filters,
    CallbackContext, CallbackQueryHandler,
)

# ── Local Imports ──
from config import (
    BOT_TOKEN, ADMIN_USER_ID, CHANNEL_LINK, CHANNEL_USERNAME,
    QUOTEX_AFFILIATE_LINK, TIMEZONE, MIN_LEAD_SCORE,
    VIP_BALANCE_THRESHOLD, MAX_DAILY_BUDGET, LANDING_PAGE_URL,
    OUTREACH_SUGGEST_INTERVAL_DAYS, FOLLOW_UP_HOURS,
    ENABLE_AUTO_CONTENT, ENABLE_AUTO_SCREENING, ENABLE_DAILY_REPORTS,
    CHANNELS_FILE, LOG_LEVEL, TIPS_FILE,
)
import database as db

# ── Setup ──
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=getattr(logging, LOG_LEVEL),
)
logger = logging.getLogger(__name__)

TZ = pytz.timezone(TIMEZONE)

# Trading tips for auto-content
DEFAULT_TIPS = [
    "Always wait for confirmation before entering a trade. Patience pays!",
    "Risk only 1-2% of your capital per trade. Protect your account!",
    "The trend is your friend — trade with the trend, not against it.",
    "Don't chase the market. Missed a move? Wait for the next setup.",
    "Keep a trading journal. Reviewing your trades is the fastest way to improve.",
    "Support and resistance levels are more important than indicators.",
    "A loss is just tuition for the market. Learn from it and move on.",
    "News events cause volatility. Be careful during major news releases.",
    "If you're not sure about a trade, stay out. Cash is a position too.",
    "The best traders are the best risk managers, not the best predictors.",
    "Master one strategy before learning another. Depth beats breadth.",
    "Your mindset is 80% of trading success. Stay disciplined!",
    "Don't overtrade. Quality setups > quantity of trades.",
    "Take breaks. Trading while tired leads to bad decisions.",
    "Focus on consistency, not hitting home runs. Small wins add up.",
]

# Load tips
TRADING_TIPS = DEFAULT_TIPS.copy()
if TIPS_FILE and Path(TIPS_FILE).exists():
    try:
        with open(TIPS_FILE, "r") as f:
            custom_tips = [line.strip() for line in f if line.strip()]
            if custom_tips:
                TRADING_TIPS = custom_tips
    except Exception as e:
        logger.warning(f"Could not load tips file: {e}")


# ── Channel Suggestions Loader ──
def load_channel_suggestions():
    """Load pre-populated trading channels from channels.json."""
    try:
        if Path(CHANNELS_FILE).exists():
            with open(CHANNELS_FILE, "r") as f:
                data = json.load(f)
                return data.get("channels", [])
    except Exception as e:
        logger.warning(f"Could not load channels file: {e}")
    return []


# ── Helper: Admin Guard ──
def is_admin(update: Update) -> bool:
    """Check if the user is the admin."""
    user = update.effective_user
    return user is not None and user.id == ADMIN_USER_ID


# ── Helper: Format number with commas ──
def fmt_num(n):
    return f"{n:,}"


# ===================================================================
#  SECTION 1: START / WELCOME COMMAND
# ===================================================================

async def start(update: Update, context: CallbackContext):
    """Handle /start — welcome + referral tracking + qualification."""
    user = update.effective_user
    chat = update.effective_chat
    if not user or not chat:
        return

    # Track member in database
    args = context.args
    source = "direct"
    source_campaign = None
    referred_by = None

    if args:
        arg = args[0].lower()
        if arg.startswith("ref_"):
            # Referral link
            try:
                referred_by = int(arg.replace("ref_", ""))
                source = "referral"
            except (ValueError, IndexError):
                pass
        elif arg.startswith("ad_"):
            source = "ad"
            source_campaign = arg.replace("ad_", "")
        elif arg.startswith("camp_"):
            source = "campaign"
            source_campaign = arg.replace("camp_", "")
        elif arg.startswith("cross_"):
            source = "cross_promo"
            source_campaign = arg.replace("cross_", "")

    db.add_or_update_member(
        user.id,
        user.username,
        user.first_name,
        user.last_name or "",
        source=source,
        source_campaign=source_campaign,
        referred_by=referred_by,
    )

    # Track referral
    if referred_by and referred_by != user.id:
        db.track_referral(referred_by, user.id)

    # Update daily log
    daily = db.get_or_create_daily_log()
    db.update_daily_log(members_joined=daily["members_joined"] + 1)

    # Send welcome message
    welcome_text = (
        f"🚀 *Welcome to Legacy Trading, {user.first_name}!*\n\n"
        f"Get ready for premium binary options signals, market structure analysis, "
        f"and a community of serious traders.\n\n"
        f"📌 *What you'll get:*\n"
        f"✅ Daily market outlooks & analysis\n"
        f"💡 Pro trading tips & strategies\n"
        f"📊 Price action & structure breakdowns\n"
        f"🎯 Exclusive trade setups\n\n"
        f"👇 *Tap below to get started!*"
    )

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("📈 View Channel", url=CHANNEL_LINK)],
    ])

    await update.message.reply_text(welcome_text, parse_mode=ParseMode.MARKDOWN, reply_markup=keyboard)

    # If auto-screening enabled, send qualification after welcome
    if ENABLE_AUTO_SCREENING:
        await asyncio.sleep(2)
        await send_qualification(update, context, user.id)


# ===================================================================
#  SECTION 2: MEMBER QUALIFICATION SYSTEM
# ===================================================================

QUALIFICATION_STEPS = [
    {
        "step": "platform",
        "question": "📊 *Which trading platform do you use?*",
        "options": ["Quotex", "IQ Option", "Olymp Trade", "Pocket Option", "Other"],
    },
    {
        "step": "experience",
        "question": "🎯 *What's your trading experience level?*",
        "options": ["Beginner (0-3 months)", "Intermediate (3-12 months)", "Advanced (1-3 years)", "Professional (3+ years)"],
    },
    {
        "step": "balance",
        "question": "💰 *What's your approximate account balance?*\n\n(This helps us tailor content for your level)",
        "options": ["Under $500", "$500 - $1,000", "$1,000 - $5,000", "$5,000 - $10,000", "$10,000 - $50,000", "$50,000+"],
    },
    {
        "step": "style",
        "question": "🔄 *What's your preferred trading style?*",
        "options": ["Scalping (1-5 min trades)", "Short-term (5-30 min)", "Medium-term (30 min - 1 hr)", "Long-term (1hr+)"],
    },
]


def calculate_lead_score(platform, experience, balance_range, trading_style):
    """Calculate lead score 0-100 based on qualification answers."""
    score = 0

    # Platform score (Quotex users score higher)
    if platform and "quotex" in platform.lower():
        score += 25
    elif platform and "iq option" in platform.lower():
        score += 20
    elif platform and "olymp" in platform.lower():
        score += 20
    elif platform and "pocket" in platform.lower():
        score += 15
    else:
        score += 10

    # Experience score
    if experience:
        exp_lower = experience.lower()
        if "professional" in exp_lower or "3+ years" in exp_lower:
            score += 30
        elif "advanced" in exp_lower or "1-3 years" in exp_lower:
            score += 25
        elif "intermediate" in exp_lower or "3-12 months" in exp_lower:
            score += 15
        elif "beginner" in exp_lower:
            score += 5

    # Balance score (higher balance = higher score)
    if balance_range:
        bal_lower = balance_range.lower()
        if "$50,000" in bal_lower:
            score += 35
        elif "$10,000" in bal_lower:
            score += 30
        elif "$5,000" in bal_lower:
            score += 25
        elif "$1,000" in bal_lower:
            score += 15
        elif "$500" in bal_lower:
            score += 10
        elif "under" in bal_lower:
            score += 5

    # Trading style (more committed styles = higher score)
    if trading_style:
        style_lower = trading_style.lower()
        if "long-term" in style_lower:
            score += 10
        elif "medium" in style_lower:
            score += 8
        elif "short" in style_lower:
            score += 6
        elif "scalp" in style_lower:
            score += 5

    return min(score, 100)


async def send_qualification(update: Update, context: CallbackContext, user_id: int):
    """Send the first qualification question."""
    context.user_data["qualification_step"] = 0
    context.user_data["qualification_answers"] = {}

    step_data = QUALIFICATION_STEPS[0]
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton(opt, callback_data=f"qualify_{user_id}_0_{i}")]
        for i, opt in enumerate(step_data["options"])
    ])

    try:
        await context.bot.send_message(
            chat_id=user_id,
            text=f"🔍 *Quick Qualification*\n\n"
                 f"Help us understand your trading level so we can send you the most relevant content!\n\n"
                 f"{step_data['question']}",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboard,
        )
    except Exception as e:
        logger.warning(f"Could not send qualification to {user_id}: {e}")


async def handle_qualification_callback(update: Update, context: CallbackContext):
    """Handle qualification button clicks."""
    query = update.callback_query
    if not query or not query.data:
        return

    await query.answer()

    data = query.data.split("_")
    if len(data) < 4:
        return

    try:
        user_id = int(data[1])
        step = int(data[2])
        option_index = int(data[3])
    except (ValueError, IndexError):
        return

    user = query.from_user
    if not user or user.id != user_id:
        await query.edit_message_text("❌ This qualification is not for you.")
        return

    step_data = QUALIFICATION_STEPS[step]
    selected_option = step_data["options"][option_index]

    # Store answer
    if "qualification_answers" not in context.user_data:
        context.user_data["qualification_answers"] = {}
    context.user_data["qualification_answers"][step_data["step"]] = selected_option

    # Show selected
    await query.edit_message_text(
        f"✅ *{step_data['question'].split(chr(10))[0]}*\n\nSelected: *{selected_option}*",
        parse_mode=ParseMode.MARKDOWN,
    )

    if step + 1 < len(QUALIFICATION_STEPS):
        # Next question
        next_step = QUALIFICATION_STEPS[step + 1]
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton(opt, callback_data=f"qualify_{user_id}_{step+1}_{i}")]
            for i, opt in enumerate(next_step["options"])
        ])
        await context.bot.send_message(
            chat_id=user_id,
            text=next_step["question"],
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboard,
        )
    else:
        # All done — calculate score
        answers = context.user_data["qualification_answers"]
        platform = answers.get("platform", "")
        experience = answers.get("experience", "")
        balance = answers.get("balance", "")
        style = answers.get("style", "")

        lead_score = calculate_lead_score(platform, experience, balance, style)
        is_vip = db.update_member_qualification(user_id, platform, experience, balance, style, lead_score)

        # Update daily log
        daily = db.get_or_create_daily_log()
        db.update_daily_log(
            members_qualified=daily["members_qualified"] + 1,
            vips_found=daily["vips_found"] + (1 if is_vip else 0),
        )

        # Score message
        if lead_score >= 80:
            score_emoji = "🌟"
            score_msg = "Exceptional trader profile!"
        elif lead_score >= 60:
            score_emoji = "🔥"
            score_msg = "Great profile — you're a serious trader!"
        elif lead_score >= 40:
            score_emoji = "📈"
            score_msg = "Good profile! Keep learning and growing."
        else:
            score_emoji = "🌱"
            score_msg = "Welcome! We have resources to help you grow."

        # Build tags display
        member = db.get_member(user_id)
        tags_display = ""
        if member and member.get("tags"):
            tags = json.loads(member["tags"])
            if tags:
                tags_display = "\n🏷️ Tags: " + " ".join(tags)

        result_text = (
            f"✅ *Qualification Complete!*\n\n"
            f"{score_emoji} *Your Lead Score: {lead_score}/100*\n"
            f"{score_msg}"
            f"{tags_display}\n\n"
            f"🔹 Platform: {platform}\n"
            f"🔹 Experience: {experience}\n"
            f"🔹 Balance: {balance}\n"
            f"🔹 Style: {style}\n\n"
        )

        # Send Quotex affiliate link if applicable
        if "quotex" in platform.lower() and QUOTEX_AFFILIATE_LINK and "YOUR_AFFILIATE_ID" not in QUOTEX_AFFILIATE_LINK:
            result_text += (
                f"🎯 *Since you use Quotex*, here's a special link to get started:\n"
                f"{QUOTEX_AFFILIATE_LINK}\n\n"
            )

        result_text += "🚀 *Get ready for premium signals and analysis in the channel!*"

        await context.bot.send_message(
            chat_id=user_id,
            text=result_text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📈 Go to Channel", url=CHANNEL_LINK)],
            ]),
        )

        # ⚡ VIP Alert to Admin
        if is_vip:
            await notify_admin_vip(context, user_id, platform, balance, lead_score)

        # Clean up
        context.user_data.pop("qualification_step", None)
        context.user_data.pop("qualification_answers", None)


async def notify_admin_vip(context: CallbackContext, user_id: int, platform: str, balance: str, score: int):
    """Send instant VIP alert to admin."""
    member = db.get_member(user_id)
    if not member:
        return

    username = member.get("username") or "No username"
    name = f"{member.get('first_name', '')} {member.get('last_name', '')}".strip() or "Unknown"

    vip_text = (
        f"🟡 *VIP MEMBER DETECTED!*\n\n"
        f"👤 *Name:* {name}\n"
        f"📱 *Username:* @{username}\n"
        f"🆔 *ID:* `{user_id}`\n"
        f"📊 *Platform:* {platform}\n"
        f"💰 *Balance:* {balance}\n"
        f"⭐ *Score:* {score}/100\n\n"
        f"⚡ *Action recommended:* Send personalized welcome / offer\n"
        f"[Open chat](tg://user?id={user_id})"
    )

    await context.bot.send_message(
        chat_id=ADMIN_USER_ID,
        text=vip_text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("💬 Message Member", url=f"tg://user?id={user_id}")],
        ]),
    )


# ===================================================================
#  SECTION 3: BUDGET MANAGEMENT
# ===================================================================

async def deposit_command(update: Update, context: CallbackContext):
    """Log a daily budget deposit — /deposit 50"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    if not context.args:
        await update.message.reply_text(
            "Usage: `/deposit 50` — Log a $50 daily budget deposit\n"
            "Or: `/deposit 50 Sunday budget` — with notes",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    try:
        amount = float(context.args[0])
        notes = " ".join(context.args[1:]) if len(context.args) > 1 else ""
    except ValueError:
        await update.message.reply_text("❌ Invalid amount. Use: `/deposit 50`", parse_mode=ParseMode.MARKDOWN)
        return

    if amount <= 0 or amount > MAX_DAILY_BUDGET * 10:
        await update.message.reply_text(f"❌ Amount must be between $1 and ${MAX_DAILY_BUDGET * 10:.0f}")
        return

    db.deposit_budget(amount, notes)
    budget = db.get_today_budget()

    await update.message.reply_text(
        f"✅ *Budget Deposited!*\n\n"
        f"💰 Amount: *${amount:.2f}*\n"
        f"📅 Today's Total Deposit: *${budget['deposit_amount']:.2f}*\n"
        f"💵 Remaining Today: *${budget['remaining_amount']:.2f}*\n"
        f"{'📝 ' + notes if notes else ''}",
        parse_mode=ParseMode.MARKDOWN,
    )


async def budget_command(update: Update, context: CallbackContext):
    """Show current budget status — /budget"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    today_budget = db.get_today_budget()
    history = db.get_budget_history(days=7)

    total_deposited = sum(h["deposit_amount"] for h in history)
    total_spent = sum(h["spent_amount"] for h in history)

    text = (
        f"📊 *Daily Budget Overview*\n\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"📅 *Today ({today_budget['date']})*\n"
        f"💰 Deposited: *${today_budget['deposit_amount']:.2f}*\n"
        f"💸 Spent: *${today_budget['spent_amount']:.2f}*\n"
        f"💵 Remaining: *${today_budget['remaining_amount']:.2f}*\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"📊 *Last 7 Days Total*\n"
        f"📥 Total Deposited: *${total_deposited:.2f}*\n"
        f"📤 Total Spent: *${total_spent:.2f}*\n"
        f"📈 Utilization: *{((total_spent / total_deposited * 100) if total_deposited > 0 else 0):.1f}%*\n"
    )

    if history:
        text += "\n📋 *Recent Days:*\n"
        for h in history[:5]:
            text += f"  {h['date']}: 💰${h['deposit_amount']:.0f} 💸${h['spent_amount']:.0f} 💵${h['remaining_amount']:.0f}\n"

    text += "\n📌 Use `/deposit <amount>` to add daily budget"

    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)


async def spend_command(update: Update, context: CallbackContext):
    """Log spending — /spend 20 Channel Name"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    if not context.args or len(context.args) < 2:
        await update.message.reply_text(
            "Usage: `/spend 20 Channel Name`\n"
            "Example: `/spend 30 Binance Trading Signals`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    try:
        amount = float(context.args[0])
        notes = " ".join(context.args[1:])
    except ValueError:
        await update.message.reply_text("❌ Invalid amount. Use: `/spend 20 Channel Name`")
        return

    db.spend_budget(amount, notes)

    # Update campaign spending if there's an active campaign matching
    campaigns = db.get_active_campaigns()
    for camp in campaigns:
        new_spent = camp["spent"] + amount
        db.update_campaign(camp["id"], spent=new_spent)

    budget = db.get_today_budget()

    await update.message.reply_text(
        f"✅ *Spending Logged!*\n\n"
        f"💸 Amount: *${amount:.2f}*\n"
        f"📝 For: *{notes}*\n"
        f"💵 Remaining Today: *${budget['remaining_amount']:.2f}*",
        parse_mode=ParseMode.MARKDOWN,
    )


# ===================================================================
#  SECTION 4: CROSS-PROMOTION ENGINE
# ===================================================================

async def suggest_command(update: Update, context: CallbackContext):
    """Show suggested channels for cross-promotion outreach — /suggest"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    channels = load_channel_suggestions()

    # Also get channels from DB that are already suggested
    db_suggested = {d["channel_link"] for d in db.get_suggested_channels()}

    # Filter out already-suggested
    new_channels = [c for c in channels if c["link"] not in db_suggested]

    if not new_channels:
        # Check if there are still pending deals
        deals = db.get_deals()
        pending = [d for d in deals if d["status"] in ("suggested", "contacted", "negotiating")]
        if pending:
            await update.message.reply_text(
                f"You've explored all channels in our database.\n"
                f"You have {len(pending)} pending deals to follow up on.\n"
                f"Use `/deals` to see them.",
                parse_mode=ParseMode.MARKDOWN,
            )
        else:
            await update.message.reply_text(
                "✨ All channels have been suggested! Check back later for updates.\n"
                "Use `/deals` to see your current deals.",
                parse_mode=ParseMode.MARKDOWN,
            )
        return

    # Show top new suggestions (max 5 at a time)
    show = new_channels[:5]

    text = (
        "🎯 *Channel Outreach Suggestions*\n\n"
        "Here are trading channels that match your niche.\n"
        "*How it works:*\n"
        "1️⃣ I'll generate a custom outreach message for you\n"
        "2️⃣ You copy-paste it to the channel admin (manually)\n"
        "3️⃣ You tell me the result using `/deals add`\n"
        "4️⃣ I track the deal and manage posting schedule\n\n"
        "👇 *Suggested channels:*\n"
    )

    for i, ch in enumerate(show):
        member_count = ch.get("members", 0)
        text += (
            f"\n{i+1}. *{ch['name']}*\n"
            f"   👥 {fmt_num(member_count)} members | 🏷️ {ch.get('category', 'trading')}\n"
            f"   🔗 {ch['link']}\n"
        )

    # Add buttons for each channel
    keyboard = []
    for i, ch in enumerate(show[:5]):
        keyboard.append([
            InlineKeyboardButton(
                f"📋 #{i+1} {ch['name'][:20]}",
                callback_data=f"outreach_{i}",
            )
        ])

    # Store channels in user_data for callback
    context.user_data["pending_suggestions"] = show

    await update.message.reply_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=InlineKeyboardMarkup(keyboard) if keyboard else None,
    )


async def handle_outreach_callback(update: Update, context: CallbackContext):
    """Handle outreach suggestion selection."""
    query = update.callback_query
    if not query or not query.data:
        return

    await query.answer()

    try:
        index = int(query.data.split("_")[1])
    except (ValueError, IndexError):
        return

    suggestions = context.user_data.get("pending_suggestions", [])
    if index >= len(suggestions):
        await query.edit_message_text("❌ Suggestion expired. Run `/suggest` again.")
        return

    channel = suggestions[index]

    # Add to database
    db.add_channel(
        channel["name"], channel["link"],
        channel.get("members", 0),
        channel.get("category", ""),
        channel.get("contact", ""),
        status="suggested",
    )

    # Generate outreach template
    our_members = db.get_member_stats()["total"] or 0

    outreach_text = (
        f"📋 *Outreach Template for {channel['name']}*\n\n"
        f"👥 *Channel:* {channel['name']}\n"
        f"🔗 *Link:* {channel['link']}\n"
        f"📊 *Members:* {fmt_num(channel.get('members', 0))}\n\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"📝 *Message to send to admin:*\n\n"
        f"```"
        f"👋 Hello! I run Legacy Trading, a binary options trading "
        f"channel focused on market structure and price action.\n\n"
        f"We have {fmt_num(max(our_members, 1))} engaged members and "
        f"I'm looking for cross-promotion with quality trading channels.\n\n"
        f"Here's my proposal:\n"
        f"🔹 We post about your channel to our audience\n"
        f"🔹 You post about our channel to your audience\n"
        f"🔹 No cost — just mutual growth!\n\n"
        f"Our channel: {CHANNEL_LINK}\n\n"
        f"Would you be interested? Let me know! 🚀"
        f"```\n\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"✅ *After you send the message, tell me the result:*\n"
        f"• `/deal accept {channel['name'].replace(' ', '_')}` — They said yes!\n"
        f"• `/deal reject {channel['name'].replace(' ', '_')}` — They said no\n"
        f"• `/deal pending {channel['name'].replace(' ', '_')}` — Waiting for reply\n\n"
        f"I'll track everything and remind you to follow up!"
    )

    await query.edit_message_text(outreach_text, parse_mode=ParseMode.MARKDOWN)


async def deal_command(update: Update, context: CallbackContext):
    """Manage cross-promotion deals — /deal <action> <name>"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    if not context.args or len(context.args) < 2:
        await update.message.reply_text(
            "Usage:\n"
            "`/deal accept Channel_Name` — Mark deal as accepted\n"
            "`/deal reject Channel_Name` — Mark deal as rejected\n"
            "`/deal pending Channel_Name` — Mark as waiting\n"
            "`/deal post Channel_Name` — Log a successful post exchange",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    action = context.args[0].lower()
    channel_name = " ".join(context.args[1:]).replace("_", " ")

    deals = db.get_deals()
    deal = None
    for d in deals:
        if channel_name.lower() in d["channel_name"].lower():
            deal = d
            break

    if not deal:
        await update.message.reply_text(f"❌ No deal found for '{channel_name}'. Use `/suggest` to find channels.")
        return

    if action == "accept":
        db.update_deal(deal["id"], status="active", last_contacted=datetime.now().isoformat())
        await update.message.reply_text(
            f"✅ *Deal Accepted!*\n\n"
            f"*{deal['channel_name']}*\n"
            f"Status: Active 🟢\n\n"
            f"📌 *Next steps:*\n"
            f"1. Agree on post format & timing with the admin\n"
            f"2. Use `/post` to schedule your cross-promotion post\n"
            f"3. Use `/deal post {channel_name}` to log each post exchange",
            parse_mode=ParseMode.MARKDOWN,
        )

    elif action == "reject":
        db.update_deal(deal["id"], status="rejected", last_contacted=datetime.now().isoformat())
        await update.message.reply_text(f"❌ Deal with *{deal['channel_name']}* marked as rejected.", parse_mode=ParseMode.MARKDOWN)

    elif action == "pending":
        db.update_deal(deal["id"], status="contacted", last_contacted=datetime.now().isoformat())
        await update.message.reply_text(
            f"⏳ Deal with *{deal['channel_name']}* marked as waiting.\n"
            f"I'll remind you to follow up in {FOLLOW_UP_HOURS}h if no response.",
            parse_mode=ParseMode.MARKDOWN,
        )

    elif action == "post":
        posts_done = (deal.get("posts_done") or 0) + 1
        posts_agreed = deal.get("posts_agreed") or 1
        db.update_deal(deal["id"], posts_done=posts_done)
        status = "active" if posts_done < posts_agreed else "completed"
        if posts_done >= posts_agreed:
            db.update_deal(deal["id"], status=status)

        msg = f"✅ Post logged! *{deal['channel_name']}* — {posts_done}/{posts_agreed} posts done."
        if posts_done >= posts_agreed:
            msg += "\n🎉 Deal complete! Marked as completed."
        await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)

    else:
        await update.message.reply_text(f"❌ Unknown action: {action}. Use: accept, reject, pending, post")


async def deals_command(update: Update, context: CallbackContext):
    """View all cross-promotion deals — /deals"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    deals = db.get_deals()

    if not deals:
        await update.message.reply_text(
            "📭 No cross-promotion deals yet.\n"
            "Use `/suggest` to find channels to partner with!",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    # Group by status
    status_emojis = {
        "active": "🟢",
        "suggested": "💡",
        "contacted": "⏳",
        "negotiating": "🤝",
        "completed": "✅",
        "rejected": "❌",
    }

    text = "📊 *Cross-Promotion Deals*\n\n"

    for status in ["active", "negotiating", "contacted", "suggested", "completed", "rejected"]:
        status_deals = [d for d in deals if d["status"] == status]
        if not status_deals:
            continue

        emoji = status_emojis.get(status, "📌")
        text += f"{emoji} *{status.upper()}* ({len(status_deals)})\n"
        for d in status_deals[:5]:  # Show max 5 per status
            members_gained = d.get("members_gained") or 0
            qualified = d.get("qualified_leads") or 0
            posts = f"📝 {d.get('posts_done') or 0}/{d.get('posts_agreed') or 1} posts"
            text += (
                f"  • *{d['channel_name']}* — 👥 {fmt_num(d.get('member_count') or 0)} members\n"
                f"    {posts} | 📈 +{members_gained} members | ⭐ +{qualified} qualified\n"
            )
        text += "\n"

    text += "━━━━━━━━━━━━━━━━━━━\n"
    text += "📌 `/deal accept <name>` | `/deal reject <name>`\n"
    text += "📌 `/deal post <name>` — Log a post exchange"

    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)


# ===================================================================
#  SECTION 5: AD TRACKING COMMANDS
# ===================================================================

async def adlink_command(update: Update, context: CallbackContext):
    """Generate a tracking link for ads — /adlink <platform> <campaign>"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    platform = context.args[0].lower() if context.args else "facebook"
    campaign = " ".join(context.args[1:]).replace(" ", "_") if len(context.args) > 1 else "default"

    # Generate the tracking link with UTM params
    tracking_link = f"https://t.me/{context.bot.username}?start=ad_{campaign}"

    # If the landing page is configured, use it as the bridge
    if LANDING_PAGE_URL:
        utm_link = (
            f"{LANDING_PAGE_URL}?utm_source={platform}"
            f"&utm_medium=paid&utm_campaign={campaign}"
            f"&utm_content=ad1"
        )
    else:
        utm_link = tracking_link

    text = (
        f"📢 *Ad Tracking Link Generated*\n\n"
        f"🎯 Platform: *{platform}*\n"
        f"📋 Campaign: *{campaign}*\n\n"
        f"🔗 *Use this link in your ads:*\n"
        f"`{utm_link}`\n\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"📌 *Next steps:*\n"
        f"1️⃣ Paste this link in Facebook Ads Manager as the destination\n"
        f"2️⃣ Log your ad performance: `/adlog impressions clicks landings joins cost`\n"
        f"3️⃣ Track results: `/adtrack`\n"
        f"4️⃣ Log daily budget: `/deposit <amount>`\n\n"
        f"💡 *Example:* `/adlog 5000 200 50 25 30`\n"
        f"(5000 impressions, 200 clicks, 50 landings, 25 joins, $30 cost)"
    )

    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)


async def adlog_command(update: Update, context: CallbackContext):
    """Log ad performance — /adlog impressions clicks landings joins cost [platform] [campaign]"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    if len(context.args) < 5:
        await update.message.reply_text(
            "📊 *Log Ad Performance*\n\n"
            "Usage: `/adlog impressions clicks landings joins cost [platform] [campaign]`\n\n"
            "Example: `/adlog 5000 200 50 25 30 facebook march_growth`\n"
            "➡️ 5000 impressions, 200 clicks, 50 landings, 25 joins, $30 cost\n\n"
            "Leave platform/campaign blank for previous values.",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    try:
        impressions = int(context.args[0])
        clicks = int(context.args[1])
        landings = int(context.args[2])
        joins = int(context.args[3])
        cost = float(context.args[4])
        platform = context.args[5] if len(context.args) > 5 else "facebook"
        campaign = context.args[6] if len(context.args) > 6 else "default"
    except ValueError:
        await update.message.reply_text("❌ Invalid numbers. Use: `/adlog 5000 200 50 25 30`", parse_mode=ParseMode.MARKDOWN)
        return

    # Calculate metrics
    ctr = (clicks / impressions * 100) if impressions > 0 else 0
    landing_rate = (landings / clicks * 100) if clicks > 0 else 0
    conversion_rate = (joins / landings * 100) if landings > 0 else 0
    cost_per_join = cost / joins if joins > 0 else 0

    # Log to database
    db.log_ad_performance(
        platform=platform,
        campaign_name=campaign,
        impressions=impressions,
        clicks=clicks,
        landings=landings,
        joins=joins,
        cost=cost,
    )

    # Update campaign if it matches
    campaigns = db.get_active_campaigns()
    for c in campaigns:
        if campaign.lower() in c["name"].lower():
            new_gained = (c.get("members_gained") or 0) + joins
            new_spent = (c.get("spent") or 0) + cost
            db.update_campaign(c["id"], members_gained=new_gained, spent=new_spent)

    text = (
        f"📊 *Ad Performance Logged*\n\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"🎯 *{platform}* — *{campaign}*\n\n"
        f"📈 *Funnel Metrics:*\n"
        f"👁️ Impressions: *{fmt_num(impressions)}*\n"
        f"🖱️ Clicks: *{fmt_num(clicks)}* (CTR: {ctr:.2f}%)\n"
        f"🌐 Landings: *{fmt_num(landings)}* ({landing_rate:.1f}% landing rate)\n"
        f"👥 Joins: *{fmt_num(joins)}* (Conv: {conversion_rate:.1f}%)\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"💰 *Costs:*\n"
        f"💵 Total Spent: *${cost:.2f}*\n"
        f"💎 Cost Per Join: *${cost_per_join:.2f}*\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"📌 Check full dashboard: `/adtrack`"
    )

    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)


async def adtrack_command(update: Update, context: CallbackContext):
    """View ad performance dashboard — /adtrack [days]"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    days = 7
    if context.args:
        try:
            days = min(int(context.args[0]), 90)
        except ValueError:
            pass

    ad_summary = db.get_ad_summary(days=days)
    recent = db.get_ad_performance(days=days)

    text = f"📊 *Ad Performance Dashboard* (Last {days} days)\n\n"

    if not ad_summary:
        text += "📭 No ad data logged yet.\n"
        text += "Use `/adlog impressions clicks landings joins cost platform campaign` to start tracking!"
        await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)
        return

    total_impressions = sum(r.get("total_impressions", 0) for r in ad_summary)
    total_clicks = sum(r.get("total_clicks", 0) for r in ad_summary)
    total_joins = sum(r.get("total_joins", 0) for r in ad_summary)
    total_qualified = sum(r.get("total_qualified", 0) for r in ad_summary)
    total_vips = sum(r.get("total_vips", 0) for r in ad_summary)
    total_cost = sum(r.get("total_cost", 0) for r in ad_summary)

    overall_ctr = (total_clicks / total_impressions * 100) if total_impressions > 0 else 0
    overall_cpj = total_cost / total_joins if total_joins > 0 else 0
    qual_rate = (total_qualified / total_joins * 100) if total_joins > 0 else 0

    text += (
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"📈 *Overall Performance*\n"
        f"👁️ Total Impressions: *{fmt_num(total_impressions)}*\n"
        f"🖱️ Total Clicks: *{fmt_num(total_clicks)}* (CTR: {overall_ctr:.2f}%)\n"
        f"👥 Total Joins: *{fmt_num(total_joins)}*\n"
        f"⭐ Qualified: *{fmt_num(total_qualified)}* ({qual_rate:.1f}% of joins)\n"
        f"🟡 VIPs: *{fmt_num(total_vips)}*\n"
        f"💰 Total Cost: *${total_cost:.2f}*\n"
        f"💎 Cost Per Join: *${overall_cpj:.2f}*\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
    )

    # Per-platform breakdown
    text += "📱 *By Platform*\n"
    for r in ad_summary:
        p_imp = r.get("total_impressions", 0)
        p_clicks = r.get("total_clicks", 0)
        p_joins = r.get("total_joins", 0)
        p_cost = r.get("total_cost", 0)
        p_ctr = (p_clicks / p_imp * 100) if p_imp > 0 else 0
        p_cpj = p_cost / p_joins if p_joins > 0 else 0
        p_qual = r.get("total_qualified", 0)
        p_vips = r.get("total_vips", 0)

        text += (
            f"\n🎯 *{r['platform']}*\n"
            f"   👁️ {fmt_num(p_imp)} imps | 🖱️ {fmt_num(p_clicks)} clicks ({p_ctr:.1f}% CTR)\n"
            f"   👥 +{fmt_num(p_joins)} joins | ⭐ +{p_qual} qualified | 🟡 +{p_vips} VIPs\n"
            f"   💰 ${p_cost:.2f} | 💎 ${p_cpj:.2f}/join\n"
        )

    # Recent activity
    if recent:
        text += "\n📋 *Recent Activity*\n"
        for r in recent[:10]:
            text += f"  {r['date']} | *{r['platform']}* | 👁️ {fmt_num(r['impressions'])} | 👥 +{r['joins']} | 💰 ${r['cost']:.0f}\n"

    text += "\n━━━━━━━━━━━━━━━━━━━\n"
    text += "📌 `/adlog impressions clicks landings joins cost platform campaign`\n"
    text += "📌 `/adlink facebook campaign_name` — Get tracking link"

    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)


# ===================================================================
#  SECTION 6: CAMPAIGN MANAGEMENT
# ===================================================================

async def campaigns_command(update: Update, context: CallbackContext):
    """View all campaigns — /campaigns"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    campaigns = db.get_campaigns()

    if not campaigns:
        await update.message.reply_text(
            "📊 *No campaigns yet.*\n\n"
            "Use `/campaign create <name> <budget> <target>` to start one!\n"
            "Example: `/campaign create \"March Growth\" 300 100`\n"
            "(Budget $300, target 100 new members)",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    text = "📊 *Campaign Overview*\n\n"

    active = [c for c in campaigns if c["status"] == "active"]
    completed = [c for c in campaigns if c["status"] == "completed"]

    text += f"🟢 *Active:* {len(active)} | ✅ *Completed:* {len(completed)}\n\n"

    for camp in campaigns[:10]:
        emoji = "🟢" if camp["status"] == "active" else "✅" if camp["status"] == "completed" else "⏸️"
        budget = camp.get("budget") or 0
        spent = camp.get("spent") or 0
        gained = camp.get("members_gained") or 0
        qualified = camp.get("qualified_leads") or 0
        vips = camp.get("vips_gained") or 0
        roi = ((gained / spent * 100) if spent > 0 else 0)
        cost_per = (spent / gained if gained > 0 else 0)

        text += (
            f"\n{emoji} *{camp['name']}*\n"
            f"   💰 ${spent:.0f}/ ${budget:.0f} | 📈 +{gained} members\n"
            f"   ⭐ +{qualified} qualified | 🟡 +{vips} VIPs\n"
            f"   💵 Cost/member: ${cost_per:.2f} | ROI: {roi:.0f}%\n"
        )

    text += "\n━━━━━━━━━━━━━━━━━━━\n"
    text += "📌 `/campaign create <name> <budget> <target>` — New campaign\n"
    text += "📌 `/campaign end <name>` — End a campaign\n"
    text += "📌 `/campaign stats <name>` — Detailed stats"

    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)


async def campaign_command(update: Update, context: CallbackContext):
    """Manage individual campaigns — /campaign <action> ..."""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    if not context.args:
        await update.message.reply_text(
            "Usage:\n"
            "`/campaign create \"Name\" budget target` — Create\n"
            "`/campaign end \"Name\"` — End campaign\n"
            "`/campaign stats \"Name\"` — Detailed stats",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    action = context.args[0].lower()
    rest = context.args[1:]

    if action == "create":
        if len(rest) < 3:
            await update.message.reply_text(
                "Usage: `/campaign create \"Campaign Name\" 300 100`\n"
                "(Name, budget in USD, target members)",
                parse_mode=ParseMode.MARKDOWN,
            )
            return

        # Parse name (may be quoted)
        name = rest[0]
        if name.startswith('"'):
            # Find closing quote
            all_parts = " ".join(rest)
            match = __import__('re').match(r'"([^"]+)"\s+(\d+\.?\d*)\s+(\d+)', all_parts)
            if match:
                name = match.group(1)
                budget = float(match.group(2))
                target = int(match.group(3))
            else:
                await update.message.reply_text("❌ Could not parse. Use: `/campaign create \"Name\" 300 100`")
                return
        else:
            try:
                budget = float(rest[1])
                target = int(rest[2])
            except (ValueError, IndexError):
                await update.message.reply_text("❌ Invalid format. Use: `/campaign create \"Name\" 300 100`")
                return

        camp_id = db.create_campaign(name, "manual", budget, target)
        await update.message.reply_text(
            f"✅ *Campaign Created!*\n\n"
            f"📌 *{name}*\n"
            f"💰 Budget: *${budget:.0f}*\n"
            f"🎯 Target: *{fmt_num(target)} members*\n"
            f"🆔 ID: `{camp_id}`\n\n"
            f"The bot will track this campaign automatically.\n"
            f"Use `/spend <amount> {name}` to log spending.",
            parse_mode=ParseMode.MARKDOWN,
        )

    elif action == "end":
        name = " ".join(rest)
        campaigns = db.get_campaigns(status="active")
        for c in campaigns:
            if name.lower() in c["name"].lower():
                db.update_campaign(c["id"], status="completed", end_date=date.today().isoformat())
                await update.message.reply_text(
                    f"✅ Campaign *{c['name']}* ended.\n"
                    f"📈 Members gained: {c.get('members_gained') or 0}\n"
                    f"💰 Total spent: ${c.get('spent') or 0:.2f}",
                    parse_mode=ParseMode.MARKDOWN,
                )
                return
        await update.message.reply_text(f"❌ No active campaign found matching '{name}'")

    elif action == "stats":
        name = " ".join(rest)
        campaigns = db.get_campaigns()
        for c in campaigns:
            if name.lower() in c["name"].lower():
                budget = c.get("budget") or 0
                spent = c.get("spent") or 0
                gained = c.get("members_gained") or 0
                qualified = c.get("qualified_leads") or 0
                vips = c.get("vips_gained") or 0
                target = c.get("target_members") or 0

                progress = (gained / target * 100) if target > 0 else 0
                cost_per = (spent / gained if gained > 0 else 0)
                roi = ((gained / spent * 100) if spent > 0 else 0)

                text = (
                    f"📊 *Campaign: {c['name']}*\n\n"
                    f"📅 Started: {c.get('start_date', 'N/A')}\n"
                    f"📌 Status: *{c['status'].upper()}*\n\n"
                    f"💰 Budget: *${spent:.0f} / ${budget:.0f}*\n"
                    f"🎯 Target: *{fmt_num(gained)} / {fmt_num(target)}* ({progress:.0f}%)\n"
                    f"⭐ Qualified Leads: *{qualified}*\n"
                    f"🟡 VIPs Gained: *{vips}*\n"
                    f"💵 Cost/Member: *${cost_per:.2f}*\n"
                    f"📈 ROI: *{roi:.0f}%*\n\n"
                )

                if c.get("status") == "active":
                    text += "📌 End with: `/campaign end \"{name}\"`".format(name=c["name"])

                await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)
                return
        await update.message.reply_text(f"❌ No campaign found matching '{name}'")

    else:
        await update.message.reply_text("❌ Unknown action. Use: create, end, stats")


# ===================================================================
#  SECTION 6: MEMBER ANALYTICS & LEAD VIEWING
# ===================================================================

async def stats_command(update: Update, context: CallbackContext):
    """Full channel statistics — /stats"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    stats = db.get_member_stats()
    budget = db.get_today_budget()
    sources = db.get_members_by_source()
    daily_logs = db.get_daily_logs(days=7)

    text = (
        f"📊 *Legacy Trading — Analytics*\n\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"👥 *Member Overview*\n"
        f"Total Members: *{fmt_num(stats['total'])}*\n"
        f"⭐ Qualified: *{fmt_num(stats['qualified'])}* ({((stats['qualified']/max(stats['total'],1))*100):.0f}%)\n"
        f"🟡 VIP ($5k+): *{fmt_num(stats['vips'])}*\n"
        f"🔵 Quotex Users: *{fmt_num(stats['quotex_users'])}*\n"
        f"📈 Avg Lead Score: *{stats['avg_lead_score']}/100*\n"
        f"📅 Joined Today: *+{stats['joined_today']}*\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"💰 *Budget Today*\n"
        f"Deposited: *${budget['deposit_amount']:.2f}*\n"
        f"Spent: *${budget['spent_amount']:.2f}*\n"
        f"Remaining: *${budget['remaining_amount']:.2f}*\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"📱 *Member Sources*\n"
    )

    for source, count in sorted(sources.items(), key=lambda x: x[1], reverse=True):
        emoji = {"direct": "🔗", "referral": "👥", "ad": "📢", "cross_promo": "🔄", "campaign": "🎯"}.get(source, "📌")
        text += f"  {emoji} {source}: {fmt_num(count)}\n"

    if daily_logs:
        text += "\n📋 *Last 7 Days Activity*\n"
        for log in daily_logs[:7]:
            text += f"  {log['date']}: +{log['members_joined']} joined, +{log['members_qualified']} qualified\n"

    text += "\n━━━━━━━━━━━━━━━━━━━\n"
    text += "📌 `/leads` — View top qualified leads\n"
    text += "📌 `/vipleads` — View VIP leads\n"
    text += "📌 `/sources` — Source breakdown"

    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)


async def leads_command(update: Update, context: CallbackContext):
    """View top qualified leads — /leads or /vipleads"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    # Check if called as /vipleads
    is_vip = context.args and context.args[0] == "vip" if context.args else False

    if is_vip:
        leads = db.get_qualified_leads(limit=15, vip_only=True)
        title = "🟡 *VIP Leads (Balance $5k+)*\n"
        empty_msg = "No VIP members found yet. They'll appear here when high-balance users join!"
    else:
        leads = db.get_qualified_leads(limit=20, min_score=MIN_LEAD_SCORE)
        title = "⭐ *Qualified Leads (Score 50+)*\n"
        empty_msg = "No qualified leads yet. New members will be screened automatically!"

    if not leads:
        await update.message.reply_text(empty_msg, parse_mode=ParseMode.MARKDOWN)
        return

    text = title
    text += f"Total: {len(leads)} high-quality members\n\n"

    for i, m in enumerate(leads[:15], 1):
        name = m.get("first_name", "Unknown") or "Unknown"
        username = f"@{m['username']}" if m.get("username") else f"`{m['user_id']}`"
        score = m.get("lead_score") or 0
        platform = m.get("platform") or "—"
        balance = m.get("balance_range") or "—"
        tags = json.loads(m.get("tags") or "[]")

        tag_str = " ".join(tags[:3]) if tags else ""
        vip_badge = "🟡 " if m.get("is_vip") else ""

        text += (
            f"\n{i}. {vip_badge}*{name}* ({username})\n"
            f"   Score: *{score}/100* | 📊 {platform} | 💰 {balance}\n"
            f"   {tag_str}\n"
        )

    text += "\n━━━━━━━━━━━━━━━━━━━\n"
    text += "📌 `/vipleads` — View only VIP leads (balance > $5k)"

    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)


async def vipleads_command(update: Update, context: CallbackContext):
    """View VIP leads only — /vipleads"""
    context.args = ["vip"]
    await leads_command(update, context)


async def sources_command(update: Update, context: CallbackContext):
    """Show member source breakdown — /sources"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    sources = db.get_members_by_source()
    stats = db.get_member_stats()

    text = "📱 *Member Source Breakdown*\n\n"
    text += f"Total Members: {fmt_num(stats['total'])}\n\n"

    source_info = {
        "direct": {"emoji": "🔗", "desc": "Direct link / organic"},
        "referral": {"emoji": "👥", "desc": "Member referrals"},
        "ad": {"emoji": "📢", "desc": "Paid advertisements"},
        "cross_promo": {"emoji": "🔄", "desc": "Cross-promotion partners"},
        "campaign": {"emoji": "🎯", "desc": "Targeted campaigns"},
    }

    for source, count in sorted(sources.items(), key=lambda x: x[1], reverse=True):
        info = source_info.get(source, {"emoji": "📌", "desc": source})
        pct = (count / stats["total"] * 100) if stats["total"] > 0 else 0
        bar_length = int(pct / 5)
        bar = "█" * bar_length + "░" * (20 - bar_length)
        text += f"{info['emoji']} *{source}* — {fmt_num(count)} ({pct:.0f}%)\n"
        text += f"   {bar}\n"
        text += f"   {info['desc']}\n\n"

    text += "━━━━━━━━━━━━━━━━━━━\n"
    text += "Best source: *{}* with {} members".format(
        max(sources, key=sources.get) if sources else "N/A",
        fmt_num(max(sources.values())) if sources else 0,
    )

    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)


# ===================================================================
#  SECTION 7: REFERRAL SYSTEM
# ===================================================================

async def referral_command(update: Update, context: CallbackContext):
    """Get your referral link — /referral"""
    user = update.effective_user
    if not user:
        return

    bot_username = context.bot.username
    ref_link = f"https://t.me/{bot_username}?start=ref_{user.id}"

    # Get member stats
    member = db.get_member(user.id)
    ref_count = member.get("referral_count", 0) if member else 0

    text = (
        f"👥 *Your Referral Link*\n\n"
        f"Share this link with other traders:\n"
        f"`{ref_link}`\n\n"
        f"📊 *Your referrals:* {ref_count}\n\n"
        f"💡 *Tip:* Post this link in trading groups and forums!\n"
        f"The more quality traders you refer, the stronger our community! 🚀"
    )

    await update.message.reply_text(
        text,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("📤 Share Referral Link", url=f"https://t.me/share/url?url={ref_link}&text=Join%20Legacy%20Trading%20-%20premium%20binary%20options%20signals%20and%20analysis!%20%F0%9F%9A%80")],
        ]),
    )


async def topreferrers_command(update: Update, context: CallbackContext):
    """Show top referrers — /topreferrers"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    referrers = db.get_top_referrers(limit=10)

    if not referrers:
        await update.message.reply_text("No referrals yet. Share your referral link to start!")
        return

    text = "🏆 *Top Referrers Leaderboard*\n\n"
    for i, r in enumerate(referrers, 1):
        name = r.get("first_name", "Unknown") or "Unknown"
        username = f"@{r['username']}" if r.get("username") else f"ID: {r['user_id']}"
        medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(i, f"{i}.")
        text += f"{medal} *{name}* ({username}) — {r['referral_count']} referrals\n"

    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)


# ===================================================================
#  SECTION 8: AUTO CONTENT & SCHEDULING
# ===================================================================

async def post_command(update: Update, context: CallbackContext):
    """Schedule or send a post — /post <content>"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    if not context.args:
        await update.message.reply_text(
            "Usage:\n"
            "`/post Your message here` — Send to channel immediately\n"
            "`/post schedule HH:MM Your message` — Schedule for later\n\n"
            "You can use *bold*, _italic_, and `code` formatting.",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    text = " ".join(context.args)

    if text.lower().startswith("schedule "):
        # Scheduled post
        parts = text.split(" ", 2)
        if len(parts) < 3:
            await update.message.reply_text("❌ Usage: `/post schedule HH:MM Your message`")
            return
        time_str = parts[1]
        content = parts[2]

        # Validate time format
        try:
            datetime.strptime(time_str, "%H:%M")
        except ValueError:
            await update.message.reply_text("❌ Invalid time format. Use HH:MM (24h format).")
            return

        # Store in DB
        with db.get_connection() as conn:
                conn.execute(
                    "INSERT INTO content_schedule (content, post_type, scheduled_time) VALUES (?, 'custom', ?)",
                    (content, time_str),
                )

        await update.message.reply_text(
            f"✅ *Post Scheduled!*\n"
            f"⏰ Time: *{time_str}*\n"
            f"📝 Preview: {content[:100]}{'...' if len(content) > 100 else ''}",
            parse_mode=ParseMode.MARKDOWN,
        )
    else:
        # Send immediately
        try:
            await context.bot.send_message(
                chat_id=CHANNEL_LINK if CHANNEL_LINK.startswith("@") else f"@{CHANNEL_USERNAME}" if CHANNEL_USERNAME.startswith("@") else CHANNEL_USERNAME,
                text=text,
                parse_mode=ParseMode.MARKDOWN,
            )
            await update.message.reply_text("✅ *Post sent to channel!*", parse_mode=ParseMode.MARKDOWN)
        except Exception as e:
            await update.message.reply_text(f"❌ Failed to send: {e}")


async def schedule_command(update: Update, context: CallbackContext):
    """View current content schedule — /schedule"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    content = db.get_all_scheduled_content()

    if not content:
        await update.message.reply_text("No scheduled content. The bot has default daily posts configured.")
        return

    text = "📅 *Content Schedule*\n\n"

    day_types = {"all": "Daily", "weekdays": "Mon-Fri", "weekends": "Weekends"}

    for c in content[:15]:
        active = "🟢" if c["is_active"] else "🔴"
        days = day_types.get(c.get("days", "all"), c.get("days", "all"))
        text += f"{active} *{c['scheduled_time']}* — {days}\n"
        text += f"   {c.get('title', c.get('post_type', 'Content'))[:60]}\n"

    text += "\n📌 `/post schedule HH:MM message` — Add custom post"

    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN)


# ===================================================================
#  SECTION 9: QUALIFY / TAG MANUAL COMMANDS
# ===================================================================

async def qualify_command(update: Update, context: CallbackContext):
    """Manually trigger qualification for a user — /qualify <user_id>"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    if not context.args:
        await update.message.reply_text("Usage: `/qualify <user_id>`", parse_mode=ParseMode.MARKDOWN)
        return

    try:
        user_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ Invalid user ID.")
        return

    # Check member exists
    member = db.get_member(user_id)
    if not member:
        await update.message.reply_text(f"❌ Member {user_id} not found in database.")
        return

    await send_qualification(update, context, user_id)
    await update.message.reply_text(f"✅ Qualification sent to user `{user_id}`", parse_mode=ParseMode.MARKDOWN)


async def tag_command(update: Update, context: CallbackContext):
    """Manually tag a member — /tag <user_id> <tag>"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    if len(context.args) < 2:
        await update.message.reply_text(
            "Usage: `/tag <user_id> <tag>`\n"
            "Example: `/tag 123456789 HighValue`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    try:
        user_id = int(context.args[0])
        tag = " ".join(context.args[1:])
    except ValueError:
        await update.message.reply_text("❌ Invalid user ID.")
        return

    member = db.get_member(user_id)
    if not member:
        await update.message.reply_text(f"❌ Member {user_id} not found.")
        return

    current_tags = json.loads(member.get("tags") or "[]")
    if tag not in current_tags:
        current_tags.append(tag)
        with db.get_connection() as conn:
            conn.execute("UPDATE members SET tags=? WHERE user_id=?", (json.dumps(current_tags), user_id))

    await update.message.reply_text(
        f"✅ Tagged `{user_id}` with *{tag}*\n"
        f"Current tags: {' '.join(current_tags)}",
        parse_mode=ParseMode.MARKDOWN,
    )


# ===================================================================
#  SECTION 10: BROADCAST & CLEANUP
# ===================================================================

async def broadcast_command(update: Update, context: CallbackContext):
    """Broadcast message to all members — /broadcast <message>"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    if not context.args:
        await update.message.reply_text(
            "⚠️ *This will send a message to ALL members.*\n\n"
            "Usage: `/broadcast Your message here`\n\n"
            "Use with caution — don't spam your members!",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    msg_text = " ".join(context.args)

    await update.message.reply_text(
        "📤 *Broadcasting...* This may take a while.\n"
        "I'll notify you when it's done.",
        parse_mode=ParseMode.MARKDOWN,
    )

    # Get all member IDs
    with db.get_connection() as conn:
            rows = conn.execute("SELECT user_id FROM members").fetchall()

    sent = 0
    failed = 0
    for row in rows:
        try:
            await context.bot.send_message(
                chat_id=row[0],
                text=msg_text,
                parse_mode=ParseMode.MARKDOWN,
            )
            sent += 1
            await asyncio.sleep(0.05)  # Rate limiting
        except Exception:
            failed += 1

    await update.message.reply_text(
        f"✅ *Broadcast Complete*\n\n"
        f"📤 Sent: *{sent}*\n"
        f"❌ Failed: *{failed}*\n"
        f"👥 Total: *{sent + failed}*",
        parse_mode=ParseMode.MARKDOWN,
    )


async def cleanup_command(update: Update, context: CallbackContext):
    """Clean up inactive members — /cleanup [days]"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    days = 90
    if context.args:
        try:
            days = int(context.args[0])
        except ValueError:
            pass

    await update.message.reply_text(
        f"🧹 *Cleanup Report*\n\n"
        f"Members inactive for {days}+ days will be marked.\n"
        f"(Auto-removal not implemented — review manually.)\n\n"
        f"Use `/stats` to see active vs inactive members.",
        parse_mode=ParseMode.MARKDOWN,
    )


# ===================================================================
#  SECTION 11: POLL & CHALLENGE (Engagement)
# ===================================================================

async def poll_command(update: Update, context: CallbackContext):
    """Create a poll in the channel — /poll Question | Option1 | Option2 ..."""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    if not context.args or "|" not in " ".join(context.args):
        await update.message.reply_text(
            "Usage: `/poll Question? | Option1 | Option2 | Option3`\n"
            "Example: `/poll What's your favorite timeframe? | 1 min | 5 min | 15 min | 1 hour`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    full_text = " ".join(context.args)
    parts = [p.strip() for p in full_text.split("|")]

    if len(parts) < 3:
        await update.message.reply_text("❌ Need at least 1 question and 2 options.")
        return

    question = parts[0]
    options = parts[1:]

    if len(options) > 10:
        options = options[:10]

    try:
        await context.bot.send_poll(
            chat_id=CHANNEL_USERNAME if CHANNEL_USERNAME.startswith("@") else f"@{CHANNEL_USERNAME}",
            question=question,
            options=options,
            is_anonymous=False,
            allows_multiple_answers=False,
        )
        await update.message.reply_text("✅ *Poll posted to channel!*", parse_mode=ParseMode.MARKDOWN)
    except Exception as e:
        await update.message.reply_text(f"❌ Failed: {e}")


async def challenge_command(update: Update, context: CallbackContext):
    """Start a trading challenge — /challenge <name> <duration_days>"""
    if not is_admin(update):
        await update.message.reply_text("❌ Admin only command.")
        return

    if len(context.args) < 2:
        await update.message.reply_text(
            "Usage: `/challenge \"Challenge Name\" 7`\n"
            "Example: `/challenge \"50% Growth Challenge\" 7`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    name = context.args[0]
    if name.startswith('"'):
        match = __import__('re').match(r'"([^"]+)"\s+(\d+)', " ".join(context.args))
        if match:
            name = match.group(1)
            days = int(match.group(2))
        else:
            await update.message.reply_text("❌ Could not parse. Use: `/challenge \"Name\" 7`")
            return
    else:
        try:
            days = int(context.args[1])
        except ValueError:
            await update.message.reply_text("❌ Invalid days. Use: `/challenge \"Name\" 7`")
            return

    msg = (
        f"🏆 *NEW CHALLENGE: {name}* 🏆\n\n"
        f"📅 Duration: *{days} days*\n\n"
        f"Rules:\n"
        f"🔹 Start with $100 (virtual)\n"
        f"🔹 Use proper risk management (1-2% per trade)\n"
        f"🔹 Post your results in the comments!\n\n"
        f"🏅 *Prize:* Recognition in our Hall of Fame! ⭐\n\n"
        f"Ready? Let's go! 🚀"
    )

    try:
        await context.bot.send_message(
            chat_id=CHANNEL_USERNAME if CHANNEL_USERNAME.startswith("@") else f"@{CHANNEL_USERNAME}",
            text=msg,
            parse_mode=ParseMode.MARKDOWN,
        )
        await update.message.reply_text(f"✅ Challenge *{name}* started for {days} days!", parse_mode=ParseMode.MARKDOWN)
    except Exception as e:
        await update.message.reply_text(f"❌ Failed: {e}")


# ===================================================================
#  SECTION 12: HELP COMMAND
# ===================================================================

async def help_command(update: Update, context: CallbackContext):
    """Show help — /help"""
    user = update.effective_user
    if not user:
        return

    is_admin_user = user.id == ADMIN_USER_ID

    text = (
        "🤖 *Legacy Trading Bot — Commands*\n\n"
    )

    if is_admin_user:
        text += (
            "*👑 Admin Commands:*\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            "💰 *Budget:*\n"
            "  `/deposit 50` — Log daily budget deposit\n"
            "  `/budget` — View budget status & history\n"
            "  `/spend 20 Channel` — Log spending\n\n"
            "🎯 *Cross-Promotion:*\n"
            "  `/suggest` — Get channel suggestions & outreach templates\n"
            "  `/deals` — View all cross-promotion deals\n"
            "  `/deal accept <name>` — Mark deal as accepted\n"
            "  `/deal reject <name>` — Mark as rejected\n"
            "  `/deal post <name>` — Log a post exchange\n\n"
            "📢 *Ad Tracking:*\n"
            "  `/adlink facebook campaign` — Generate tracking link for ads\n"
            "  `/adlog imps clicks landings joins cost [platform] [camp]` — Log ad perf\n"
            "  `/adtrack [days]` — Ad performance dashboard\n\n"
            "📊 *Campaigns:*\n"
            "  `/campaigns` — View all campaigns\n"
            "  `/campaign create \"Name\" 300 100` — Create\n"
            "  `/campaign end \"Name\"` — End campaign\n\n"
            "👥 *Members:*\n"
            "  `/stats` — Full analytics dashboard\n"
            "  `/leads` — Top qualified leads\n"
            "  `/vipleads` — VIP leads (balance $5k+)\n"
            "  `/sources` — Source breakdown\n"
            "  `/qualify <id>` — Send qualification to user\n"
            "  `/tag <id> <tag>` — Manually tag a member\n"
            "  `/broadcast <msg>` — DM all members (use sparingly)\n\n"
            "📝 *Content:*\n"
            "  `/post <msg>` — Post to channel immediately\n"
            "  `/post schedule HH:MM <msg>` — Schedule a post\n"
            "  `/schedule` — View content schedule\n"
            "  `/poll Q? | A | B | C` — Create poll in channel\n"
            "  `/challenge \"Name\" 7` — Start trading challenge\n\n"
            "👥 *Referrals:*\n"
            "  `/topreferrers` — Top referrers leaderboard\n\n"
            "🧹 *Other:*\n"
            "  `/cleanup [days]` — Review inactive members\n"
        )
    else:
        text += (
            "*📌 Member Commands:*\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            "  `/start` — Join the channel & get qualified\n"
            "  `/referral` — Get your personal referral link\n"
            "  `/help` — Show this message\n\n"
            "💡 Share your referral link with other traders!\n"
        )

    text += "\n━━━━━━━━━━━━━━━━━━━\n"
    text += f"📈 [View Channel]({CHANNEL_LINK})"

    await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN, disable_web_page_preview=True)


# ===================================================================
#  SECTION 13: SCHEDULED TASKS (DAILY AUTOMATION)
# ===================================================================

async def send_morning_outlook(context: CallbackContext):
    """Send morning market outlook (weekdays 08:00)"""
    if not ENABLE_AUTO_CONTENT:
        return

    outlook = (
        "🌅 *Good Morning, Legacy Traders!*\n\n"
        "☀️ *Today's Market Outlook*\n"
        "━━━━━━━━━━━━━━━━━━━\n\n"
        "📊 *Key Levels to Watch:*\n"
        "🔹 Focus on strong support/resistance zones\n"
        "🔹 Watch for market structure breaks\n"
        "🔹 Volume confirmation is key\n\n"
        "📰 *Today's Focus:*\n"
        "• Identify the trend direction\n"
        "• Wait for structure + candlestick confirmation\n"
        "• Risk management first!\n\n"
        "💪 *Discipline beats motivation. Stay focused!*\n\n"
        "👇 *What's your game plan today?*"
    )

    try:
        await context.bot.send_message(
            chat_id=CHANNEL_USERNAME if CHANNEL_USERNAME.startswith("@") else f"@{CHANNEL_USERNAME}",
            text=outlook,
            parse_mode=ParseMode.MARKDOWN,
        )
        logger.info("📤 Morning outlook sent")
    except Exception as e:
        logger.error(f"❌ Morning outlook failed: {e}")


async def send_trading_tip(context: CallbackContext):
    """Send a trading tip (daily 12:00)"""
    if not ENABLE_AUTO_CONTENT:
        return

    tip = random.choice(TRADING_TIPS)
    msg = (
        f"💡 *Pro Trading Tip*\n\n"
        f"📌 {tip}\n\n"
        f"Master this principle and watch your trading transform! 🚀\n\n"
        f"💬 *What's the best trading lesson you've learned?*"
    )

    try:
        await context.bot.send_message(
            chat_id=CHANNEL_USERNAME if CHANNEL_USERNAME.startswith("@") else f"@{CHANNEL_USERNAME}",
            text=msg,
            parse_mode=ParseMode.MARKDOWN,
        )
        logger.info("📤 Trading tip sent")
    except Exception as e:
        logger.error(f"❌ Trading tip failed: {e}")


async def send_evening_analysis(context: CallbackContext):
    """Send evening market recap (weekdays 18:00)"""
    if not ENABLE_AUTO_CONTENT:
        return

    # Get today's stats
    stats = db.get_member_stats()

    analysis = (
        "📊 *Market Wrap-Up*\n\n"
        "━━━━━━━━━━━━━━━━━━━\n\n"
        "📈 *Today's Recap:*\n"
        "• Use structure analysis to identify key levels\n"
        "• Candlestick psychology confirms the move\n"
        "• Patience = Profit\n\n"
        "🎯 *Key Levels for Tomorrow:*\n"
        "• Mark your support & resistance zones\n"
        "• Wait for market structure shift before entry\n"
        "• Always confirm with price action\n\n"
        "👥 *Community Growth:*\n"
        f"• {stats.get('joined_today', 0)} new traders joined today!\n"
        f"• {stats.get('qualified', 0)} qualified members\n\n"
        "💬 *What was your best trade today? Share below! 👇*"
    )

    try:
        await context.bot.send_message(
            chat_id=CHANNEL_USERNAME if CHANNEL_USERNAME.startswith("@") else f"@{CHANNEL_USERNAME}",
            text=analysis,
            parse_mode=ParseMode.MARKDOWN,
        )
        logger.info("📤 Evening analysis sent")
    except Exception as e:
        logger.error(f"❌ Evening analysis failed: {e}")


async def send_weekend_special(context: CallbackContext):
    """Send weekend content (weekends 10:00)"""
    if not ENABLE_AUTO_CONTENT:
        return

    # Weekly stats
    daily_logs = db.get_daily_logs(days=7)
    total_joined = sum(log.get("members_joined", 0) for log in daily_logs)
    total_qualified = sum(log.get("members_qualified", 0) for log in daily_logs)

    special = (
        "🎯 *Weekend Trading Prep*\n\n"
        "━━━━━━━━━━━━━━━━━━━\n\n"
        "📝 *This Week's Review:*\n\n"
        "✅ *What went well:*\n"
        "• Identify the trend before entering\n"
        "• Use structure + candlestick psychology\n"
        "• Let your winners run\n\n"
        "📉 *What to improve:*\n"
        "• Don't revenge trade after a loss\n"
        "• Stick to your strategy\n"
        "• Quality over quantity\n\n"
        "📅 *Next Week's Game Plan:*\n"
        "• Focus on high-probability setups\n"
        "• Track every trade in your journal\n"
        "• 1-2% risk per trade max\n\n"
        f"📊 *Weekly Community Stats:*\n"
        f"• {total_joined} new members joined\n"
        f"• {total_qualified} qualified this week\n\n"
        "🔥 *Take the weekend to recharge and come back stronger!*\n\n"
        "👇 *What's one thing you'll improve next week?*"
    )

    try:
        await context.bot.send_message(
            chat_id=CHANNEL_USERNAME if CHANNEL_USERNAME.startswith("@") else f"@{CHANNEL_USERNAME}",
            text=special,
            parse_mode=ParseMode.MARKDOWN,
        )
        logger.info("📤 Weekend special sent")
    except Exception as e:
        logger.error(f"❌ Weekend special failed: {e}")


async def send_daily_report(context: CallbackContext):
    """Send daily performance report to admin (22:00)"""
    if not ENABLE_DAILY_REPORTS:
        return

    report_data = db.get_daily_report()

    # Member stats
    ms = report_data["members"]
    budget = report_data["budget"]
    daily = report_data["daily"]

    # Growth rate
    daily_logs = db.get_daily_logs(days=7)
    avg_daily = sum(log.get("members_joined", 0) for log in daily_logs) / max(len(daily_logs), 1)

    text = (
        f"📊 *Daily Performance Report*\n"
        f"📅 {report_data['date']}\n\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"👥 *Member Growth*\n"
        f"Total Members: *{fmt_num(ms['total'])}*\n"
        f"Joined Today: *+{daily.get('members_joined', 0)}* (Avg: {avg_daily:.1f}/day)\n"
        f"Qualified: *{fmt_num(ms['qualified'])}* ({((ms['qualified']/max(ms['total'],1))*100):.0f}%)\n"
        f"VIP ($5k+): *{fmt_num(ms['vips'])}*\n"
        f"Quotex Users: *{fmt_num(ms['quotex_users'])}*\n"
        f"Avg Lead Score: *{ms['avg_lead_score']}/100*\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"💰 *Budget Today*\n"
        f"Deposited: *${budget['deposit_amount']:.2f}*\n"
        f"Spent: *${budget['spent_amount']:.2f}*\n"
        f"Remaining: *${budget['remaining_amount']:.2f}*\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
    )

    # Source breakdown
    sources = report_data["sources"]
    if sources:
        text += "📱 *Best Sources Today:*\n"
        for src, count in sorted(sources.items(), key=lambda x: x[1], reverse=True)[:3]:
            text += f"  • {src}: {fmt_num(count)}\n"
        text += "\n"

    # Campaigns
    camps = report_data["campaigns"]
    if camps["active_count"] > 0:
        text += f"📊 *Active Campaigns: {camps['active_count']}*\n"
        for c in camps["list"]:
            gained = c.get("members_gained") or 0
            spent = c.get("spent") or 0
            cost_per = spent / gained if gained > 0 else 0
            text += f"  • *{c['name']}*: +{gained} members, ${cost_per:.2f}/member\n"
        text += "\n"

    # VIPs found today
    if report_data["vips"]:
        text += f"🟡 *VIP Members Today:* {len(report_data['vips'])}\n"
        for v in report_data["vips"][:3]:
            name = v.get("first_name", "Unknown") or "Unknown"
            bal = v.get("balance_range", "—")
            text += f"  • {name} — Balance: {bal}\n"
        text += "\n"

    text += "━━━━━━━━━━━━━━━━━━━\n"
    text += "📌 `/stats` — Full analytics  |  `/budget` — Budget details\n"
    text += "🎯 `/suggest` — Find channels for cross-promotion"

    try:
        await context.bot.send_message(
            chat_id=ADMIN_USER_ID,
            text=text,
            parse_mode=ParseMode.MARKDOWN,
        )
        logger.info("📤 Daily report sent to admin")
    except Exception as e:
        logger.error(f"❌ Daily report failed: {e}")


async def scheduled_content_check(context: CallbackContext):
    """Check and send any due scheduled content (runs every minute)."""
    if not ENABLE_AUTO_CONTENT:
        return

    due_content = db.get_due_content()
    for content in due_content:
        msg = content["content"]
        try:
            await context.bot.send_message(
                chat_id=CHANNEL_USERNAME if CHANNEL_USERNAME.startswith("@") else f"@{CHANNEL_USERNAME}",
                text=msg,
                parse_mode=ParseMode.MARKDOWN,
            )
            # Update last_posted
            with db.get_connection() as conn:
                    conn.execute(
                        "UPDATE content_schedule SET last_posted = CURRENT_TIMESTAMP WHERE id = ?",
                        (content["id"],),
                    )
            logger.info(f"📤 Scheduled content sent: {content.get('title', content['id'])}")
        except Exception as e:
            logger.error(f"❌ Scheduled content {content['id']} failed: {e}")


# ===================================================================
#  SECTION 14: MESSAGE HANDLERS
# ===================================================================

async def handle_message(update: Update, context: CallbackContext):
    """Handle regular messages from members."""
    user = update.effective_user
    chat = update.effective_chat
    if not user or not chat:
        return

    # Track activity
    db.add_or_update_member(
        user.id,
        user.username,
        user.first_name,
        user.last_name or "",
    )

    # Update message count
    with db.get_connection() as conn:
            conn.execute(
                "UPDATE members SET messages_sent = messages_sent + 1, last_active = CURRENT_TIMESTAMP WHERE user_id = ?",
                (user.id,),
            )


# ===================================================================
#  SECTION 15: ERROR HANDLER
# ===================================================================

async def error_handler(update: Optional[Update], context: CallbackContext):
    """Handle errors gracefully."""
    logger.error(f"Exception: {context.error}", exc_info=True)
    try:
        if update and update.effective_message:
            await update.effective_message.reply_text(
                "⚠️ *An error occurred.* The bot has been notified and will look into it.",
                parse_mode=ParseMode.MARKDOWN,
            )
    except Exception:
        pass


# ===================================================================
#  SECTION 16: MAIN — BOT SETUP & RUN
# ===================================================================

def setup_scheduler(job_queue):
    """Set up all scheduled tasks."""
    tz = pytz.timezone(TIMEZONE)

    # ── Daily Content Posts ──
    # Morning outlook (weekdays 08:00)
    job_queue.run_daily(send_morning_outlook, time=dt_time(hour=8, minute=0, tzinfo=tz), days=tuple(range(5)))

    # Trading tip (daily 12:00)
    job_queue.run_daily(send_trading_tip, time=dt_time(hour=12, minute=0, tzinfo=tz))

    # Evening analysis (weekdays 18:00)
    job_queue.run_daily(send_evening_analysis, time=dt_time(hour=18, minute=0, tzinfo=tz), days=tuple(range(5)))

    # Weekend special (weekends 10:00)
    job_queue.run_daily(send_weekend_special, time=dt_time(hour=10, minute=0, tzinfo=tz), days=(5, 6))

    # ── Daily Report to Admin (22:00) ──
    job_queue.run_daily(send_daily_report, time=dt_time(hour=22, minute=0, tzinfo=tz))

    # ── Content Scheduler Check (every 5 minutes) ──
    job_queue.run_repeating(scheduled_content_check, interval=300, first=10)

    logger.info("✅ Scheduler setup complete with all daily tasks")


def main():
    """Start the bot."""
    if not BOT_TOKEN or BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        logger.error("❌ BOT_TOKEN not configured! Edit config.py and set your bot token.")
        print("\n" + "=" * 60)
        print("  ❌ BOT_TOKEN NOT CONFIGURED")
        print("=" * 60)
        print("\n  To fix:")
        print("  1. Open config.py")
        print("  2. Set BOT_TOKEN = \"your_token_from_botfather\"")
        print("  3. Set ADMIN_USER_ID = your_telegram_id")
        print("  4. Set your QUOTEX_AFFILIATE_LINK")
        print("\n  Get a bot token from @BotFather on Telegram")
        print("  Get your user ID from @userinfobot on Telegram")
        print("=" * 60 + "\n")
        return

    # Initialize database
    logger.info("🗄️ Initializing database...")
    db.init_db()
    logger.info("✅ Database initialized")

    # Create bot application
    logger.info("🤖 Building bot application...")
    app = Application.builder().token(BOT_TOKEN).build()

    # ── Register Command Handlers ──
    # Start / Welcome
    app.add_handler(CommandHandler("start", start))

    # Admin: Budget
    app.add_handler(CommandHandler("deposit", deposit_command))
    app.add_handler(CommandHandler("budget", budget_command))
    app.add_handler(CommandHandler("spend", spend_command))

    # Admin: Cross-Promotion
    app.add_handler(CommandHandler("suggest", suggest_command))
    app.add_handler(CommandHandler("deal", deal_command))
    app.add_handler(CommandHandler("deals", deals_command))

    # Admin: Ad Tracking
    app.add_handler(CommandHandler("adlink", adlink_command))
    app.add_handler(CommandHandler("adlog", adlog_command))
    app.add_handler(CommandHandler("adtrack", adtrack_command))

    # Admin: Campaigns
    app.add_handler(CommandHandler("campaigns", campaigns_command))
    app.add_handler(CommandHandler("campaign", campaign_command))

    # Admin: Members
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("leads", leads_command))
    app.add_handler(CommandHandler("vipleads", vipleads_command))
    app.add_handler(CommandHandler("sources", sources_command))
    app.add_handler(CommandHandler("qualify", qualify_command))
    app.add_handler(CommandHandler("tag", tag_command))

    # Admin: Content
    app.add_handler(CommandHandler("post", post_command))
    app.add_handler(CommandHandler("schedule", schedule_command))
    app.add_handler(CommandHandler("poll", poll_command))
    app.add_handler(CommandHandler("challenge", challenge_command))

    # Admin: Broadcast & Cleanup
    app.add_handler(CommandHandler("broadcast", broadcast_command))
    app.add_handler(CommandHandler("cleanup", cleanup_command))

    # Referral
    app.add_handler(CommandHandler("referral", referral_command))
    app.add_handler(CommandHandler("topreferrers", topreferrers_command))

    # Help
    app.add_handler(CommandHandler("help", help_command))

    # ── Callback Query Handlers ──
    app.add_handler(CallbackQueryHandler(handle_qualification_callback, pattern=r"^qualify_"))
    app.add_handler(CallbackQueryHandler(handle_outreach_callback, pattern=r"^outreach_"))

    # ── Message Handlers ──
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    # ── Unknown commands are silently ignored (recommended behavior)

    # ── Error handler ──
    app.add_error_handler(error_handler)

    # ── Setup Scheduler ──
    setup_scheduler(app.job_queue)

    # ── Start Bot ──
    logger.info("🚀 Legacy Trading Bot is running!")
    print("\n" + "=" * 60)
    print("  🚀 LEGACY TRADING BOT IS RUNNING!")
    print("=" * 60)
    print(f"\n  Admin: @{ADMIN_USER_ID}")
    print(f"  Channel: {CHANNEL_USERNAME}")
    print(f"\n  Commands: /help")
    print(f"  Bot: @{app.bot.username}")
    print("=" * 60 + "\n")

    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
