import discord
from discord.ext import commands
from typing import Optional, Literal
import os

class SyncCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.allowed_user_ids = ["597419454665588746"] 
    
    @commands.command()
    @commands.guild_only()
    async def sync(self, ctx):
        if str(ctx.author.id) not in self.allowed_user_ids:
            await ctx.send("You cannot run this command")
            return
        
        try:
            synced = await self.bot.tree.sync()
            sync_commands = True
            await ctx.send(f"Synced!")
        except Exception as anyname:
            await ctx.send(f"Error occurred: {anyname}")

    @commands.command(name="dev")
    async def dev_codelines(self, ctx):
        total_lines = 0
        total_chars = 0

        for root, _, files in os.walk("."):
            for file in files:
                if file.endswith(".py"):
                    with open(os.path.join(root, file), "r", encoding="utf-8") as f:
                        lines = f.readlines()
                        total_lines += len(lines)
                        total_chars += sum(len(line) for line in lines)

        await ctx.send(
            f"<:update:1391870761781821490> This project contains a total of `{total_lines}` lines of python code "
            f"and `{total_chars}` characters."
        )
      

async def setup(bot):
    await bot.add_cog(SyncCog(bot))
