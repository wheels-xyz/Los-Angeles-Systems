"""
erlc_common.py
==============

Shared foundation for the ERLC shift-logging and in-game moderation systems.

This module lives in the bot root (NOT inside ``cogs/``) on purpose — cogwatch
preloads every ``.py`` file in ``cogs/`` as an extension, and this file has no
``setup()`` entry point. Cogs import from it with ``from erlc_common import ...``.

Everything the bot sends here is built with discord.py 2.7 **Components V2**
(``discord.ui.LayoutView`` + ``Container``) — no legacy embeds, matching the rest
of the bot. Identity is resolved from the verified Discord nickname (the
verification flow sets a member's nick to their Roblox username), the PRC/ERLC
API is polled directly, and MongoDB is accessed through ``motor`` on the shared
``florida_bot`` database.
"""

from __future__ import annotations

import os
import re
import time
import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

import aiohttp
import discord
from discord import ui
import motor.motor_asyncio
from dotenv import load_dotenv

load_dotenv()

log = logging.getLogger("erlc")

MONGO_URL = os.getenv("MONGO_URL", "")
PRC_SERVER_KEY = os.getenv("PRC_SERVER_KEY", "")
PRC_BASE = "https://api.erlc.gg/v1"

BOT_NAME = "Los Angeles Roleplay"
MAIN_GUILD_ID = 1507415735247573052

ROLES = {
    "erlc_staff":   [1507418682597572718],
    "erlc_admin":   [1507418641099001911],
    "erlc_manager": [1507418611759841311],
}

ON_DUTY_ROLE_ID = 1507418616511856663
BREAK_ROLE_ID = 1507418618873253920

FIFTY_FIFTY_ROLE_ID = 1512117611956146336

CHANNELS = {
    "shift_logs":        1507417299978682441,
    "punishment_logs":   1507417318240550912,
    "bolo_logs":         1507417315652931614,
    "erlc_command_logs": 1507417310556717128,
    "erlc_kickban_logs": 1507417313278689290,
}

SHIFTS = {
    "types": ["Normal Shift", "50/50 Shift"],
    "gamelock": True,
    "wave_reset_day": 6,
    "wave_reset_hour": 12,
    "wave_reset_tz": "America/New_York",
}

PUNISHMENTS = {
    "types": ["Warn", "Kick", "Ban", "Tempban"],
    "tempban_mod_max_minutes": 30,
}

class E:
    CLOCK_IN    = "<:clock:1508172022390194327>"
    CLOCK_OUT   = "<:clocked:1508172123322192083>"
    PAUSE       = "<:delayed:1508172303727464529>"
    RESUME      = "<:clock:1508172022390194327>"
    SHIFT       = "<:shield:1507419697115693098>"
    WARN        = "<:warning:1507419751075283005>"
    KICK        = "<:siren:1508172170784674043>"
    BAN         = "<:punishment:1508172010088304782>"
    TEMPBAN     = "<:delayed:1508172303727464529>"
    BOLO        = "<:siren:1508172170784674043>"
    SUCCESS     = "<:check_mark:1507419575371956295>"
    ERROR       = "<:X_:1507419580283486258>"
    WARNING     = "<:warning:1507419751075283005>"
    HISTORY     = "<:clipboard:1508175934530781365>"
    LEADERBOARD = "<:trophy:1508172046608240661>"
    ACTIVE      = "<:pulse:1508175956983156766>"
    SEARCH      = "<:portfolio:1508172265273950439>"
    VOID        = "<:X_:1507419580283486258>"
    AUTO_OUT    = "<:closed:1508172315219857508>"
    MEMBER      = "<:Member:1507419550507995227>"
    STATS       = "<:stats:1507419613498179755>"
    CALENDAR    = "<:calendar:1508172061011607785>"
    LOGO        = "<:lancrp:1507495868482191411>"
    PUNISH      = "<:punishment:1508172010088304782>"

COLOR_CLOCK_IN  = 0x2ECC71
COLOR_CLOCK_OUT = 0xE74C3C
COLOR_AUTO_OUT  = 0xE67E22
COLOR_WARN      = 0xF1C40F
COLOR_KICK      = 0xE67E22
COLOR_BAN       = 0x992D22
COLOR_TEMPBAN   = 0xE74C3C
COLOR_BOLO      = 0xE67E22
COLOR_SUCCESS   = 0x2ECC71
COLOR_ERROR     = 0xE74C3C
COLOR_INFO      = 0x5865F2

