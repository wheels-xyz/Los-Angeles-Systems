from __future__ import annotations

import aiohttp
import discord
from discord.ext import commands

E_LOGO    = "<:lancrp:1507495868482191411>"
E_MEMBERS = "<:Arrow:1507419535894904958>"
E_ONLINE  = "<:Arrow:1507419535894904958>"
E_BOOST   = "<:Arrow:1507419535894904958>"

def _container(*comps: dict, accent: int | None = None) -> dict:
    d: dict = {"type": 17, "components": list(comps)}
    if accent is not None:
        d["accent_color"] = accent
    return d

def _text(content: str) -> dict:
    return {"type": 10, "content": content}

def _sep(spacing: int = 1, divider: bool = True) -> dict:
    return {"type": 14, "spacing": spacing, "divider": divider}

def _v2(*comps: dict) -> dict:
    return {"flags": 32768, "components": list(comps)}

class MemberCount(commands.Cog):
    """Server statistics command using Components v2."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def _rest_post(self, channel_id: int, payload: dict) -> dict:
        async with aiohttp.ClientSession() as s:
            r = await s.post(
                f"https://discord.com/api/v10/channels/{channel_id}/messages",
                headers={
                    "Authorization": f"Bot {self.bot.http.token}",
                    "Content-Type":  "application/json",
                },
                json=payload,
            )
            if r.status == 204:
                return {}
            return await r.json()

    @commands.command(name="membercount", aliases=["mc"])
    async def membercount(self, ctx: commands.Context) -> None:
        guild = ctx.guild
        if guild is None:
            return

        total   = guild.member_count or 0
        online  = sum(
            1 for m in guild.members
            if m.status != discord.Status.offline and not m.bot
        )
        boosts  = guild.premium_subscription_count or 0

        payload = _v2(
            _container(
                _text(
                    f"## {E_LOGO} Server Statistics\n"
                    f"-# {guild.name}"
                ),
                _sep(),
                _text(
                    f"{E_MEMBERS} **Members**\n"
                    f"```{total:,}```"
                ),
                _sep(divider=False),
                _text(
                    f"{E_ONLINE} **Online**\n"
                    f"```{online:,}```"
                ),
                _sep(divider=False),
                _text(
                    f"{E_BOOST} **Boosts**\n"
                    f"```{boosts:,}```"
                ),
                _sep(),
                _text(f"-# Requested by {ctx.author.mention}"),
                accent=0x3498DB,
            )
        )

        await self._rest_post(ctx.channel.id, payload)

        try:
            await ctx.message.delete()
        except discord.Forbidden:
            pass

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(MemberCount(bot))
