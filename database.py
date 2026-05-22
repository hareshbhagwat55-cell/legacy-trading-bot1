"""
Legacy Trading - Autonomous Bot Database Module
SQLite database for budget tracking, member qualification,
cross-promotion deals, campaigns, and reporting.
"""

import sqlite3
import json
import logging
from datetime import datetime, date, timedelta
from pathlib import Path

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent / "legacy_bot.db"


def get_connection():
    """Get a database connection with context manager support."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """Initialize all database tables."""
    with get_connection() as conn:
        conn.executescript("""
            -- Members table: tracks all users who joined
            CREATE TABLE IF NOT EXISTS members (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                joined_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_active TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                source TEXT DEFAULT 'direct',
                source_campaign TEXT,
                is_qualified INTEGER DEFAULT 0,
                lead_score INTEGER DEFAULT 0,
                platform TEXT,
                experience TEXT,
                balance_range TEXT,
                trading_style TEXT,
                tags TEXT DEFAULT '[]',
                is_vip INTEGER DEFAULT 0,
                vip_notified INTEGER DEFAULT 0,
                messages_sent INTEGER DEFAULT 0,
                referred_by INTEGER,
                referral_count INTEGER DEFAULT 0
            );

            -- Daily budget table
            CREATE TABLE IF NOT EXISTS budget (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                deposit_amount REAL DEFAULT 0,
                spent_amount REAL DEFAULT 0,
                remaining_amount REAL DEFAULT 0,
                notes TEXT,
                UNIQUE(date)
            );

            -- Campaigns table
            CREATE TABLE IF NOT EXISTS campaigns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                type TEXT NOT NULL,
                status TEXT DEFAULT 'active',
                budget REAL DEFAULT 0,
                spent REAL DEFAULT 0,
                target_members INTEGER DEFAULT 0,
                members_gained INTEGER DEFAULT 0,
                qualified_leads INTEGER DEFAULT 0,
                vips_gained INTEGER DEFAULT 0,
                start_date TEXT,
                end_date TEXT,
                notes TEXT
            );

            -- Cross-promotion deals table
            CREATE TABLE IF NOT EXISTS cross_promotion_deals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel_name TEXT NOT NULL,
                channel_link TEXT,
                member_count INTEGER DEFAULT 0,
                category TEXT,
                contact_username TEXT,
                status TEXT DEFAULT 'suggested',
                deal_type TEXT DEFAULT 'cross_post',
                price REAL DEFAULT 0,
                posts_done INTEGER DEFAULT 0,
                posts_agreed INTEGER DEFAULT 1,
                members_gained INTEGER DEFAULT 0,
                qualified_leads INTEGER DEFAULT 0,
                last_contacted TIMESTAMP,
                response_notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            -- Content schedule table
            CREATE TABLE IF NOT EXISTS content_schedule (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                content TEXT NOT NULL,
                post_type TEXT,
                scheduled_time TIME,
                days TEXT DEFAULT 'all',
                is_active INTEGER DEFAULT 1,
                last_posted TIMESTAMP
            );

            -- Ad tracking table
            CREATE TABLE IF NOT EXISTS ad_tracking (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                platform TEXT NOT NULL,
                campaign_name TEXT,
                impressions INTEGER DEFAULT 0,
                clicks INTEGER DEFAULT 0,
                landings INTEGER DEFAULT 0,
                joins INTEGER DEFAULT 0,
                qualified_leads INTEGER DEFAULT 0,
                vips INTEGER DEFAULT 0,
                cost REAL DEFAULT 0,
                notes TEXT,
                UNIQUE(date, platform, campaign_name)
            );

            -- Daily activity log
            CREATE TABLE IF NOT EXISTS daily_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT UNIQUE,
                members_joined INTEGER DEFAULT 0,
                members_qualified INTEGER DEFAULT 0,
                vips_found INTEGER DEFAULT 0,
                messages_sent INTEGER DEFAULT 0,
                budget_spent REAL DEFAULT 0,
                campaigns_active INTEGER DEFAULT 0,
                notes TEXT
            );

            -- Indexes for performance
            CREATE INDEX IF NOT EXISTS idx_members_qualified ON members(is_qualified);
            CREATE INDEX IF NOT EXISTS idx_members_vip ON members(is_vip);
            CREATE INDEX IF NOT EXISTS idx_members_source ON members(source);
            CREATE INDEX IF NOT EXISTS idx_deals_status ON cross_promotion_deals(status);
            CREATE INDEX IF NOT EXISTS idx_campaigns_status ON campaigns(status);
            CREATE INDEX IF NOT EXISTS idx_ad_tracking ON ad_tracking(date, platform);
        """)

        # Insert default content schedule if empty
        count = conn.execute("SELECT COUNT(*) FROM content_schedule").fetchone()[0]
        if count == 0:
            conn.executemany(
                """INSERT INTO content_schedule (title, content, post_type, scheduled_time, days)
                   VALUES (?, ?, ?, ?, ?)""",
                [
                    ("Morning Outlook", "🌅 *Good Morning Traders!*\n\nToday's market outlook:\n• Key levels to watch\n• Major news events\n• Trading opportunities\n\nStay disciplined! 📈", "outlook", "08:00", "weekdays"),
                    ("Trading Tip", "💡 *Pro Trading Tip*\n\n{tip_of_the_day}\n\nMaster this and level up your trading! 🚀", "tip", "12:00", "all"),
                    ("Evening Analysis", "📊 *Market Update*\n\nToday's recap:\n• Price action summary\n• Key levels for tomorrow\n• Trade ideas\n\nWhat's your take on today's market? 👇", "analysis", "18:00", "weekdays"),
                    ("Weekend Special", "🎯 *Weekend Trading Prep*\n\nThis week's best setups:\n1. Trade review\n2. Lessons learned\n3. Next week's game plan\n\nTake time to review your trades! 📝", "weekend", "10:00", "weekends"),
                    ("Member Spotlight", "⭐ *Community Win*\n\nShoutout to our traders crushing their goals! 🏆\n\nShare your wins below and inspire the community! 🔥", "community", "14:00", "all"),
                ],
            )


# ── Member Functions ──

def add_or_update_member(user_id, username, first_name, last_name, source="direct", source_campaign=None, referred_by=None):
    """Add a new member or update existing."""
    with get_connection() as conn:
        existing = conn.execute("SELECT user_id FROM members WHERE user_id = ?", (user_id,)).fetchone()
        if existing:
            conn.execute(
                """UPDATE members SET username=?, first_name=?, last_name=?, last_active=CURRENT_TIMESTAMP
                   WHERE user_id=?""",
                (username, first_name, last_name, user_id),
            )
        else:
            conn.execute(
                """INSERT INTO members (user_id, username, first_name, last_name, source, source_campaign, referred_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (user_id, username, first_name, last_name, source, source_campaign, referred_by),
            )