PUNISH_META = {
    "Warn":    {"emoji": E.WARN,    "color": COLOR_WARN,    "ingame": None},
    "Kick":    {"emoji": E.KICK,    "color": COLOR_KICK,    "ingame": ":kick"},
    "Ban":     {"emoji": E.BAN,     "color": COLOR_BAN,     "ingame": ":ban"},
    "Tempban": {"emoji": E.TEMPBAN, "color": COLOR_TEMPBAN, "ingame": ":ban"},
}

def footer(extra: Optional[str] = None, unix: Optional[int] = None) -> str:
    """Standard small-text footer line used at the bottom of every container."""
    ts = unix if unix is not None else int(time.time())
    line = f"-# <t:{ts}:F> • {BOT_NAME}"
    if extra:
        line += f" • {extra}"
    return line

def panel(
    *,
    title: str,
    body: Optional[str] = None,
    foot: Optional[str] = None,
    accent: int = COLOR_INFO,
    thumbnail: Optional[str] = None,
    extra_text: Optional[list[str]] = None,
) -> ui.LayoutView:
    """
    Build a non-interactive Components V2 message (LayoutView holding one
    Container). Used for log posts, DMs and read-only command replies.
    """
    children: list = []

    if thumbnail:
        children.append(ui.Section(ui.TextDisplay(title), accessory=ui.Thumbnail(thumbnail)))
    else:
        children.append(ui.TextDisplay(title))

    if body:
        children.append(ui.Separator())
        children.append(ui.TextDisplay(body))

    for block in (extra_text or []):
        children.append(ui.Separator())
        children.append(ui.TextDisplay(block))

    if foot:
        children.append(ui.Separator(spacing=discord.SeparatorSpacing.small))
        children.append(ui.TextDisplay(foot))

    view = ui.LayoutView(timeout=None)
    view.add_item(ui.Container(*children, accent_colour=accent))
    return view

def notice(text: str, accent: int) -> ui.LayoutView:
    """A one-line Components V2 notice (used for ephemeral success/error replies)."""
    view = ui.LayoutView(timeout=None)
    view.add_item(ui.Container(ui.TextDisplay(text), accent_colour=accent))
    return view

def error_view(message: str) -> ui.LayoutView:
    return notice(f"{E.ERROR} {message}", COLOR_ERROR)

def success_view(message: str) -> ui.LayoutView:
    return notice(f"{E.SUCCESS} {message}", COLOR_SUCCESS)

async def send_channel(bot: discord.Client, channel_id: int, view: ui.LayoutView,
                       mention_roles: Optional[list[int]] = None) -> Optional[discord.Message]:
    """Send a Components V2 LayoutView to a channel by ID."""
    channel = bot.get_channel(channel_id)
    if channel is None:
        try:
            channel = await bot.fetch_channel(channel_id)
        except Exception:
            log.warning("[erlc] could not resolve channel %s", channel_id)
            return None
    allowed = discord.AllowedMentions(everyone=False, users=False,
                                      roles=bool(mention_roles))
    try:
        return await channel.send(view=view, allowed_mentions=allowed)
    except Exception as exc:
        log.warning("[erlc] failed to send to channel %s: %s", channel_id, exc)
        return None

async def dm(user: discord.abc.User, view: ui.LayoutView) -> bool:
    """DM a Components V2 LayoutView. Returns False silently if DMs are closed."""
    try:
        await user.send(view=view)
        return True
    except (discord.Forbidden, discord.HTTPException, AttributeError):
        return False

def _allowed_role_ids(tier: str) -> set[int]:
    if tier == "erlc_manager":
        ids = ROLES["erlc_manager"]
    elif tier == "erlc_admin":
        ids = ROLES["erlc_admin"] + ROLES["erlc_manager"]
    else:
        ids = ROLES["erlc_staff"] + ROLES["erlc_admin"] + ROLES["erlc_manager"]
    return set(ids)

def member_has_tier(member: discord.Member, tier: str) -> bool:
    if not isinstance(member, discord.Member):
        return False
    return bool({r.id for r in member.roles} & _allowed_role_ids(tier))

