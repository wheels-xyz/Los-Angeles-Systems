from __future__ import annotations

import asyncio
import json
import logging
import random
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Optional

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands
import motor.motor_asyncio
import certifi
import os
from dotenv import load_dotenv

load_dotenv()
MONGO_URL = os.getenv("MONGO_URL", "")

log = logging.getLogger("florida-giveaways")

REQUIRED_ROLE_ID = 1489631759816462550

FOOTER_IMG = (
    "https://media.discordapp.net/attachments/1497469230797295636/"
    "1497481837562298398/image_6.png?ex=69eeffa3&is=69edae23&"
    "hm=7b2e36804a5e1402a262edee8df7fce09969476fe50b75b3267a9dbf682ed1a5&"
    "=&format=webp&quality=lossless"
)

EMO_CONFETTI = {"id": "1507419560448491763", "name": "1345270780174270514"}
EMO_GIFT     = {"id": "1507419736349347890", "name": "whitepackage"}
EMO_TICK     = {"id": "1507419575371956295", "name": "check_mark"}
EMO_PERSON   = {"id": "1507419722516529383", "name": "person"}
EMO_CROSS    = {"id": "1507419580283486258", "name": "X_"}
EMO_ARROW    = {"id": "1507419535894904958", "name": "Arrow"}

E_CONFETTI = "<:1345270780174270514:1507419560448491763>"
E_GIFT     = "<:whitepackage:1507419736349347890>"
E_TICK     = "<:check_mark:1507419575371956295>"
E_CROSS    = "<:X_:1507419580283486258>"
E_ARROW    = "<:Arrow:1507419535894904958>"

class GiveawaysDB:
    def __init__(self):
        self.client = motor.motor_asyncio.AsyncIOMotorClient(
            MONGO_URL, tlsCAFile=certifi.where()
        )
        self.db = self.client["florida_bot"]
        self.col = self.db["giveaways"]
        
    async def get_all(self):
        cursor = self.col.find({})
        docs = await cursor.to_list(length=None)
        return {doc["_id"]: doc for doc in docs}

    async def get(self, gid: str):
        return await self.col.find_one({"_id": gid})

    async def save(self, gid: str, data: dict):
        data["_id"] = gid
        await self.col.update_one({"_id": gid}, {"$set": data}, upsert=True)

def parse_duration(text: str) -> timedelta | None:
    pattern = re.compile(
        r"(?:(\d+)\s*d(?:ays?)?)?\s*"
        r"(?:(\d+)\s*h(?:ours?)?)?\s*"
        r"(?:(\d+)\s*m(?:in(?:utes?)?)?)?\s*"
        r"(?:(\d+)\s*s(?:ec(?:onds?)?)?)?",
        re.IGNORECASE,
    )
    m = pattern.fullmatch(text.strip())
    if not m or not any(m.groups()):
        return None
    delta = timedelta(
        days=int(m.group(1) or 0),
        hours=int(m.group(2) or 0),
        minutes=int(m.group(3) or 0),
        seconds=int(m.group(4) or 0),
    )
    if delta.total_seconds() < 10:
        return None
    return delta

def _container(*comps: dict) -> dict:
    return {"type": 17, "components": list(comps)}

def _text(content: str) -> dict:
    return {"type": 10, "content": content}

def _sep(spacing: int = 2, divider: bool = True) -> dict:
    return {"type": 14, "spacing": spacing, "divider": divider}

def _sep_plain() -> dict:
    return {"type": 14, "divider": False}

def _row(*items: dict) -> dict:
    return {"type": 1, "components": list(items)}

def _btn(label: str, cid: str, style: int, emoji: dict, *, disabled: bool = False) -> dict:
    return {
        "type": 2, "label": label, "custom_id": cid,
        "style": style, "emoji": emoji, "disabled": disabled,
    }

def _media(url: str) -> dict:
    return {"type": 12, "items": [{"media": {"url": url}}]}

def _v2(*comps: dict) -> dict:
    return {"flags": 32768, "components": list(comps)}

