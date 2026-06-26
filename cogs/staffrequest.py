
from __future__ import annotations

import logging
import os
from typing import Any

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

log = logging.getLogger("florida-staffrequest")

PRC_SERVER_KEY        = os.getenv("PRC_SERVER_KEY", "")
PRC_BASE              = "https://api.erlc.gg/v1"

STAFF_REQUEST_CHANNEL = 1507417212691025931
STAFF_ROLE_ID         = 1507418682597572718
HIGH_RANK_ROLE_ID     = 1507418641099001911
ON_DUTY_ROLE_ID       = 1507418616511856663

ACCENT_COLOR = 0x2B2D31

STAFF_PERMISSIONS = {
    "Server Moderator",
    "Server Administrator",
    "Server Owner",
}

def _container(*comps: dict, accent: int | None = None) -> dict:
    d: dict[str, Any] = {"type": 17, "components": list(comps)}
    if accent is not None:
        d["accent_color"] = accent
    return d

def _text(content: str) -> dict:
    return {"type": 10, "content": content}

def _sep(spacing: int = 1, divider: bool = True) -> dict:
    return {"type": 14, "spacing": spacing, "divider": divider}

def _row(*items: dict) -> dict:
    return {"type": 1, "components": list(items)}

def _btn(label: str, cid: str, style: int, *, disabled: bool = False) -> dict:
    return {"type": 2, "label": label, "custom_id": cid, "style": style, "disabled": disabled}

def _v2(*comps: dict) -> dict:
    return {"flags": 32768, "components": list(comps)}

async def _rest_post(token: str, channel_id: int, payload: dict) -> dict:
    async with aiohttp.ClientSession() as session:
        async with session.post(
            f"https://discord.com/api/v10/channels/{channel_id}/messages",
            headers={"Authorization": f"Bot {token}", "Content-Type": "application/json"},
            json=payload,
        ) as resp:
            data = await resp.json()
            if not resp.ok:
                log.warning("[STAFF-REQ] REST post failed %s: %s", resp.status, data)
            return data

async def _rest_patch(token: str, channel_id: int, message_id: int, payload: dict) -> dict:
    async with aiohttp.ClientSession() as session:
        async with session.patch(
            f"https://discord.com/api/v10/channels/{channel_id}/messages/{message_id}",
            headers={"Authorization": f"Bot {token}", "Content-Type": "application/json"},
            json=payload,
        ) as resp:
            data = await resp.json()
            if not resp.ok:
                log.warning("[STAFF-REQ] REST patch failed %s: %s", resp.status, data)
            return data

async def fetch_erlc_stats() -> tuple[int, int]:
    """Fetch the current ERLC player count and in-game staff count from PRC API."""
    try:
        async with aiohttp.ClientSession() as session:
            headers = {"Server-Key": PRC_SERVER_KEY, "Accept": "*/*"}
            async with session.get(
                f"{PRC_BASE}/server/players",
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=8),
            ) as resp:
                if resp.status != 200:
                    return 0, 0
                data = await resp.json()
                
        players = data if isinstance(data, list) else data.get("Players", [])
        
        in_game_staff = 0
        for p in players:
            if p.get("Permission", "Normal") != "Normal":
                in_game_staff += 1
                
        return len(players), in_game_staff
    except Exception as e:
        log.warning(f"[STAFF-REQ] Failed to fetch ERLC stats: {e}")
        return 0, 0

def build_request_payload(
    *,
    requester_name: str,
    requester_mention: str,
    reason: str,
    on_duty: int,
    playercount: int,
    in_game_staff: int,
    responders: list[str] | None = None,
    ping_role_id: int | None = None
) -> dict:
    """Build the Components v2 payload for a staff request."""

    ping_str = f"<@&{ping_role_id}> " if ping_role_id else ""
    body = (
        f"{ping_str}**Staff Request from {requester_name}**\n\n"
        f"{requester_mention} needs assistance in-game, "
        f"please respond below if you can assist.\n\n"
        f"```\nReason: {reason}\n```"
    )

    stats = (
        f"<:briefcase:1508172111833989344> **On Duty:** {on_duty}  ​ ​ ​ ​ ​ "
        f"<:Member:1507419550507995227> **Playercount:** {playercount}  ​ ​ ​ ​ ​ "
        f"<:MP_Shield:1507419546124947617> **In-Game Staff:** {in_game_staff}"
    )

    comps: list[dict] = [
        _text(body),
        _sep(),
        _text(stats),
    ]

    if responders:
        resp_lines = "\n".join(f"<:check_mark:1507419575371956295> **{name}** is attending this request." for name in responders)
        comps.append(_sep())
        comps.append(_text(resp_lines))

    comps.append(_sep())
    comps.append(_row(_btn("Respond", "staff_request_respond", 2)))

    return _v2(_container(*comps, accent=ACCENT_COLOR))