def highest_tier(member: discord.Member) -> Optional[str]:
    """Return the highest tier a member holds, or None."""
    if not isinstance(member, discord.Member):
        return None
    role_ids = {r.id for r in member.roles}
    if role_ids & set(ROLES["erlc_manager"]):
        return "erlc_manager"
    if role_ids & set(ROLES["erlc_admin"]):
        return "erlc_admin"
    if role_ids & set(ROLES["erlc_staff"]):
        return "erlc_staff"
    return None

async def check_tier(interaction: discord.Interaction, tier: str) -> bool:
    """
    Returns True if the invoker holds ``tier`` or higher. On failure sends an
    ephemeral Components V2 error and returns False. Never raises.

    Must be called before the command defers / responds.
    """
    member = interaction.user
    if not isinstance(member, discord.Member) and interaction.guild is not None:
        member = interaction.guild.get_member(interaction.user.id)

    if isinstance(member, discord.Member) and member_has_tier(member, tier):
        return True

    nice = {"erlc_staff": "ERLC Staff", "erlc_admin": "ERLC Admin",
            "erlc_manager": "ERLC Manager"}.get(tier, tier)
    try:
        await interaction.response.send_message(
            view=error_view(f"You need the **{nice}** tier (or higher) to use this command."),
            ephemeral=True,
        )
    except discord.InteractionResponded:
        await interaction.followup.send(
            view=error_view(f"You need the **{nice}** tier (or higher) to use this command."),
            ephemeral=True,
        )
    return False

_RAID_PREFIXES = (":ban all", "ban all", ":kick all", "kick all", ":shutdown", "shutdown")

async def _prc_get(path: str):
    if not PRC_SERVER_KEY:
        return None
    headers = {"Server-Key": PRC_SERVER_KEY, "Accept": "*/*"}
    try:
        async with aiohttp.ClientSession(headers=headers) as s:
            async with s.get(f"{PRC_BASE}{path}", timeout=aiohttp.ClientTimeout(total=10)) as r:
                if r.status == 200:
                    return await r.json()
                log.debug("[erlc] GET %s -> %s", path, r.status)
    except Exception as exc:
        log.warning("[erlc] GET %s failed: %s", path, exc)
    return None

def player_username(player_entry: dict) -> str:
    """Extract the username from a PRC player record ('Name:Id')."""
    raw = player_entry.get("Player", "") if isinstance(player_entry, dict) else str(player_entry)
    return raw.split(":")[0] if ":" in raw else raw

async def get_players() -> list[dict]:
    data = await _prc_get("/server/players")
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return data.get("Players", []) or []
    return []

async def get_player_usernames() -> list[str]:
    return [player_username(p) for p in await get_players()]

async def get_command_logs() -> list[dict]:
    data = await _prc_get("/server/commandlogs")
    return data if isinstance(data, list) else []

async def send_command(command_string: str) -> tuple[bool, str]:
    """POST a raw command to the ERLC server. Guards against raid commands."""
    normalized = " ".join(command_string.lower().split())
    if normalized.startswith(_RAID_PREFIXES):
        return False, "This command is marked as a raid command and cannot be executed."
    if not PRC_SERVER_KEY:
        return False, "Server Key is not configured."

    url = f"{PRC_BASE}/server/command"
    headers = {"Server-Key": PRC_SERVER_KEY, "Content-Type": "application/json"}
    payload = {"command": command_string}

    async with aiohttp.ClientSession() as session:
        for attempt in range(3):
            try:
                async with session.post(url, headers=headers, json=payload) as resp:
                    if resp.status == 200:
                        return True, "Command executed successfully."
                    if resp.status == 429:
                        body = await resp.text()
                        try:
                            retry_after = float(json.loads(body).get("retry_after", 3.0))
                        except Exception:
                            retry_after = 3.0
                        if attempt < 2:
                            await asyncio.sleep(retry_after)
                            continue
                        return False, "Rate limited by the ERLC API."
                    body = (await resp.text()).replace(PRC_SERVER_KEY, "[REDACTED]")
                    return False, f"ERLC API error {resp.status}: {body[:300]}"
            except Exception as exc:
                if attempt < 2:
                    await asyncio.sleep(2.0)
                    continue
                return False, f"Failed to reach the ERLC API: {exc}"
    return False, "Unknown error contacting the ERLC API."

async def pm_player(username: str, message: str) -> tuple[bool, str]:
    """Send an in-game private message to a player."""
    return await send_command(f":pm {username} {message}")