def update_member_qualification(user_id, platform, experience, balance_range, trading_style, lead_score):
    """Update member with qualification answers and score."""
    is_vip = 1 if any(kw in (balance_range or "") for kw in ["$5,000", "$10,000", "$20,000", "$50,000+"]) else 0
    tags = []
    if platform and "quotex" in platform.lower():
        tags.append("🔵 Quotex")
    if is_vip:
        tags.append("🟡 High Balance")
    if experience and any(kw in experience.lower() for kw in ["advanced", "professional", "expert"]):
        tags.append("🟢 Experienced")
    if balance_range and any(kw in (balance_range or "") for kw in ["$1,000", "$2,000"]):
        tags.append("💰 Growing")

    with get_connection() as conn:
        conn.execute(
            """UPDATE members SET platform=?, experience=?, balance_range=?, trading_style=?,
               lead_score=?, is_qualified=1, is_vip=?, tags=?
               WHERE user_id=?""",
            (platform, experience, balance_range, trading_style, lead_score, is_vip, json.dumps(tags), user_id),
        )
        return is_vip


def get_member(user_id):
    """Get a single member by ID."""
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM members WHERE user_id = ?", (user_id,)).fetchone()
        return dict(row) if row else None


def get_qualified_leads(limit=20, min_score=0, vip_only=False):
    """Get qualified leads sorted by score."""
    with get_connection() as conn:
        if vip_only:
            rows = conn.execute(
                "SELECT * FROM members WHERE is_qualified=1 AND is_vip=1 ORDER BY lead_score DESC LIMIT ?",
                (limit,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM members WHERE is_qualified=1 AND lead_score >= ? ORDER BY lead_score DESC LIMIT ?",
                (min_score, limit),
            ).fetchall()
        return [dict(r) for r in rows]


def get_member_stats():
    """Get member statistics."""
    with get_connection() as conn:
        total = conn.execute("SELECT COUNT(*) FROM members").fetchone()[0]
        qualified = conn.execute("SELECT COUNT(*) FROM members WHERE is_qualified=1").fetchone()[0]
        vips = conn.execute("SELECT COUNT(*) FROM members WHERE is_vip=1").fetchone()[0]
        quotex = conn.execute("SELECT COUNT(*) FROM members WHERE platform LIKE '%quotex%'").fetchone()[0]
        today = conn.execute(
            "SELECT COUNT(*) FROM members WHERE date(joined_date) = date('now')"
        ).fetchone()[0]
        avg_score = conn.execute(
            "SELECT AVG(lead_score) FROM members WHERE is_qualified=1"
        ).fetchone()[0] or 0
        return {
            "total": total,
            "qualified": qualified,
            "vips": vips,
            "quotex_users": quotex,
            "joined_today": today,
            "avg_lead_score": round(avg_score, 1),
        }


def get_members_by_source():
    """Get member counts grouped by source."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT source, COUNT(*) as count FROM members GROUP BY source ORDER BY count DESC"
        ).fetchall()
        return {r["source"]: r["count"] for r in rows}


# ── Budget Functions ──

def deposit_budget(amount, notes=""):
    """Add daily budget deposit."""
    today = date.today().isoformat()
    with get_connection() as conn:
        existing = conn.execute("SELECT id, deposit_amount, remaining_amount FROM budget WHERE date = ?", (today,)).fetchone()
        if existing:
            new_deposit = existing["deposit_amount"] + amount
            new_remaining = existing["remaining_amount"] + amount
            conn.execute(
                "UPDATE budget SET deposit_amount=?, remaining_amount=? WHERE date=?",
                (new_deposit, new_remaining, today),
            )
        else:
            conn.execute(
                "INSERT INTO budget (date, deposit_amount, remaining_amount) VALUES (?, ?, ?)",
                (today, amount, amount),
            )
        logger.info(f"💰 Budget deposited: ${amount:.2f} for {today}")


def spend_budget(amount, notes=""):
    """Log spending from daily budget."""
    today = date.today().isoformat()
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id, spent_amount, remaining_amount FROM budget WHERE date = ?", (today,)
        ).fetchone()
        if existing:
            new_spent = existing["spent_amount"] + amount
            new_remaining = existing["remaining_amount"] - amount
            conn.execute(
                "UPDATE budget SET spent_amount=?, remaining_amount=?, notes=? WHERE date=?",
                (new_spent, max(new_remaining, 0), notes, today),
            )
        else:
            conn.execute(
                "INSERT INTO budget (date, spent_amount, remaining_amount, notes) VALUES (?, ?, 0, ?)",
                (today, amount, notes),
            )
        logger.info(f"💸 Budget spent: ${amount:.2f} for {notes}")


def get_today_budget():
    """Get today's budget summary."""
    today = date.today().isoformat()
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM budget WHERE date = ?", (today,)).fetchone()
        return dict(row) if row else {"date": today, "deposit_amount": 0, "spent_amount": 0, "remaining_amount": 0}


def get_budget_history(days=7):
    """Get budget history for last N days."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM budget WHERE date >= date('now', ?) ORDER BY date DESC",
            (f"-{days} days",),
        ).fetchall()
        return [dict(r) for r in rows]


# ── Campaign Functions ──

def create_campaign(name, campaign_type, budget=0, target_members=0, notes=""):
    """Create a new campaign."""
    with get_connection() as conn:
        conn.execute(
            """INSERT INTO campaigns (name, type, budget, target_members, start_date, notes)
               VALUES (?, ?, ?, ?, date('now'), ?)""",
            (name, campaign_type, budget, target_members, notes),
        )
        return conn.execute("SELECT last_insert_rowid()").fetchone()[0]


def update_campaign(campaign_id, **kwargs):
    """Update campaign fields."""
    allowed = {"status", "spent", "members_gained", "qualified_leads", "vips_gained", "notes", "budget", "target_members"}
    updates = {k: v for k, v in kwargs.items() if k in allowed}
    if not updates:
        return
    set_clause = ", ".join(f"{k}=?" for k in updates.keys())
    values = list(updates.values()) + [campaign_id]
    with get_connection() as conn:
        conn.execute(f"UPDATE campaigns SET {set_clause} WHERE id=?", values)


def get_campaigns(status=None):
    """Get campaigns, optionally filtered by status."""
    with get_connection() as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM campaigns WHERE status=? ORDER BY start_date DESC", (status,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM campaigns ORDER BY start_date DESC"
            ).fetchall()
        return [dict(r) for r in rows]


def get_active_campaigns():
    """Get all active campaigns."""
    return get_campaigns(status="active")


# ── Cross-Promotion Functions ──

def add_channel(name, link, members=0, category="", contact="", status="suggested"):
    """Add a channel for cross-promotion."""
    with get_connection() as conn:
        conn.execute(
            """INSERT INTO cross_promotion_deals (channel_name, channel_link, member_count, category, contact_username, status)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (name, link, members, category, contact, status),
        )


