import os
import time
import logging
import datetime
import asyncio
from typing import Optional, Dict, List

import discord
import aiohttp
from discord.ext import commands, tasks
from dotenv import load_dotenv

load_dotenv()
log = logging.getLogger("melonly")

MELONLY_TOKEN = os.getenv("MELONLY")

FIFTY_FIFTY_ROLE_ID = 1512117611956146336
QUOTA_HOURS = 2
QUOTA_SECONDS = QUOTA_HOURS * 3600
GUILD_ID = 1507415735247573052

E_LOGO      = "<:lancrp:1507495868482191411>"
E_CHECK     = "<:check_mark:1507419575371956295>"
E_XMARK     = "<:X_:1507419580283486258>"
E_STATS     = "<:stats:1507419613498179755>"
E_PUNISH    = "<:punish:1507419751075283005>"
E_MEMBER    = "👮"
E_MEDAL_1   = "🥇" 
E_MEDAL_2   = "🥈"
E_MEDAL_3   = "🥉"

def _container(*comps: dict, accent: int | None = None) -> dict:
    d: dict = {"type": 17, "components": list(comps)}
    if accent is not None:
        d["accent_color"] = accent
    return d

def _text(content: str) -> dict:
    return {"type": 10, "content": content}

def _sep(spacing: int = 1, divider: bool = True) -> dict:
    return {"type": 14, "spacing": spacing, "divider": divider}

def _action_row(*comps: dict) -> dict:
    return {"type": 1, "components": list(comps)}

def _button(label: str, custom_id: str, style: int = 2, disabled: bool = False, emoji: dict | None = None) -> dict:
    d: dict = {"type": 2, "label": label, "style": style, "custom_id": custom_id, "disabled": disabled}
    if emoji:
        d["emoji"] = emoji
    return d

def _v2(*comps: dict) -> dict:
    return {"flags": 32768, "components": list(comps)}