async def resolve_roblox(username: str) -> Optional[dict]:
    """
    Resolve a Roblox username to {'id', 'name', 'displayName'} or None.
    Uses the official username->id batch endpoint.
    """
    url = "https://users.roblox.com/v1/usernames/users"
    payload = {"usernames": [username], "excludeBannedUsers": False}
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=10)) as r:
                if r.status != 200:
                    return None
                data = (await r.json()).get("data", [])
                if not data:
                    return None
                first = data[0]
                return {
                    "id": str(first.get("id")),
                    "name": first.get("name"),
                    "displayName": first.get("displayName"),
                }
    except Exception as exc:
        log.warning("[erlc] resolve_roblox(%s) failed: %s", username, exc)
        return None

def _extract_roblox_name(raw: str) -> str:
    """Extract the Roblox username from a prefixed nickname.

    Handles formats like:
        'M | annoyaxis'   -> 'annoyaxis'
        'SHR - annoyaxis' -> 'annoyaxis'
        'M · annoyaxis'   -> 'annoyaxis'
        'annoyaxis'       -> 'annoyaxis'
    """
    for sep in ("|", "-", "·"):
        if sep in raw:
            return raw.rsplit(sep, 1)[-1].strip()
    return raw.strip()

def roblox_name_of(member: discord.Member) -> str:
    """The member's verified Roblox username (their server nickname)."""
    raw = member.nick or getattr(member, "global_name", None) or member.name
    return _extract_roblox_name(raw)

def find_member_by_roblox(guild: discord.Guild, username: str) -> Optional[discord.Member]:
    """Find a guild member whose verified nickname matches a Roblox username."""
    if guild is None or not username:
        return None
    target = username.lower()
    for member in guild.members:
        if _extract_roblox_name(member.nick or "").lower() == target:
            return member
    for member in guild.members:
        candidate = _extract_roblox_name(
            getattr(member, "global_name", None) or member.name or ""
        ).lower()
        if candidate == target:
            return member
    return None

def fmt_duration(seconds: Optional[int]) -> str:
    """Format seconds as 'Xh Xm Xs', dropping leading zero units."""
    seconds = int(seconds or 0)
    if seconds < 0:
        seconds = 0
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    parts = []
    if h:
        parts.append(f"{h}h")
    if m or h:
        parts.append(f"{m}m")
    parts.append(f"{s}s")
    return " ".join(parts)

def fmt_hours(seconds: Optional[int]) -> str:
    """Format seconds as a compact 'Xh Xm' (used in leaderboards / summaries)."""
    seconds = int(seconds or 0)
    h, rem = divmod(seconds, 3600)
    m = rem // 60
    return f"{h}h {m}m"

def fmt_minutes(minutes: Optional[int]) -> str:
    """Format a minute count as 'Xd Xh Xm' (used for tempban durations)."""
    minutes = int(minutes or 0)
    d, rem = divmod(minutes, 1440)
    h, m = divmod(rem, 60)
    parts = []
    if d:
        parts.append(f"{d}d")
    if h:
        parts.append(f"{h}h")
    if m or not parts:
        parts.append(f"{m}m")
    return " ".join(parts)

def parse_duration(text: str) -> Optional[int]:
    """
    Parse '30m', '1h', '2h30m', '1d', '45s' -> total minutes (int) or None.
    Used for tempban durations.
    """
    if not text:
        return None
    text = text.strip().lower()
    units = {"s": 1 / 60, "m": 1, "h": 60, "d": 1440}
    total = 0.0
    num = ""
    matched = False
    for ch in text:
        if ch.isdigit():
            num += ch
        elif ch in units and num:
            total += int(num) * units[ch]
            num = ""
            matched = True
        else:
            return None
    if num:
        total += int(num)
        matched = True
    if not matched:
        return None
    minutes = int(round(total))
    return minutes if minutes > 0 else None

def _nth_weekday_of_month(year: int, month: int, weekday: int, n: int) -> int:
    """Day-of-month of the nth given weekday (Mon=0..Sun=6) in a month."""
    first = datetime(year, month, 1)
    offset = (weekday - first.weekday()) % 7
    return 1 + offset + (n - 1) * 7

def _eastern_offset_for_local(dt_local: datetime) -> int:
    """UTC offset (in hours) for an ET-local naive datetime. EDT=-4, EST=-5."""
    y = dt_local.year
    dst_start = datetime(y, 3, _nth_weekday_of_month(y, 3, 6, 2), 2)
    dst_end = datetime(y, 11, _nth_weekday_of_month(y, 11, 6, 1), 2)
    return -4 if dst_start <= dt_local < dst_end else -5