def update_deal(deal_id, **kwargs):
    """Update cross-promotion deal fields."""
    allowed = {"status", "price", "posts_done", "posts_agreed", "members_gained",
               "qualified_leads", "last_contacted", "response_notes"}
    updates = {k: v for k, v in kwargs.items() if k in allowed}
    if not updates:
        return
    set_clause = ", ".join(f"{k}=?" for k in updates.keys())
    values = list(updates.values()) + [deal_id]
    with get_connection() as conn:
        conn.execute(f"UPDATE cross_promotion_deals SET {set_clause} WHERE id=?", values)


def get_deals(status=None):
    """Get cross-promotion deals."""
    with get_connection() as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM cross_promotion_deals WHERE status=? ORDER BY member_count DESC", (status,)
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM cross_promotion_deals ORDER BY status, member_count DESC"
            ).fetchall()
        return [dict(r) for r in rows]


def get_suggested_channels(limit=10):
    """Get channels suggested but not yet contacted."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM cross_promotion_deals WHERE status='suggested' ORDER BY member_count DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


# ── Daily Log Functions ──

def get_or_create_daily_log():
    """Get today's log or create it."""
    today = date.today().isoformat()
    with get_connection() as conn:
        existing = conn.execute("SELECT * FROM daily_log WHERE date = ?", (today,)).fetchone()
        if existing:
            return dict(existing)
        conn.execute("INSERT INTO daily_log (date) VALUES (?)", (today,))
        return {"date": today, "members_joined": 0, "members_qualified": 0, "vips_found": 0,
                "messages_sent": 0, "budget_spent": 0, "campaigns_active": 0}


