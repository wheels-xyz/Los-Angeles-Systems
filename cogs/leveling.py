import asyncio
import logging
import random
import math
from typing import Optional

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

log = logging.getLogger("florida-leveling")

E_STAR       = "<:star_full:1507419569420238868>"
E_TROPHY     = "<:trophie:1507434616347295985>"
E_CHART      = "<:chartlineup:1508175940507668531>"
E_ARROW      = "<:arrow2:1507419535894904958>"
E_TICK       = "<:check_mark:1507419575371956295>"
E_CROSS      = "<:X_:1507419580283486258>"
E_PERSON     = "<:person:1507419722516529383>"

def _container(*comps: dict) -> dict:
    return {"type": 17, "components": list(comps)}

def _text(content: str) -> dict:
    return {"type": 10, "content": content}

def _sep(spacing: int = 2, divider: bool = True) -> dict:
    return {"type": 14, "spacing": spacing, "divider": divider}

def _v2(*comps: dict) -> dict:
    return {"flags": 32768, "components": list(comps)}

async def _rest_post(token: str, channel_id: int, payload: dict) -> dict:
    async with aiohttp.ClientSession() as s:
        async with s.post(
            f"https://discord.com/api/v10/channels/{channel_id}/messages",
            headers={"Authorization": f"Bot {token}", "Content-Type": "application/json"},
            json=payload,
        ) as resp:
            data = await resp.json()
            if not resp.ok:
                log.warning("[LEVELING] POST failed %s: %s", resp.status, data)
            return data

class LevelingDB:
    def __init__(self):
        self.client = motor.motor_asyncio.AsyncIOMotorClient(
            MONGO_URL, tlsCAFile=certifi.where()
        )
        self.db = self.client["florida_bot"]
        self.col = self.db["leveling"]
        
    async def get_user(self, guild_id: int, user_id: int) -> dict:
        doc = await self.col.find_one({"guild_id": guild_id, "user_id": user_id})
        if not doc:
            return {"guild_id": guild_id, "user_id": user_id, "xp": 0, "level": 0}
        return doc

    async def update_user(self, guild_id: int, user_id: int, xp: int, level: int):
        await self.col.update_one(
            {"guild_id": guild_id, "user_id": user_id},
            {"$set": {"xp": xp, "level": level}},
            upsert=True
        )

    async def get_leaderboard(self, guild_id: int, limit: int = 10) -> list[dict]:
        cursor = self.col.find({"guild_id": guild_id, "xp": {"$gt": 0}}).sort("xp", -1).limit(limit)
        return await cursor.to_list(length=limit)

    async def get_rank(self, guild_id: int, user_id: int) -> int:
        user_doc = await self.get_user(guild_id, user_id)
        if user_doc["xp"] == 0:
            return 0
        count = await self.col.count_documents({"guild_id": guild_id, "xp": {"$gt": user_doc["xp"]}})
        return count + 1

def calculate_level(xp: int) -> int:
    """Calculate level based on XP. 0.1 * sqrt(xp)"""
    return math.floor(0.1 * math.sqrt(xp))

def calculate_xp_for_level(level: int) -> int:
    """Calculate XP required for a given level"""
    return (level / 0.1) ** 2