class MelonlyIntegration(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        
        self.cached_shifts: List[dict] = []
        self.cached_members: Dict[str, str] = {}
        self.cache_last_updated = 0
        
        self.reset_loop.start()
        self.cache_loop.start()
        self.activity_check_loop.start()

    def cog_unload(self):
        self.reset_loop.cancel()
        self.cache_loop.cancel()
        self.activity_check_loop.cancel()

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
                    data = await resp.json(content_type=None)
                except Exception:
                    return {}
                if not resp.ok:
                    log.warning("[MELONLY] REST POST → %s | %s", resp.status, data)
                return data if isinstance(data, dict) else {}

    def get_week_start_timestamp(self) -> float:
        now = datetime.datetime.now(datetime.timezone.utc)
        days_since_sunday = (now.weekday() + 1) % 7
        last_sunday = now - datetime.timedelta(days=days_since_sunday)
        last_sunday_start = last_sunday.replace(hour=0, minute=0, second=0, microsecond=0)
        return last_sunday_start.timestamp()

    def parse_timestamp(self, ts) -> float:
        if ts is None:
            return time.time()
        ts = float(ts)
        if ts > 1e11: 
            return ts / 1000.0
        return ts

    def format_time(self, total_seconds: int) -> str:
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        if hours > 0:
            return f"{int(hours)}h {int(minutes)}m"
        return f"{int(minutes)}m"

    @tasks.loop(minutes=10)
    async def cache_loop(self):
        """Silently cache shifts and members in the background."""
        if not MELONLY_TOKEN:
            return
            
        week_start = self.get_week_start_timestamp()
        headers = {"Authorization": f"Bearer {MELONLY_TOKEN}"}
        
        async with aiohttp.ClientSession() as session:
            new_shifts = []
            page = 1
            while True:
                url = f"https://api.melonly.xyz/api/v1/server/shifts?page={page}&limit=100"
                async with session.get(url, headers=headers) as resp:
                    if resp.status != 200:
                        break
                    data = await resp.json()
                    
                    if isinstance(data, list):
                        page_shifts = data
                        total_pages = 1
                    else:
                        page_shifts = data.get("data", [])
                        if isinstance(page_shifts, dict):
                            page_shifts = page_shifts.get("items", [])
                        total_pages = data.get("totalPages", 1)
                        
                    if not page_shifts:
                        break
                    
                    oldest_in_page = float('inf')
                    for shift in page_shifts:
                        created_at = self.parse_timestamp(shift.get("createdAt"))
                        oldest_in_page = min(oldest_in_page, created_at)
                        if created_at >= week_start:
                            new_shifts.append(shift)
                            
                    if oldest_in_page < week_start:
                        break
                        
                    if page >= total_pages:
                        break
                    page += 1

            guild = self.bot.get_guild(GUILD_ID)
            if guild:
                role = guild.get_role(1507418682597572718)
                if role:
                    for member in role.members:
                        if str(member.id) in self.cached_members.values():
                            continue
                            
                        url = f"https://api.melonly.xyz/api/v1/server/members/discord/{member.id}"
                        async with session.get(url, headers=headers) as resp:
                            if resp.status == 200:
                                data = await resp.json()
                                if data.get("id"):
                                    self.cached_members[data.get("id")] = str(member.id)
                        await asyncio.sleep(0.5)
            
            self.cached_shifts = new_shifts
            self.cache_last_updated = time.time()
            log.info(f"[MELONLY] Cached {len(new_shifts)} shifts. Total mapped members: {len(self.cached_members)}.")

    @cache_loop.before_loop
    async def before_cache_loop(self):
        await self.bot.wait_until_ready()

    async def get_user_shift_stats(self, discord_id: int):
        """Calculate stats from the cache."""
        member_id = None
        for m_id, d_id in self.cached_members.items():
            if str(d_id) == str(discord_id):
                member_id = m_id
                break
                
        if not member_id:
            async with aiohttp.ClientSession() as session:
                url = f"https://api.melonly.xyz/api/v1/server/members/discord/{discord_id}"
                headers = {"Authorization": f"Bearer {MELONLY_TOKEN}"}
                async with session.get(url, headers=headers) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        member_id = data.get("id")
                        
        if not member_id:
            return None
            
        total_seconds = 0
        shift_count = 0
        
        for shift in self.cached_shifts:
            if shift.get("memberId") == member_id:
                created_at = self.parse_timestamp(shift.get("createdAt"))
                ended_at = self.parse_timestamp(shift.get("endedAt"))
                shift_dur = ended_at - created_at
                
                breaks = shift.get("breakTimestamps", [])
                for b in breaks:
                    b_start = self.parse_timestamp(b.get("startTime"))
                    b_end = self.parse_timestamp(b.get("endTime"))
                    shift_dur -= (b_end - b_start)
                    
                total_seconds += max(0, shift_dur)
                shift_count += 1
                
        return {
            "total_seconds": int(total_seconds),
            "shift_count": shift_count,
            "member_id": member_id
        }

    @commands.command(name="50/50")
    @commands.has_permissions(administrator=True)
    async def setup_fifty_fifty(self, ctx: commands.Context):
        payload = _v2(
            _container(
                _text(f"## {E_CHECK} 50/50 Roleplay & Moderate"),
                _sep(),
                _text(
                    f"> **50/50 is exclusively for staff who complete their quota.**\n\n"
                    f"This perk allows you to roleplay and moderate at the same time.\n"
                    f"To be eligible, you must complete your **{QUOTA_HOURS} hour** shift quota for the current week.\n\n"
                    f"Click the button below to verify your shift time and claim the role!"
                ),
                _sep(),
                _text(f"-# {E_LOGO} Los Angeles Roleplay — Staff Management"),
                accent=0x254DA2,
            ),
            _action_row(
                _button("Check Eligibility", "fifty_fifty_check", style=1, emoji={"name": "stats", "id": "1507419613498179755"}),
            ),
        )
        
        await self._post_v2(ctx.channel.id, payload)
        if ctx.message:
            try:
                await ctx.message.delete()
            except discord.Forbidden:
                pass

    @commands.command(name="staffstats")
    async def cmd_staffstats(self, ctx: commands.Context, user: discord.Member = None):
        """View shift stats for yourself or another user."""
        user = user or ctx.author
        
        if not self.cached_shifts:
            return await ctx.send(f"{E_XMARK} **Cache Warmup:** Melonly data is currently caching. Try again in a minute.")
            
        stats = await self.get_user_shift_stats(user.id)
        if not stats:
            return await ctx.send(f"{E_XMARK} User is not registered in the Melonly panel.")
            
        total_seconds = stats["total_seconds"]
        shift_count = stats["shift_count"]
        
        avg_seconds = total_seconds // shift_count if shift_count > 0 else 0
        
        quota_str = ""
        if total_seconds >= QUOTA_SECONDS:
            quota_str = f"{E_CHECK} **Quota Met!** You have completed your `{QUOTA_HOURS}h` requirement."
        else:
            remaining = QUOTA_SECONDS - total_seconds
            quota_str = f"{E_XMARK} **Quota Not Met.** You need `{self.format_time(remaining)}` more to hit quota."
            
        payload = _v2(
            _container(
                _text(f"## {E_STATS} Staff Statistics — {user.display_name}"),
                _sep(),
                _text(
                    f"{E_MEMBER} **Total Weekly Time:** `{self.format_time(total_seconds)}`\n"
                    f"{E_MEMBER} **Total Shifts Logged:** `{shift_count}`\n"
                    f"{E_MEMBER} **Average Duration:** `{self.format_time(avg_seconds)}`\n\n"
                    f"{quota_str}"
                ),
                _sep(),
                _text(f"-# {E_LOGO} Los Angeles Roleplay — Melonly Data"),
                accent=0x0055FF,
            )
        )
        
        await self._post_v2(ctx.channel.id, payload)

    @commands.command(name="stafflb", aliases=["shiftlb", "slb", "shiftleaderboard"])
    async def cmd_leaderboard(self, ctx: commands.Context):
        """View the top 10 most active staff members this week."""
        if not self.cached_shifts:
            return await ctx.send(f"{E_XMARK} **Cache Warmup:** Melonly data is currently caching. Try again in a minute.")
            
        member_times = {}
        for shift in self.cached_shifts:
            m_id = shift.get("memberId")
            created_at = self.parse_timestamp(shift.get("createdAt"))
            ended_at = self.parse_timestamp(shift.get("endedAt"))
            shift_dur = ended_at - created_at
            
            breaks = shift.get("breakTimestamps", [])
            for b in breaks:
                b_start = self.parse_timestamp(b.get("startTime"))
                b_end = self.parse_timestamp(b.get("endTime"))
                shift_dur -= (b_end - b_start)
                
            member_times[m_id] = member_times.get(m_id, 0) + max(0, shift_dur)
            
        sorted_members = sorted(member_times.items(), key=lambda x: x[1], reverse=True)
        top_10 = sorted_members[:10]
        
        if not top_10:
            return await ctx.send(f"{E_XMARK} No shifts found for this week yet.")
            
        lines = []
        for index, (m_id, total_seconds) in enumerate(top_10, start=1):
            discord_id = self.cached_members.get(m_id)
            user_str = f"<@{discord_id}>" if discord_id else f"`Unknown User`"
            
            rank_str = f"`#{index}`"
            if index == 1: rank_str = f"{E_MEDAL_1}"
            elif index == 2: rank_str = f"{E_MEDAL_2}"
            elif index == 3: rank_str = f"{E_MEDAL_3}"
            
            lines.append(f"{rank_str} {user_str} — **{self.format_time(total_seconds)}**")
            
        lb_text = "\n".join(lines)
        
        payload = _v2(
            _container(
                _text(f"## {E_STATS} Weekly Shift Leaderboard"),
                _sep(),
                _text(lb_text),
                _sep(),
                _text(f"-# {E_LOGO} Los Angeles Roleplay — Updates every 10m"),
                accent=0x0055FF,
            )
        )
        
        await self._post_v2(ctx.channel.id, payload)

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type == discord.InteractionType.component:
            custom_id = interaction.data.get("custom_id", "")
            if custom_id == "fifty_fifty_check":
                await interaction.response.defer(ephemeral=True)
                
                stats = await self.get_user_shift_stats(interaction.user.id)
                if not stats:
                    return await interaction.followup.send(f"{E_XMARK} You are not registered in our Melonly panel.", ephemeral=True)
                    
                total_seconds = stats["total_seconds"]
                
                if total_seconds >= QUOTA_SECONDS:
                    role = interaction.guild.get_role(FIFTY_FIFTY_ROLE_ID)
                    if role:
                        try:
                            await interaction.user.add_roles(role)
                            await interaction.followup.send(
                                f"{E_CHECK} **Quota Met!** You have completed `{self.format_time(total_seconds)}` of shifts this week.\n"
                                f"The 50/50 role has been granted.", 
                                ephemeral=True
                            )
                        except discord.Forbidden:
                            await interaction.followup.send(f"{E_XMARK} I don't have permission to assign the role.", ephemeral=True)
                    else:
                        await interaction.followup.send(f"{E_XMARK} Configuration error: Role not found.", ephemeral=True)
                else:
                    remaining = QUOTA_SECONDS - total_seconds
                    await interaction.followup.send(
                        f"{E_STATS} **Quota Not Met Yet**\n"
                        f"You have completed `{self.format_time(total_seconds)}`.\n"
                        f"You still need `{self.format_time(remaining)}` to unlock 50/50.", 
                        ephemeral=True
                    )

    @tasks.loop(time=datetime.time(hour=0, minute=0, tzinfo=datetime.timezone.utc))
    async def reset_loop(self):
        """Check if it's Sunday and reset the roles."""
        now = datetime.datetime.now(datetime.timezone.utc)
        if now.weekday() == 6:
            guild = self.bot.get_guild(GUILD_ID)
            if guild:
                role = guild.get_role(FIFTY_FIFTY_ROLE_ID)
                if role:
                    for member in role.members:
                        try:
                            await member.remove_roles(role)
                            await asyncio.sleep(0.5)
                        except Exception as e:
                            log.error(f"Error removing 50/50 role from {member}: {e}")

    @reset_loop.before_loop
    async def before_reset_loop(self):
        await self.bot.wait_until_ready()

    @tasks.loop(time=datetime.time(hour=0, minute=0, tzinfo=datetime.timezone.utc))
    async def activity_check_loop(self):
        """Check activity 3 days before Sunday (Thursday) and DM if quota is not met."""
        now = datetime.datetime.now(datetime.timezone.utc)
        if now.weekday() == 3:
            guild = self.bot.get_guild(GUILD_ID)
            if guild:
                role = guild.get_role(1507418682597572718)
                if role:
                    for member in role.members:
                        if member.bot:
                            continue
                        stats = await self.get_user_shift_stats(member.id)
                        if stats:
                            total_seconds = stats["total_seconds"]
                            if total_seconds < QUOTA_SECONDS:
                                E_WARNING = "<:warning:1507419751075283005>"
                                E_XMARK = "<:X_:1507419580283486258>"
                                msg = f"{E_WARNING} {E_XMARK} you must do or get infracted {E_XMARK} {E_WARNING}"
                                try:
                                    await member.send(msg)
                                except discord.Forbidden:
                                    pass
                        await asyncio.sleep(1)

    @activity_check_loop.before_loop
    async def before_activity_check_loop(self):
        await self.bot.wait_until_ready()

async def setup(bot: commands.Bot):
    await bot.add_cog(MelonlyIntegration(bot))