def update_daily_log(**kwargs):
    """Update today's daily log."""
    allowed = {"members_joined", "members_qualified", "vips_found", "messages_sent", "budget_spent", "campaigns_active"}
    updates = {k: v for k, v in kwargs.items() if k in allowed}
    if not updates:
        return
    set_clause = ", ".join(f"{k}=?" for k in updates.keys())
    with get_connection() as conn:
        today = date.today().isoformat()
        conn.execute(f"UPDATE daily_log SET {set_clause} WHERE date=?", list(updates.values()) + [today])


def get_daily_logs(days=7):
    """Get daily logs for last N days."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM daily_log WHERE date >= date('now', ?) ORDER BY date DESC",
            (f"-{days} days",),
        ).fetchall()
        return [dict(r) for r in rows]


# ── Content Schedule Functions ──

def get_due_content():
    """Get content scheduled for this time."""
    now = datetime.now()
    current_time = now.strftime("%H:%M")
    day_type = "weekends" if now.weekday() >= 5 else "weekdays"

    with get_connection() as conn:
        rows = conn.execute(
            """SELECT * FROM content_schedule
               WHERE is_active=1 AND scheduled_time=?
               AND (days='all' OR days=?)
               ORDER BY post_type""",
            (current_time, day_type),
        ).fetchall()
        return [dict(r) for r in rows]


def get_all_scheduled_content():
    """Get all scheduled content."""
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM content_schedule ORDER BY scheduled_time").fetchall()
        return [dict(r) for r in rows]


# ── Referral Functions ──

def track_referral(referrer_id, new_user_id):
    """Track a referral and update counts."""
    with get_connection() as conn:
        conn.execute(
            "UPDATE members SET referral_count = referral_count + 1 WHERE user_id = ?",
            (referrer_id,),
        )
        conn.execute(
            "UPDATE members SET referred_by = ? WHERE user_id = ?",
            (referrer_id, new_user_id),
        )


def get_top_referrers(limit=5):
    """Get top referrers."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM members WHERE referral_count > 0 ORDER BY referral_count DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


