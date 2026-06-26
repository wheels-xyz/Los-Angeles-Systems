import discord
from discord.ext import commands
from datetime import datetime, timezone

LOG_CHANNEL_ID = 1507417297738928149

class BotLogs(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_command_completion(self, ctx: commands.Context):
        """Logs prefix commands"""
        channel = self.bot.get_channel(LOG_CHANNEL_ID)
        if not channel:
            return

        embed = discord.Embed(
            title="Prefix Command Executed",
            color=0x2b2d31,
            timestamp=datetime.now(tz=timezone.utc)
        )
        embed.add_field(name="User", value=f"{ctx.author.mention} (`{ctx.author.id}`)", inline=False)
        embed.add_field(name="Command", value=f"`{ctx.message.content}`", inline=False)
        embed.add_field(name="Channel", value=f"{ctx.channel.mention if hasattr(ctx.channel, 'mention') else 'DM'}", inline=False)
        
        try:
            await channel.send(embed=embed)
        except Exception:
            pass

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        """Logs slash commands"""
        if interaction.type != discord.InteractionType.application_command:
            return
            
        channel = self.bot.get_channel(LOG_CHANNEL_ID)
        if not channel:
            return

        command_name = interaction.command.name if interaction.command else "Unknown Command"
        
        options_str = ""
        if 'options' in interaction.data:
            for opt in interaction.data['options']:
                options_str += f"{opt['name']}: {opt.get('value', '')} "

        cmd_string = f"/{command_name} {options_str}".strip()

        embed = discord.Embed(
            title="Slash Command Executed",
            color=0x2b2d31,
            timestamp=datetime.now(tz=timezone.utc)
        )
        embed.add_field(name="User", value=f"{interaction.user.mention} (`{interaction.user.id}`)", inline=False)
        embed.add_field(name="Command", value=f"`{cmd_string}`", inline=False)
        embed.add_field(name="Channel", value=f"{interaction.channel.mention if hasattr(interaction.channel, 'mention') else 'DM'}", inline=False)
        
        try:
            await channel.send(embed=embed)
        except Exception:
            pass

async def setup(bot: commands.Bot):
    await bot.add_cog(BotLogs(bot))