def build_active_payload(
    *,
    prize: str,
    winner_count: int,
    end_ts: int,
    entries: int,
    server_invite: str | None = None,
    required_role_id: int | None = None,
    ping_content: str | None = None,
) -> dict:
    plural_w = "s" if winner_count != 1 else ""

    title = f"## {prize}"

    desc = (
        f"To be eligible to **win** this giveaway you must **follow** all requirements. "
        f"This giveaway is not sponsored by **Los Angeles Roleplay** unless said so."
    )

    details = (
        f"{E_GIFT} **Prize:** {prize}\n"
        f"{E_ARROW} **Winners:** {winner_count} winner{plural_w}\n"
        f"{E_ARROW} **Ends:** <t:{end_ts}:F> ( <t:{end_ts}:R> )"
    )

    if ping_content:
        details += f"\n{E_ARROW} **Ping:** {ping_content}"

    comps: list[dict] = [
        _text(title),
        _sep(),
        _text(desc),
        _sep(),
        _text(details),
    ]

    if required_role_id or server_invite:
        comps.append(_sep())
        extras: list[str] = []
        if required_role_id:
            extras.append(f"{E_TICK} You must have <@&{required_role_id}> to enter this giveaway!")
        if server_invite:
            extras.append(f"{E_TICK} You must be in {server_invite} to win this giveaway!")
        comps.append(_text("\n".join(extras)))

    comps += [
        _sep_plain(),
        _row(
            _btn("Enter Giveaway", "giveaway_enter", 2, EMO_CONFETTI),
            _btn(f"  {entries}", "giveaway_participants", 2, EMO_PERSON),
        ),
    ]

    return _v2(_container(*comps))

def build_ended_payload(
    *,
    prize: str,
    winner_count: int,
    end_ts: int,
    entries: int,
    winners_list: list[int],
    server_invite: str | None = None,
    required_role_id: int | None = None,
    ping_content: str | None = None,
) -> dict:
    plural_w = "s" if winner_count != 1 else ""

    if winners_list:
        winner_mentions = " ".join(f"<@{uid}>" for uid in winners_list)
    else:
        winner_mentions = "*No valid entries*"

    title = f"## {prize}"

    desc = (
        f"To be eligible to **win** this giveaway you must **follow** all requirements. "
        f"This giveaway is not sponsored by **Los Angeles Roleplay** unless said so."
    )

    details = (
        f"{E_GIFT} **Prize:** {prize}\n"
        f"{E_ARROW} **Winners:** {winner_mentions}\n"
        f"{E_ARROW} **Ended:** <t:{end_ts}:F>"
    )

    if ping_content:
        details += f"\n{E_ARROW} **Ping:** {ping_content}"

    comps: list[dict] = [
        _text(title),
        _sep(),
        _text(desc),
        _sep(),
        _text(details),
    ]

    if required_role_id or server_invite:
        comps.append(_sep())
        extras: list[str] = []
        if required_role_id:
            extras.append(f"{E_TICK} You must have <@&{required_role_id}> to enter this giveaway!")
        if server_invite:
            extras.append(f"{E_TICK} You must be in {server_invite} to win this giveaway!")
        comps.append(_text("\n".join(extras)))

    comps += [
        _sep_plain(),
        _row(
            _btn("Giveaway Ended", "giveaway_enter_dead", 2, EMO_CROSS, disabled=True),
            _btn(f"  {entries}", "giveaway_participants_dead", 2, EMO_PERSON, disabled=True),
        ),
    ]

    return _v2(_container(*comps))

async def _rest_post(token: str, channel_id: int, payload: dict) -> dict:
    async with aiohttp.ClientSession() as s:
        async with s.post(
            f"https://discord.com/api/v10/channels/{channel_id}/messages",
            headers={"Authorization": f"Bot {token}", "Content-Type": "application/json"},
            json=payload,
        ) as resp:
            data = await resp.json()
            if not resp.ok:
                log.warning("[GIVEAWAY] POST failed %s: %s", resp.status, data)
            return data

