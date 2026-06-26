import asyncio
import time
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))
import discord
import aiohttp
from cogwatch import watch
from discord.ext import commands, tasks
from dotenv import load_dotenv
load_dotenv()
TOKEN = os.getenv("TOKEN")
PRC_SERVER_KEY = os.getenv("PRC_SERVER_KEY")
intents = discord.Intents.all()
intents.members = True
intents.message_content = True
class Bot(commands.Bot):
    def __init__(self):
        super().__init__(
            command_prefix=commands.when_mentioned_or("-"),
            intents=intents,
            owner_ids=[715678378614718564,597419454665588746]
        )

    @watch(path="cogs", preload=True, default_logger=True)
    async def on_ready(self):
        print(f"Bot is online. {self.user.id}")
        if not self.update_presence.is_running():
            self.update_presence.start()
        await bot.tree.sync(guild=discord.Object(id=1507415735247573052))
        try:
            await bot.load_extension('jishaku')
        except Exception as e:
            print(f"Failed to load jishaku: {e}")
        await bot.tree.sync()
    async def close(self):
        """Set a restarting status before the bot goes offline."""
        try:
            await self.change_presence(
                status=discord.Status.do_not_disturb,
                activity=discord.Activity(
                    type=discord.ActivityType.watching,
                    name="🔄 Restarting...",
                )
            )
            await asyncio.sleep(2)
        except Exception:
            pass
        finally:
            await super().close()
    @tasks.loop(seconds=120)
    async def update_presence(self):
        try:
            if not hasattr(self, '_presence_toggle'):
                self._presence_toggle = False
            self._presence_toggle = not self._presence_toggle
            if self._presence_toggle:
                try:
                    async with aiohttp.ClientSession() as session:
                        headers = {"server-key": PRC_SERVER_KEY}
                        async with session.get(
                            "https://api.erlc.gg/v1/server/players",
                            headers=headers,
                        ) as resp:
                            if resp.status == 200:
                                data = await resp.json()
                                player_count = len(data) if isinstance(data, list) else 0
                            else:
                                player_count = 0
                except Exception:
                    player_count = 0
                await self.change_presence(
                    activity=discord.Activity(
                        type=discord.ActivityType.watching,
                        name=f"🔨 Moderating {player_count} players",
                    )
                )
            else:
                await self.change_presence(
                    activity=discord.Activity(
                        type=discord.ActivityType.watching,
                        name="🌇 Los Angeles's Hollywood Films",
                    )
                )
        except Exception as e:
            print(f"Error in update_presence: {e}")
bot = Bot()
bot.remove_command("help")
start_time = time.time()

@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CheckFailure):
        return
    print(f"Ignoring exception in command {ctx.command}:", file=sys.stderr)
    import traceback
    traceback.print_exception(type(error), error, error.__traceback__, file=sys.stderr)

@bot.check
async def isolate_text_commands(ctx: commands.Context):
    cog_name = ctx.command.cog_name if ctx.command else None

    if cog_name in ["Shifts", "Punishments"]:
        if ctx.author.id != 597419454665588746:
            await ctx.reply("This command can only be used by user id 597419454665588746.", mention_author=False)
            return False

    return True

@bot.tree.interaction_check
async def isolate_slash_commands(interaction: discord.Interaction):
    cog_name = None
    if interaction.command and getattr(interaction.command, "binding", None):
        cog_name = interaction.command.binding.__class__.__name__

    if cog_name in ["Shifts", "Punishments"]:
        if interaction.user.id != 597419454665588746:
            view = discord.ui.LayoutView(timeout=None)
            view.add_item(discord.ui.Container(discord.ui.TextDisplay("<:X_:1507419580283486258> This command can only be used by user id 597419454665588746."), accent_colour=0xE74C3C))
            await interaction.response.send_message(
                view=view, ephemeral=True
            )
            return False

    return True

@bot.command(name='ping')
async def ping(ctx):
    fetching = await ctx.reply("Fetching Latency...", mention_author=True)
    uptime_timestamp = f"<t:{int(start_time)}:R>"
    embed = discord.Embed(
        description=(
            f"## <:lancrp:1507495868482191411> **Pong!**\n"
            f"> **Uptime:** {uptime_timestamp}\n"
            f"> **Latency:** {round(bot.latency * 1000)}ms"
        ),
        color=0x254DA2
    )
    await fetching.edit(content=None, embed=embed)
@bot.command(name="id")
async def id_cmd(ctx, member: discord.Member = None):
    if member is None:
        member = ctx.author
    await ctx.reply(
        f"The ID of {member.mention} is: ``{member.id}``",
        allowed_mentions=discord.AllowedMentions(everyone=False, users=True, roles=False)
    )
if __name__ == "__main__":
    bot.run(TOKEN)