def _eastern_offset_for_utc(dt_utc: datetime) -> int:
    y = dt_utc.year
    dst_start = datetime(y, 3, _nth_weekday_of_month(y, 3, 6, 2), 7)
    dst_end = datetime(y, 11, _nth_weekday_of_month(y, 11, 6, 1), 6)
    return -4 if dst_start <= dt_utc < dst_end else -5

def eastern_now() -> datetime:
    utc = datetime.now(timezone.utc).replace(tzinfo=None)
    return utc + timedelta(hours=_eastern_offset_for_utc(utc))

def _et_to_unix(dt_local: datetime) -> int:
    off = _eastern_offset_for_local(dt_local)
    utc = (dt_local - timedelta(hours=off)).replace(tzinfo=timezone.utc)
    return int(utc.timestamp())

def _unix_to_et(unix: int) -> datetime:
    utc = datetime.fromtimestamp(unix, tz=timezone.utc).replace(tzinfo=None)
    return utc + timedelta(hours=_eastern_offset_for_utc(utc))

def next_wave_reset_unix(after_unix: int) -> int:
    """
    The next Sunday 12:00 America/New_York strictly after ``after_unix``,
    returned as a unix timestamp.
    """
    et = _unix_to_et(after_unix)
    days_ahead = (SHIFTS["wave_reset_day"] - et.weekday()) % 7
    target = (et + timedelta(days=days_ahead)).replace(
        hour=SHIFTS["wave_reset_hour"], minute=0, second=0, microsecond=0
    )
    if target <= et:
        target += timedelta(days=7)
    return _et_to_unix(target)

class Database:
    def __init__(self):
        try:
            import certifi
            self.client = motor.motor_asyncio.AsyncIOMotorClient(MONGO_URL, tlsCAFile=certifi.where())
        except Exception:
            self.client = motor.motor_asyncio.AsyncIOMotorClient(
                MONGO_URL, tls=True, tlsAllowInvalidCertificates=True
            )
        db = self.client["florida_bot"]
        self.shifts = db["shifts"]
        self.punishments = db["punishments"]
        self.bolos = db["bolos"]
        self.waves = db["waves"]
        self.counters = db["counters"]
        self.config = db["erlc_config"]

    async def next_case_id(self) -> int:
        doc = await self.counters.find_one_and_update(
            {"_id": "case_id"},
            {"$inc": {"seq": 1}},
            upsert=True,
            return_document=True,
        )
        return int(doc["seq"])

    async def get_config(self, key: str, default=None):
        doc = await self.config.find_one({"_id": key})
        return doc if doc else (default if default is not None else {})

    async def set_config(self, key: str, data: dict) -> None:
        await self.config.update_one({"_id": key}, {"$set": data}, upsert=True)

    async def get_bolo_mention_roles(self) -> list[int]:
        doc = await self.config.find_one({"_id": "bolo"})
        return list(doc.get("roles", [])) if doc else []

    async def get_active_wave(self) -> dict:
        wave = await self.waves.find_one({"active": True})
        if not wave:
            now = int(time.time())
            res = await self.waves.insert_one({"start_time": now, "end_time": None, "active": True})
            wave = await self.waves.find_one({"_id": res.inserted_id})
        return wave

    async def rotate_wave_if_needed(self) -> bool:
        """Close the active wave and open a new one if past the weekly reset."""
        wave = await self.get_active_wave()
        boundary = next_wave_reset_unix(int(wave["start_time"]))
        now = int(time.time())
        if now >= boundary:
            await self.waves.update_one(
                {"_id": wave["_id"]}, {"$set": {"active": False, "end_time": now}}
            )
            await self.waves.insert_one({"start_time": now, "end_time": None, "active": True})
            return True
        return False

    async def wave_number(self, wave: dict) -> int:
        """1-based ordinal of a wave (oldest = #1)."""
        return await self.waves.count_documents({"start_time": {"$lte": int(wave["start_time"])}})

db = Database()

