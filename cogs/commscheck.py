import os
import asyncio
import logging
import discord
import aiohttp
from discord.ext import commands, tasks
from dotenv import load_dotenv

load_dotenv()
PRC_SERVER_KEY = os.getenv("PRC_SERVER_KEY")

LOG_CHANNEL_ID = 1507417114603163892
GUILD_ID = 1507415735247573052

log = logging.getLogger("commscheck")

E_LOGO      = "<:lancrp:1507495868482191411>"
E_CHECK     = "<:check_mark:1507419575371956295>"
E_XMARK     = "<:X_:1507419580283486258>"
E_WARNING   = "<:warning:1507419751075283005>"
E_SIREN     = "<:siren:1508172170784674043>"
E_STATS     = "<:stats:1507419613498179755>"
E_MEMBER    = "<:Member:1507419550507995227>"
E_MICROPHONE = "<:microphone:1508175954344677406>"

EMBED_COLOR = 0x5865F2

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
    """Standard Components v2 payload."""
    return {"flags": 32768, "components": list(comps)}

class CommsCheck(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.is_running = False

    async def cog_load(self):
        self.comms_loop.start()
        self.is_running = True

    def cog_unload(self):
        self.comms_loop.cancel()

    async def _post_v2(self, channel_id: int, payload: dict) -> dict:
        async with aiohttp.ClientSession() as s:
            async with s.post(
                f"https://discord.com/api/v10/channels/{channel_id}/messages",
                headers={
                    "Authorization": f"Bot {self.bot.http.token}",
                    "Content-Type":  "application/json",
                },
                json=payload,
            ) as resp:
                if resp.status == 204:
                    return {}
                try:
                    data = await resp.json(content_type=None)
                except Exception:
                    return {}
                if not resp.ok:
                    log.warning("[COMMS] REST POST → %s | %s", resp.status, data)
                return data if isinstance(data, dict) else {}

    @commands.command(name="testcomms")
    @commands.has_permissions(administrator=True)
    async def testcomms(self, ctx):
        await ctx.send("Forcing comms check...")
        await self.run_comms_check()
        await ctx.send("Comms check finished.")

    @tasks.loop(minutes=3)
    async def comms_loop(self):
        await self.run_comms_check()

    async def run_comms_check(self):
        players = await self.fetch_prc_players()
        if not players:
            return

        not_in_comms = []
        
        guild = self.bot.get_guild(GUILD_ID)
        member_names = set()
        if guild:
            for m in guild.members:
                member_names.add(m.display_name.lower())
                member_names.add(m.name.lower())
                if m.global_name:
                    member_names.add(m.global_name.lower())
        else:
            log.warning("Guild not found, cannot check members.")

        async with aiohttp.ClientSession() as session:
            for p in players:
                player_str = p.get("Player", "")
                if ":" not in player_str:
                    continue
                username, roblox_id = player_str.split(":", 1)
                
                is_in_discord = False
                if guild and username.lower() in member_names:
                    is_in_discord = True

                if not is_in_discord:
                    not_in_comms.append(username)
                
                await asyncio.sleep(0.01)
            
            if not_in_comms:
                target_players = ",".join(not_in_comms)
                await self.send_prc_pm(session, target_players)
        
        total    = len(players)
        missing  = len(not_in_comms)
        in_comms = total - missing

        body_lines = [
            f"## {E_SIREN} Comms Check Report",
        ]

        status_lines = [
            f"{E_STATS} **Players Scanned:** `{total}`",
            f"{E_CHECK} **In Comms:** `{in_comms}`",
            f"{E_XMARK} **Not in Comms:** `{missing}`",
        ]

        alert_comps = []
        if not_in_comms:
            names_str = ", ".join(f"`{n}`" for n in not_in_comms)
            if len(names_str) > 1024:
                names_str = names_str[:1020] + "..."
            alert_comps = [
                _sep(),
                _text(f"{E_MICROPHONE} **Players Alerted**\n{names_str}"),
            ]

        accent = 0x00FF3F if missing == 0 else 0xFF6B35

        payload = _v2(
            _container(
                _text("\n".join(body_lines)),
                _sep(),
                _text("\n".join(status_lines)),
                *alert_comps,
                _sep(),
                _text(f"-# {E_LOGO} Los Angeles Roleplay — Automated Comms Check"),
                accent=accent,
            )
        )

        await self._post_v2(LOG_CHANNEL_ID, payload)

    async def fetch_prc_players(self):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    "https://api.erlc.gg/v1/server/players",
                    headers={"Server-Key": PRC_SERVER_KEY}
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        if isinstance(data, list):
                            players = data
                        else:
                            players = data.get("Players", [])
                        return players
        except Exception as e:
            log.error(f"Error fetching PRC players: {e}")
        return []

    async def send_prc_pm(self, session, targets):
        import json
        try:
            command = f":pm {targets} A kick will be starting soon to everyone not in our comms, join now to prevent that. Code: lancrp"
            for attempt in range(3):
                async with session.post(
                    "https://api.erlc.gg/v1/server/command",
                    json={"command": command},
                    headers={"Server-Key": PRC_SERVER_KEY, "Content-Type": "application/json"}
                ) as resp:
                    text = await resp.text()
                    if resp.status == 200:
                        log.info(f"PM Command sent successfully. Response: {text}")
                        return
                    elif resp.status == 429:
                        try:
                            json_data = json.loads(text)
                            retry_after = json_data.get("retry_after", 3.0)
                        except:
                            retry_after = 3.0
                            
                        if attempt < 2:
                            log.warning(f"Rate limited on PM command. Retrying after {retry_after}s...")
                            await asyncio.sleep(retry_after)
                            continue
                        else:
                            safe_text = text.replace(PRC_SERVER_KEY, "[REDACTED]")
                            log.error(f"Failed to send PM after 3 attempts. Status: {resp.status}, Response: {safe_text}")
                            return
                    else:
                        safe_text = text.replace(PRC_SERVER_KEY, "[REDACTED]")
                        log.error(f"Failed to send PM. Status: {resp.status}, Response: {safe_text}")
                        return
        except Exception as e:
            log.error(f"Error sending PM to {targets} on attempt {attempt+1}: {e}")

async def setup(bot):
    await bot.add_cog(CommsCheck(bot))