# ── Analytics Functions ──

def log_ad_performance(platform, campaign_name, impressions=0, clicks=0, landings=0, joins=0, qualified_leads=0, vips=0, cost=0, notes=""):
    """Log ad performance data for a campaign."""
    today = date.today().isoformat()
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id FROM ad_tracking WHERE date=? AND platform=? AND campaign_name=?",
            (today, platform, campaign_name),
        ).fetchone()
        if existing:
            conn.execute(
                """UPDATE ad_tracking SET impressions=impressions+?, clicks=clicks+?, landings=landings+?,
                   joins=joins+?, qualified_leads=qualified_leads+?, vips=vips+?, cost=cost+?, notes=?
                   WHERE id=?""",
                (impressions, clicks, landings, joins, qualified_leads, vips, cost, notes, existing["id"]),
            )
        else:
            conn.execute(
                """INSERT INTO ad_tracking (date, platform, campaign_name, impressions, clicks, landings,
                   joins, qualified_leads, vips, cost, notes)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (today, platform, campaign_name, impressions, clicks, landings, joins, qualified_leads, vips, cost, notes),
            )


def get_ad_performance(days=7):
    """Get ad performance data for the last N days."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM ad_tracking WHERE date >= date('now', ?) ORDER BY date DESC, platform",
            (f"-{days} days",),
        ).fetchall()
        return [dict(r) for r in rows]


def get_ad_summary(days=30):
    """Get summarized ad performance grouped by platform."""
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT platform,
                       SUM(impressions) as total_impressions,
                       SUM(clicks) as total_clicks,
                       SUM(landings) as total_landings,
                       SUM(joins) as total_joins,
                       SUM(qualified_leads) as total_qualified,
                       SUM(vips) as total_vips,
                       SUM(cost) as total_cost
                FROM ad_tracking
                WHERE date >= date('now', ?)
                GROUP BY platform
                ORDER BY total_cost DESC""",
            (f"-{days} days",),
        ).fetchall()
        return [dict(r) for r in rows]


def get_daily_report():
    """Generate comprehensive daily report data."""
    today_stats = get_or_create_daily_log()
    member_stats = get_member_stats()
    budget_today = get_today_budget()
    active_campaigns = get_active_campaigns()
    top_leads = get_qualified_leads(limit=5, min_score=70)
    vips = get_qualified_leads(limit=5, vip_only=True)
    sources = get_members_by_source()
    top_referrers = get_top_referrers()
    active_deals = get_deals(status="active")
    ad_summary = get_ad_summary(days=7)

    return {
        "date": date.today().isoformat(),
        "daily": today_stats,
        "members": member_stats,
        "budget": budget_today,
        "campaigns": {
            "active_count": len(active_campaigns),
            "list": active_campaigns[:3],
        },
        "top_leads": top_leads,
        "vips": vips,
        "sources": sources,
        "top_referrers": top_referrers,
        "active_deals": active_deals[:3],
        "ads": ad_summary,
    }