class Leveling(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.db = LevelingDB()
        self._cooldowns = {}
        self.cooldown_seconds = 60

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
            
        guild_id = message.guild.id
        user_id = message.author.id
        
        if guild_id not in self._cooldowns:
            self._cooldowns[guild_id] = {}
            
        now = message.created_at.timestamp()
        last_msg_time = self._cooldowns[guild_id].get(user_id, 0)
        
        if now - last_msg_time < self.cooldown_seconds:
            return
            
        self._cooldowns[guild_id][user_id] = now
        
        xp_gain = random.randint(15, 25)
        
        user_data = await self.db.get_user(guild_id, user_id)
        current_xp = user_data["xp"] + xp_gain
        current_level = user_data["level"]
        
        new_level = calculate_level(current_xp)
        
        await self.db.update_user(guild_id, user_id, current_xp, new_level)
        

    @commands.hybrid_command(name="rank", description="Check your or someone else's current level and XP.")
    @app_commands.describe(member="The member to check the rank of")
    async def rank(self, ctx: commands.Context, member: Optional[discord.Member] = None):
        target = member or ctx.author
        if target.bot:
            await ctx.send(f"{E_CROSS} Bots do not earn XP.", ephemeral=True)
            return

        user_data = await self.db.get_user(ctx.guild.id, target.id)
        current_xp = user_data["xp"]
        current_level = user_data["level"]
        
        if current_xp == 0:
            if target == ctx.author:
                await ctx.send(f"{E_CHART} You don't have any XP yet. Start chatting!", ephemeral=True)
            else:
                await ctx.send(f"{E_CHART} **{target.display_name}** doesn't have any XP yet.", ephemeral=True)
            return

        rank = await self.db.get_rank(ctx.guild.id, target.id)
        
        next_level_xp = int(calculate_xp_for_level(current_level + 1))
        current_level_xp = int(calculate_xp_for_level(current_level))
        
        xp_needed = next_level_xp - current_level_xp
        xp_progress = current_xp - current_level_xp
        
        progress_percentage = xp_progress / xp_needed if xp_needed > 0 else 0
        filled_blocks = int(progress_percentage * 10)
        empty_blocks = 10 - filled_blocks
        progress_bar = ("▬" * filled_blocks) + "🔘" + ("▬" * max(0, empty_blocks - 1))

        title = f"## {E_PERSON} Rank — {target.display_name}"
        
        stats = (
            f"{E_TROPHY} **Rank:** #{rank}\n"
            f"{E_STAR} **Level:** {current_level}\n"
            f"{E_CHART} **XP:** {current_xp:,} / {next_level_xp:,}"
        )
        
        progress = f"`[{progress_bar}]` *{int(progress_percentage * 100)}%*"

        payload = _v2(
            _container(
                _text(title),
                _sep(),
                _text(stats),
                _sep(),
                _text(progress)
            )
        )

        if ctx.interaction:
            await ctx.defer(ephemeral=False)
            await _rest_post(self.bot.http.token, ctx.channel.id, payload)
            try:
                await ctx.interaction.delete_original_response()
            except discord.NotFound:
                pass
        else:
            await _rest_post(self.bot.http.token, ctx.channel.id, payload)

    @commands.hybrid_command(name="levels", description="View the top 10 most active users in the server.")
    async def levels(self, ctx: commands.Context):
        lb = await self.db.get_leaderboard(ctx.guild.id, 10)
        
        if not lb:
            await ctx.send(f"{E_CHART} No one has earned any XP yet!", ephemeral=True)
            return

        title = f"## {E_TROPHY} Server Leaderboard"
        
        lines = []
        for idx, entry in enumerate(lb, 1):
            user = ctx.guild.get_member(entry['user_id'])
            name = user.display_name if user else f"Unknown User ({entry['user_id']})"
            
            medal = ""
            if idx == 1: medal = "🥇 "
            elif idx == 2: medal = "🥈 "
            elif idx == 3: medal = "🥉 "
            else: medal = f"**{idx}.** "
            
            lines.append(f"{medal}{name} — **Lvl {entry['level']}** ({entry['xp']:,} XP)")

        payload = _v2(
            _container(
                _text(title),
                _sep(),
                _text("\n".join(lines))
            )
        )

        if ctx.interaction:
            await ctx.defer(ephemeral=False)
            await _rest_post(self.bot.http.token, ctx.channel.id, payload)
            try:
                await ctx.interaction.delete_original_response()
            except discord.NotFound:
                pass
        else:
            await _rest_post(self.bot.http.token, ctx.channel.id, payload)

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Leveling(bot))