async def execute_punishment(
    bot: discord.Client,
    *,
    ptype: str,
    roblox_username: str,
    roblox_id: Optional[str],
    reason: str,
    duration_minutes: Optional[int] = None,
    moderator_discord_id: Optional[int] = None,
    moderator_roblox_username: Optional[str] = None,
    moderator_display: Optional[str] = None,
) -> dict:
    """
    The single source of truth for issuing a punishment. Used identically by
    /punishments create, /erlc tempban and the in-game :log parser.

    Steps: assign Case ID -> store -> execute in-game action -> in-game PM ->
    post to punishment_logs (and erlc_kickban_logs for kick/ban/tempban).

    Returns {'case_id', 'ingame_ok', 'ingame_msg'}.
    """
    meta = PUNISH_META[ptype]
    now = int(time.time())
    case_id = await db.next_case_id()

    doc = {
        "case_id": case_id,
        "roblox_username": roblox_username,
        "roblox_id": str(roblox_id) if roblox_id else None,
        "type": ptype,
        "reason": reason,
        "duration_minutes": duration_minutes,
        "moderator_discord_id": str(moderator_discord_id) if moderator_discord_id else None,
        "moderator_roblox_username": moderator_roblox_username,
        "timestamp": now,
        "voided": False,
    }
    if ptype == "Tempban":
        doc["end_unix"] = now + int(duration_minutes or 0) * 60
        doc["unbanned"] = False
    await db.punishments.insert_one(doc)

    ingame_ok, ingame_msg = True, ""
    if meta["ingame"]:
        ingame_ok, ingame_msg = await send_command(f"{meta['ingame']} {roblox_username}")

    ptype_verb = {"Warn": "warned", "Kick": "kicked", "Ban": "banned", "Tempban": "tempbanned"}
    mod_name = moderator_roblox_username or "Staff"
    dur_str = f" Duration: {fmt_minutes(duration_minutes)}." if (ptype == "Tempban" and duration_minutes) else ""
    await pm_player(
        roblox_username,
        f"You have been {ptype_verb.get(ptype, 'punished')} by {mod_name} for {reason}.{dur_str}"
    )

    mod_display = moderator_display or (
        f"`{moderator_roblox_username}`" if moderator_roblox_username else "Unknown"
    )

    prior = await db.punishments.count_documents({
        "roblox_username": {"$regex": f"^{re.escape(roblox_username)}$", "$options": "i"},
        "voided": {"$ne": True},
    })
    prior = max(0, prior - 1)
    profile = (f"[`{roblox_username}`](https://www.roblox.com/users/{roblox_id}/profile)"
               if roblox_id else f"`{roblox_username}`")

    log_lines = [
        f"{E.MEMBER} **Player:** {profile}",
        f"{E.SHIFT} **Roblox ID:** `{roblox_id or 'Unknown'}`",
        f"{E.MEMBER} **Moderator:** {mod_display}",
        f"{E.WARNING} **Reason:** {reason}",
        f"{E.HISTORY} **Prior Records:** {prior}",
    ]
    if ptype == "Tempban" and duration_minutes:
        log_lines.append(f"{E.TEMPBAN} **Duration:** {fmt_minutes(duration_minutes)}")
        log_lines.append(f"{E.CLOCK_OUT} **Expires:** <t:{doc['end_unix']}:R>")
    log_body = "\n".join(log_lines)

    await send_channel(bot, CHANNELS["punishment_logs"], panel(
        title=(f"{meta['emoji']} **{ptype.upper()} | Case #{case_id}**\n"
               f"-# Roblox player actioned by {mod_display}"),
        body=log_body,
        foot=footer(f"Case #{case_id}"),
        accent=meta["color"],
    ), mention_roles=None)

    if meta["ingame"]:
        status = f"{E.SUCCESS} Executed" if ingame_ok else f"{E.ERROR} Failed"
        kb_body = (
            f"{E.MEMBER} **Player:** `{roblox_username}`\n"
            f"{E.PUNISH} **Command:** `{meta['ingame']} {roblox_username}`\n"
            f"{E.ACTIVE} **Status:** {status}"
        )
        if not ingame_ok and ingame_msg:
            kb_body += f"\n-# {ingame_msg}"
        await send_channel(bot, CHANNELS["erlc_kickban_logs"], panel(
            title=f"{meta['emoji']} **In-Game {ptype} — Case #{case_id}**",
            body=kb_body,
            foot=footer(f"Case #{case_id}"),
            accent=meta["color"],
        ))

    return {"case_id": case_id, "ingame_ok": ingame_ok, "ingame_msg": ingame_msg}