async def _rest_patch(token: str, channel_id: int, message_id: int, payload: dict) -> dict:
    async with aiohttp.ClientSession() as s:
        async with s.patch(
            f"https://discord.com/api/v10/channels/{channel_id}/messages/{message_id}",
            headers={"Authorization": f"Bot {token}", "Content-Type": "application/json"},
            json=payload,
        ) as resp:
            data = await resp.json()
            if not resp.ok:
                log.warning("[GIVEAWAY] PATCH failed %s: %s", resp.status, data)
            return data

class Giveaway(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._timers: dict[str, asyncio.Task] = {}
        self.db = GiveawaysDB()

    async def cog_load(self) -> None:
        self.bot.loop.create_task(self._resume_giveaways())

    async def cog_unload(self) -> None:
        for task in self._timers.values():
            task.cancel()
        self._timers.clear()

    async def _save(self, gid: str, data: dict) -> None:
        await self.db.save(gid, data)

    async def _get_by_message(self, message_id: int) -> tuple[str, dict] | tuple[None, None]:
        all_data = await self.db.get_all()
        for gid, ga in all_data.items():
            if ga.get("message_id") == message_id:
                return gid, ga
        return None, None

    async def _get_by_id(self, gid: str) -> dict | None:
        return await self.db.get(gid)

    async def _get_active(self) -> list[tuple[str, dict]]:
        all_data = await self.db.get_all()
        return [(gid, ga) for gid, ga in all_data.items() if not ga.get("ended")]

    async def _resume_giveaways(self) -> None:
        await self.bot.wait_until_ready()
        now = datetime.now(tz=timezone.utc)
        active = await self._get_active()
        for gid, ga in active:
            end_dt = datetime.fromtimestamp(ga["end_time"], tz=timezone.utc)
            remaining = (end_dt - now).total_seconds()
            if remaining <= 0:
                self.bot.loop.create_task(self._end_giveaway(gid))
            else:
                self._timers[gid] = self.bot.loop.create_task(
                    self._giveaway_timer(gid, remaining)
                )
        if active:
            log.info("[GIVEAWAY] Resumed %d active giveaway(s).", len(active))

    async def _giveaway_timer(self, gid: str, seconds: float) -> None:
        try:
            await asyncio.sleep(max(seconds, 0))
            await self._end_giveaway(gid)
        except asyncio.CancelledError:
            pass

    async def _end_giveaway(self, gid: str) -> None:
        ga = await self._get_by_id(gid)
        if ga is None or ga.get("ended"):
            return

        guild = self.bot.get_guild(ga["guild_id"])
        if guild is None:
            return

        entrants: list[int] = ga.get("entrants", [])
        winner_count: int   = ga.get("winner_count", 1)
        required_role_id    = ga.get("required_role_id")

        valid: list[int] = []
        for uid in entrants:
            member = guild.get_member(uid)
            if member is None:
                continue
            if required_role_id:
                role = guild.get_role(required_role_id)
                if role and role not in member.roles:
                    continue
            valid.append(uid)

        winners = random.sample(valid, min(winner_count, len(valid))) if valid else []

        ga["ended"]  = True
        ga["winners"] = winners
        await self._save(gid, ga)

        ended_payload = build_ended_payload(
            prize=ga["prize"],
            winner_count=winner_count,
            end_ts=ga["end_ts"],
            entries=len(entrants),
            winners_list=winners,
            server_invite=ga.get("server_invite"),
            required_role_id=required_role_id,
            ping_content=ga.get("ping_content"),
        )
        await _rest_patch(self.bot.http.token, ga["channel_id"], ga["message_id"], ended_payload)

        if winners:
            winner_mentions = " ".join(f"<@{uid}>" for uid in winners)
            plural_w = "s" if len(winners) != 1 else ""
            announce = _v2(
                _container(
                    _text(
                        f"## {E_CONFETTI} Giveaway Ended!\n\n"
                        f"{E_GIFT} **Prize:** {ga['prize']}\n"
                        f"{E_ARROW} **Winner{plural_w}:** {winner_mentions}\n\n"
                        f"-# Congratulations! Contact staff to claim your prize."
                    )
                )
            )
            async with aiohttp.ClientSession() as s:
                party_emoji = str(discord.utils.get(self.bot.emojis, name="Party")) or "🎉"
                await s.post(
                    f"https://discord.com/api/v10/channels/{ga['channel_id']}/messages",
                    headers={"Authorization": f"Bot {self.bot.http.token}", "Content-Type": "application/json"},
                    json={
                        "content": f"{party_emoji} Congratulations {winner_mentions}!",
                        "allowed_mentions": {"users": [str(uid) for uid in winners]},
                    },
                )
            await _rest_post(self.bot.http.token, ga["channel_id"], announce)
        else:
            no_win = _v2(
                _container(
                    _text(
                        f"## {E_GIFT} Giveaway Ended\n\n"
                        f"{E_CROSS} No valid entries were found — a winner could not be selected."
                    )
                )
            )
            await _rest_post(self.bot.http.token, ga["channel_id"], no_win)

        self._timers.pop(gid, None)
        log.info("[GIVEAWAY] %s ended. Winners: %s", gid, winners)

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.type != discord.InteractionType.component:
            return
        cid = interaction.data.get("custom_id", "")
        if cid == "giveaway_enter":
            await self._handle_enter(interaction)
        elif cid == "giveaway_participants":
            await self._handle_participants(interaction)

    async def _handle_enter(self, interaction: discord.Interaction) -> None:
        x_emoji = str(discord.utils.get(interaction.client.emojis, name="X_")) or "❌"
        gid, ga = await self._get_by_message(interaction.message.id)

        if ga is None:
            await interaction.response.send_message(f"{x_emoji} This giveaway no longer exists.", ephemeral=True)
            return
        if ga.get("ended"):
            await interaction.response.send_message(f"{x_emoji} This giveaway has already ended.", ephemeral=True)
            return

        required_role_id = ga.get("required_role_id")
        if required_role_id and interaction.guild:
            role = interaction.guild.get_role(required_role_id)
            if role and role not in interaction.user.roles:
                await interaction.response.send_message(
                    f"{x_emoji} You need the <@&{required_role_id}> role to enter.", ephemeral=True
                )
                return

        entrants: list[int] = ga.get("entrants", [])
        uid = interaction.user.id

        if uid in entrants:
            entrants.remove(uid)
            msg = "You have **left** the giveaway. Click again to re-enter."
        else:
            entrants.append(uid)
            msg = f"{E_CONFETTI} You're entered! Good luck — click again to withdraw."

        ga["entrants"] = entrants
        await self._save(gid, ga)
        await self._update_message(ga)
        await interaction.response.send_message(msg, ephemeral=True)

    async def _handle_participants(self, interaction: discord.Interaction) -> None:
        _, ga = await self._get_by_message(interaction.message.id)

        if ga is None:
            await interaction.response.send_message("❌ This giveaway no longer exists.", ephemeral=True)
            return

        entrants: list[int] = ga.get("entrants", [])
        if not entrants:
            await interaction.response.send_message(
                "No one has entered yet — be the first!", ephemeral=True
            )
            return

        lines = [f"<@{uid}>" for uid in entrants[:20]]
        if len(entrants) > 20:
            lines.append(f"*…and {len(entrants) - 20} more*")

        embed = discord.Embed(
            title=f"{E_GIFT} Giveaway Entries",
            description="\n".join(lines),
            color=0x254DA2,
        )
        embed.set_footer(text=f"{len(entrants)} total entr{'ies' if len(entrants) != 1 else 'y'}")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    async def _update_message(self, ga: dict) -> None:
        payload = build_active_payload(
            prize=ga["prize"],
            winner_count=ga["winner_count"],
            end_ts=ga["end_ts"],
            entries=len(ga.get("entrants", [])),
            server_invite=ga.get("server_invite"),
            required_role_id=ga.get("required_role_id"),
            ping_content=ga.get("ping_content"),
        )
        await _rest_patch(self.bot.http.token, ga["channel_id"], ga["message_id"], payload)

    giveaway_group = app_commands.Group(name="giveaway", description="Giveaway commands")

    @giveaway_group.command(name="start", description="Start a giveaway.")
    @app_commands.describe(
        prize="The prize being given away.",
        duration="How long the giveaway runs (e.g. 1d, 1h, 10m, 1d12h).",
        winners="Number of winners (default: 1, max: 20).",
        ping="Who to ping when the giveaway posts.",
        role="Ping a specific role.",
        required_role="Role a user must have to enter.",
        server_invite="Optional server link — members must be in this server to claim.",
    )
    @app_commands.choices(ping=[
        app_commands.Choice(name="@everyone", value="everyone"),
        app_commands.Choice(name="@here",     value="here"),
        app_commands.Choice(name="No Ping",   value="none"),
    ])
    async def cmd_start(
        self,
        interaction: discord.Interaction,
        prize: str,
        duration: str,
        winners: Optional[int] = 1,
        ping: Optional[app_commands.Choice[str]] = None,
        role: Optional[discord.Role] = None,
        required_role: Optional[discord.Role] = None,
        server_invite: Optional[str] = None,
    ) -> None:
        x_emoji = str(discord.utils.get(interaction.client.emojis, name="X_")) or "❌"
        if not interaction.user.guild_permissions.manage_events:
            await interaction.response.send_message(
                f"{x_emoji} You do not have permission to use this command.", ephemeral=True
            )
            return

        delta = parse_duration(duration)
        if delta is None:
            await interaction.response.send_message(
                "❌ Invalid duration. Examples: `10m`, `1h`, `2d`, `1d12h30m`", ephemeral=True
            )
            return

        if winners < 1 or winners > 20:
            await interaction.response.send_message(
                "❌ Winner count must be between **1** and **20**.", ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)

        now    = datetime.now(tz=timezone.utc)
        end_dt = now + delta
        end_ts = int(end_dt.timestamp())

        ping_content: str | None = None
        allowed_mentions: dict   = {"parse": []}

        if ping and ping.value == "everyone":
            ping_content = "@everyone"
            allowed_mentions["parse"] = ["everyone"]
        elif ping and ping.value == "here":
            ping_content = "@here"
            allowed_mentions["parse"] = ["everyone"]

        if role:
            ping_content = f"<@&{role.id}>"
            allowed_mentions["roles"] = [str(role.id)]

        payload = build_active_payload(
            prize=prize,
            winner_count=winners,
            end_ts=end_ts,
            entries=0,
            server_invite=server_invite,
            required_role_id=required_role.id if required_role else None,
            ping_content=ping_content,
        )

        result = await _rest_post(self.bot.http.token, interaction.channel_id, payload)
        msg_id = int(result.get("id", 0))

        if not msg_id:
            await interaction.followup.send("❌ Failed to post the giveaway.", ephemeral=True)
            return

        gid = f"ga_{msg_id}"
        await self._save(gid, {
            "message_id":       msg_id,
            "channel_id":       interaction.channel_id,
            "guild_id":         interaction.guild_id,
            "prize":            prize,
            "winner_count":     winners,
            "end_time":         end_dt.timestamp(),
            "end_ts":           end_ts,
            "entrants":         [],
            "ended":            False,
            "winners":          [],
            "server_invite":    server_invite,
            "required_role_id": required_role.id if required_role else None,
            "ping_content":     ping_content,
            "created_at":       now.timestamp(),
        })

        self._timers[gid] = self.bot.loop.create_task(
            self._giveaway_timer(gid, delta.total_seconds())
        )

        await interaction.followup.send(
            f"✅ Giveaway started! Ends <t:{end_ts}:R>.", ephemeral=True
        )
        log.info("[GIVEAWAY] %s created by %s — prize: %s", gid, interaction.user, prize)

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Giveaway(bot))