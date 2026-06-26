
import sys
import discord
from discord.ext import commands
import aiohttp

OWNER_IDS = {597419454665588746}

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

class Restart(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def _post_v2(self, channel_id: int, payload: dict) -> dict:
        """Send a Components v2 message via REST."""
        async with aiohttp.ClientSession() as s:
            async with s.post(
                f"https://discord.com/api/v10/channels/{channel_id}/messages",
                headers={
                    "Authorization": f"Bot {self.bot.http.token}",
                    "Content-Type": "application/json",
                },
                json=payload,
            ) as resp:
                if resp.status == 204:
                    return {}
                try:
                    data = await resp.json()
                except Exception:
                    return {}
                return data if isinstance(data, dict) else {}

    @commands.command(name="restart", aliases=["reboot"])
    async def cmd_restart(self, ctx: commands.Context):
        """Restart the bot. Owner only."""
        if ctx.author.id not in OWNER_IDS:
            await ctx.send("<:X_:1507419580283486258> You cannot run this command.")
            return

        payload = _v2(
            _container(
                _text("## <:lancrp:1507495868482191411> System Restart"),
                _sep(),
                _text("> <a:loading:1507419662378471668> **Restarting Services...**\n> Please wait while the bot is rebooting. It will be back online shortly."),
                _sep(),
                _text("-# Los Angeles Roleplay — System Management"),
                accent=0x254DA2,
            )
        )
        await self._post_v2(ctx.channel.id, payload)

        await self.bot.close()
        sys.exit(0)

async def setup(bot: commands.Bot):
    await bot.add_cog(Restart(bot))