class StaffRequest(commands.Cog):
    """Los Angeles Roleplay — Staff Request System (Components v2)."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self._responders: dict[int, list[str]] = {}
        self._requests: dict[int, dict] = {}

    staff_group = app_commands.Group(
        name="staff",
        description="Staff commands",
    )

    @staff_group.command(name="request", description="Send a staff request to the staff channel.")
    @app_commands.describe(reason="Why do you need staff? Explain the situation.")
    async def staff_request(self, interaction: discord.Interaction, reason: str):
        high_rank_role = interaction.guild.get_role(HIGH_RANK_ROLE_ID)
        if high_rank_role not in interaction.user.roles:
            await interaction.response.send_message(
                embed=discord.Embed(
                    description="<:X_:1507419580283486258> You do not have permission to use this command.",
                    color=0xED4245,
                ),
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)

        on_duty_role = interaction.guild.get_role(ON_DUTY_ROLE_ID)
        on_duty_count = len(on_duty_role.members) if on_duty_role else 0
        in_game_staff = on_duty_count

        playercount, in_game_staff = await fetch_erlc_stats()

        payload = build_request_payload(
            requester_name=interaction.user.display_name,
            requester_mention=interaction.user.mention,
            reason=reason,
            on_duty=on_duty_count,
            playercount=playercount,
            in_game_staff=in_game_staff,
            ping_role_id=STAFF_ROLE_ID,
        )

        result = await _rest_post(
            self.bot.http.token,
            STAFF_REQUEST_CHANNEL,
            payload,
        )

        msg_id = int(result.get("id", 0))
        if not msg_id:
            await interaction.followup.send(
                embed=discord.Embed(
                    description="<:X_:1507419580283486258> Failed to send staff request.",
                    color=0xED4245,
                ),
                ephemeral=True,
            )
            log.error("[STAFF-REQ] Failed to post request: %s", result)
            return

        self._responders[msg_id] = []
        self._requests[msg_id] = {
            "requester_name": interaction.user.display_name,
            "requester_mention": interaction.user.mention,
            "reason": reason,
            "on_duty": on_duty_count,
            "playercount": playercount,
            "in_game_staff": in_game_staff,
        }

        await interaction.followup.send(
            embed=discord.Embed(
                description="<:check_mark:1507419575371956295> **Staff request sent!** Staff have been notified.",
                color=0x57F287,
            ),
            ephemeral=True,
        )

        log.info(
            "[STAFF-REQ] %s (%s) sent a staff request — reason: %s",
            interaction.user, interaction.user.id, reason,
        )

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.type != discord.InteractionType.component:
            return

        cid = interaction.data.get("custom_id", "")
        if cid != "staff_request_respond":
            return

        msg_id = interaction.message.id
        responder_name = interaction.user.display_name

        if msg_id in self._responders and responder_name in self._responders[msg_id]:
            await interaction.response.send_message(
                "⚠️ You are already attending this request.", ephemeral=True
            )
            return

        if msg_id not in self._responders:
            self._responders[msg_id] = []
        self._responders[msg_id].append(responder_name)

        if msg_id in self._requests:
            meta = self._requests[msg_id]
            updated = build_request_payload(
                requester_name=meta["requester_name"],
                requester_mention=meta["requester_mention"],
                reason=meta["reason"],
                on_duty=meta["on_duty"],
                playercount=meta["playercount"],
                in_game_staff=meta["in_game_staff"],
                responders=self._responders[msg_id],
            )
        else:
            await interaction.response.send_message(
                f"<:check_mark:1507419575371956295> **{responder_name}** is now attending this request.", ephemeral=False
            )
            return

        await _rest_patch(
            self.bot.http.token,
            interaction.channel_id,
            msg_id,
            updated,
        )

        await interaction.response.send_message(
            f"<:check_mark:1507419575371956295> **{responder_name}** is now attending this request.",
            ephemeral=True,
        )

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(StaffRequest(bot))
