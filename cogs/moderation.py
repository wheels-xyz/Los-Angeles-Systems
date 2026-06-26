import time
import discord
from discord.ext import commands
from discord import app_commands
import motor.motor_asyncio
import os
import typing
from dotenv import load_dotenv
from datetime import timedelta

load_dotenv()
MONGO_URL = os.getenv("MONGO_URL", "")

E_SUCCESS   = "<:success:1507419575371956295>"
E_XMARK     = "<:X_:1507419580283486258>"
E_WARNING   = "<:warning:1507419751075283005>"
E_CHECK     = "<:check_mark:1507419575371956295>"

MODERATOR_ROLES = [
    1507418641099001911,
    1508125208798691378,
    1508125211168608338,
    1508125219381051453
]
class ModerationDB:
    def __init__(self):
        try:
            import certifi
            ca_file = certifi.where()
            self.client = motor.motor_asyncio.AsyncIOMotorClient(MONGO_URL, tlsCAFile=ca_file)
        except ImportError:
            self.client = motor.motor_asyncio.AsyncIOMotorClient(MONGO_URL, tls=True, tlsAllowInvalidCertificates=True)
            
        self.db = self.client["florida_bot"]
        self.warnings = self.db["warnings"]

def is_moderator():
    def predicate(ctx: commands.Context):
        if not ctx.guild:
            return False
        if any(role.id in MODERATOR_ROLES for role in ctx.author.roles):
            return True
        return False
    return commands.check(predicate)

class Moderation(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.db = ModerationDB()

    async def cog_command_error(self, ctx: commands.Context, error: Exception):
        if isinstance(error, commands.CheckFailure):
            if ctx.interaction:
                await ctx.send(f"{E_XMARK} You do not have permission to use this command.", ephemeral=True)
            else:
                msg = await ctx.send(f"{E_XMARK} You do not have permission to use this command.")
                await msg.delete(delay=5)
        elif isinstance(error, commands.MissingRequiredArgument):
            await ctx.send(f"{E_WARNING} Missing required argument: `{error.param.name}`")
        elif isinstance(error, commands.BadArgument):
            await ctx.send(f"{E_WARNING} Bad argument provided: {error}")
        elif isinstance(error, commands.CommandOnCooldown):
            await ctx.send(f"{E_WARNING} This command is on cooldown. Try again in {error.retry_after/60:.0f} minutes.", ephemeral=True)
        else:
            await ctx.send(f"{E_XMARK} An error occurred: {error}")

    @commands.hybrid_command(name="purge", description="Delete a specified number of messages.")
    @app_commands.describe(amount="The number of messages to delete")
    @is_moderator()
    async def purge(self, ctx: commands.Context, amount: int):
        if amount <= 0 or amount > 100:
            return await ctx.send(f"{E_WARNING} Please provide an amount between 1 and 100.", ephemeral=True)
            
        await ctx.defer(ephemeral=True)
        if not ctx.interaction:
            try:
                await ctx.message.delete()
            except discord.Forbidden:
                pass
                
        deleted = await ctx.channel.purge(limit=amount)
        if ctx.interaction:
            await ctx.send(f"{E_SUCCESS} Successfully deleted **{len(deleted)}** messages.", ephemeral=True)
        else:
            msg = await ctx.send(f"{E_SUCCESS} Successfully deleted **{len(deleted)}** messages.")
            await msg.delete(delay=3)

    @commands.hybrid_command(name="kick", description="Kick a user from the server.")
    @app_commands.describe(member="The member or ID to kick", reason="Reason for the kick")
    @commands.cooldown(2, 3600, commands.BucketType.user)
    @is_moderator()
    async def kick(self, ctx: commands.Context, member: discord.Member, *, reason: str = "No reason provided"):
        if member.top_role >= ctx.author.top_role:
            return await ctx.send(f"{E_WARNING} You cannot kick someone with an equal or higher role.", ephemeral=True)

        await ctx.defer(ephemeral=False)
        try:
            await member.send(f"You have been **kicked** from {ctx.guild.name} for: `{reason}`")
        except discord.Forbidden:
            pass

        try:
            await member.kick(reason=f"Kicked by {ctx.author}: {reason}")
            await ctx.send(f"{E_SUCCESS} **{member}** has been kicked. Reason: `{reason}`")
        except Exception as e:
            await ctx.send(f"{E_XMARK} Failed to kick **{member}**. Error: {e}")

    @commands.hybrid_command(name="ban", description="Ban a user from the server.")
    @app_commands.describe(user="The user or ID to ban", reason="Reason for the ban")
    @commands.cooldown(2, 3600, commands.BucketType.user)
    @is_moderator()
    async def ban(self, ctx: commands.Context, user: typing.Union[discord.Member, discord.User], *, reason: str = "No reason provided"):
        if isinstance(user, discord.Member):
            if user.top_role >= ctx.author.top_role:
                return await ctx.send(f"{E_WARNING} You cannot ban someone with an equal or higher role.", ephemeral=True)

        await ctx.defer(ephemeral=False)
        try:
            await user.send(f"You have been **banned** from {ctx.guild.name} for: `{reason}`")
        except discord.Forbidden:
            pass

        try:
            await ctx.guild.ban(user, reason=f"Banned by {ctx.author}: {reason}")
            await ctx.send(f"{E_SUCCESS} **{user}** has been banned. Reason: `{reason}`")
        except Exception as e:
            await ctx.send(f"{E_XMARK} Failed to ban **{user}**. Error: {e}")

    @commands.hybrid_command(name="unban", description="Unban a user from the server.")
    @app_commands.describe(user="The ID of the user to unban", reason="Reason for the unban")
    @is_moderator()
    async def unban(self, ctx: commands.Context, user: discord.User, *, reason: str = "No reason provided"):
        await ctx.defer(ephemeral=False)
        try:
            await ctx.guild.unban(user, reason=f"Unbanned by {ctx.author}: {reason}")
            await ctx.send(f"{E_SUCCESS} **{user}** has been unbanned. Reason: `{reason}`")
        except discord.NotFound:
            await ctx.send(f"{E_WARNING} User **{user}** is not banned or could not be found.")
        except discord.Forbidden:
            await ctx.send(f"{E_XMARK} I do not have permission to unban **{user}**.")
        except Exception as e:
            await ctx.send(f"{E_XMARK} Failed to unban **{user}**. Error: {e}")

    @commands.hybrid_command(name="warn", description="Warn a user.")
    @app_commands.describe(member="The member to warn", reason="Reason for the warning")
    @is_moderator()
    async def warn(self, ctx: commands.Context, member: discord.Member, *, reason: str):
        if member.top_role >= ctx.author.top_role:
            return await ctx.send(f"{E_WARNING} You cannot warn someone with an equal or higher role.", ephemeral=True)

        await ctx.defer(ephemeral=False)
        
        warn_data = {
            "guild_id": ctx.guild.id,
            "user_id": member.id,
            "moderator_id": ctx.author.id,
            "reason": reason,
            "timestamp": int(time.time())
        }
        
        await self.db.warnings.insert_one(warn_data)

        try:
            await member.send(f"You have been **warned** in {ctx.guild.name} for: `{reason}`")
        except discord.Forbidden:
            pass

        await ctx.send(f"{E_SUCCESS} **{member}** has been warned. Reason: `{reason}`")

    @commands.hybrid_command(name="warnings", description="View warnings for a user.")
    @app_commands.describe(member="The member to view warnings for")
    @is_moderator()
    async def warnings(self, ctx: commands.Context, member: discord.Member):
        await ctx.defer(ephemeral=True)
        
        cursor = self.db.warnings.find({"guild_id": ctx.guild.id, "user_id": member.id})
        warns = await cursor.to_list(length=100)
        
        if not warns:
            e_info = str(discord.utils.get(self.bot.emojis, name="info")) or "ℹ️"
            return await ctx.send(f"{e_info} **{member}** has no warnings.", ephemeral=True)

        embed = discord.Embed(
            title=f"Warnings for {member.name}",
            color=0x254DA2
        )
        embed.set_thumbnail(url=member.display_avatar.url)

        for i, warn in enumerate(warns, start=1):
            embed.add_field(
                name=f"Warning {i}",
                value=f"**Reason:** {warn.get('reason')}\n**Moderator:** <@{warn.get('moderator_id')}>\n**Date:** <t:{warn.get('timestamp')}:F>",
                inline=False
            )

        await ctx.send(embed=embed, ephemeral=True)

    @commands.hybrid_command(name="clearwarnings", description="Clear all warnings for a user.")
    @app_commands.describe(member="The member to clear warnings for")
    @is_moderator()
    async def clearwarnings(self, ctx: commands.Context, member: discord.Member):
        await ctx.defer(ephemeral=False)
        
        result = await self.db.warnings.delete_many({"guild_id": ctx.guild.id, "user_id": member.id})
        
        if result.deleted_count > 0:
            await ctx.send(f"{E_SUCCESS} Cleared **{result.deleted_count}** warnings for **{member}**.")
        else:
            e_info = str(discord.utils.get(self.bot.emojis, name="info")) or "ℹ️"
            await ctx.send(f"{e_info} **{member}** had no warnings to clear.")

    @commands.hybrid_command(name="mute", description="Mute (timeout) a user.")
    @app_commands.describe(member="The member to mute", duration="Duration (e.g. 10m, 1h, 1d)", reason="Reason for the mute")
    @is_moderator()
    async def mute(self, ctx: commands.Context, member: discord.Member, duration: str, *, reason: str = "No reason provided"):
        if member.top_role >= ctx.author.top_role:
            return await ctx.send(f"{E_WARNING} You cannot mute someone with an equal or higher role.", ephemeral=True)

        await ctx.defer(ephemeral=False)
        
        time_dict = {"s": 1, "m": 60, "h": 3600, "d": 86400}
        try:
            unit = duration[-1]
            if unit not in time_dict:
                raise ValueError
            val = int(duration[:-1])
            seconds = val * time_dict[unit]
            delta = timedelta(seconds=seconds)
            if seconds > 28 * 86400:
                return await ctx.send(f"{E_WARNING} You cannot mute someone for more than 28 days.")
        except ValueError:
            return await ctx.send(f"{E_WARNING} Invalid duration format. Use `s`, `m`, `h`, or `d` (e.g. `10m`).")

        try:
            await member.send(f"You have been **muted** in {ctx.guild.name} for {duration}. Reason: `{reason}`")
        except discord.Forbidden:
            pass

        try:
            await member.timeout(delta, reason=f"Muted by {ctx.author}: {reason}")
            await ctx.send(f"{E_SUCCESS} **{member}** has been muted for {duration}. Reason: `{reason}`")
        except Exception as e:
            await ctx.send(f"{E_XMARK} Failed to mute **{member}**. Error: {e}")

    @commands.hybrid_command(name="unmute", description="Unmute a user.")
    @app_commands.describe(member="The member to unmute", reason="Reason for the unmute")
    @is_moderator()
    async def unmute(self, ctx: commands.Context, member: discord.Member, *, reason: str = "No reason provided"):
        if member.top_role >= ctx.author.top_role:
            return await ctx.send(f"{E_WARNING} You cannot unmute someone with an equal or higher role.", ephemeral=True)

        await ctx.defer(ephemeral=False)
        try:
            await member.timeout(None, reason=f"Unmuted by {ctx.author}: {reason}")
            await ctx.send(f"{E_SUCCESS} **{member}** has been unmuted. Reason: `{reason}`")
        except Exception as e:
            await ctx.send(f"{E_XMARK} Failed to unmute **{member}**. Error: {e}")

    @commands.hybrid_command(name="nick", description="Change a user's nickname.")
    @app_commands.describe(member="The member to rename", nickname="The new nickname")
    @is_moderator()
    async def nick(self, ctx: commands.Context, member: discord.Member, *, nickname: str):
        if member.top_role >= ctx.author.top_role:
            return await ctx.send(f"{E_WARNING} You cannot change the nickname of someone with an equal or higher role.", ephemeral=True)
            
        await ctx.defer(ephemeral=False)
        try:
            await member.edit(nick=nickname, reason=f"Nickname changed by {ctx.author}")
            await ctx.send(f"{E_SUCCESS} Changed **{member.name}**'s nickname to `{nickname}`.")
        except discord.Forbidden:
            await ctx.send(f"{E_XMARK} I don't have permission to change that user's nickname.")
        except Exception as e:
            await ctx.send(f"{E_XMARK} Failed to change nickname: {e}")

    @commands.command(name="lock", help="Lock the current channel (Prefix only)")
    @is_moderator()
    async def lock(self, ctx: commands.Context):
        try:
            await ctx.channel.set_permissions(ctx.guild.default_role, send_messages=False, reason=f"Channel locked by {ctx.author}")
            await ctx.send(f"{E_SUCCESS} This channel has been **locked**.")
        except Exception as e:
            await ctx.send(f"{E_XMARK} Failed to lock channel: {e}")

    @commands.command(name="unlock", help="Unlock the current channel (Prefix only)")
    @is_moderator()
    async def unlock(self, ctx: commands.Context):
        try:
            await ctx.channel.set_permissions(ctx.guild.default_role, send_messages=None, reason=f"Channel unlocked by {ctx.author}")
            await ctx.send(f"{E_SUCCESS} This channel has been **unlocked**.")
        except Exception as e:
            await ctx.send(f"{E_XMARK} Failed to unlock channel: {e}")

    @commands.command(name="slowmode", aliases=["sm"], help="Set the slowmode of the current channel (Prefix only)")
    @is_moderator()
    async def slowmode(self, ctx: commands.Context, seconds: int):
        if seconds < 0 or seconds > 21600:
            return await ctx.send(f"{E_WARNING} Slowmode delay must be between 0 and 21600 seconds.")
            
        try:
            await ctx.channel.edit(slowmode_delay=seconds, reason=f"Slowmode set by {ctx.author}")
            if seconds == 0:
                await ctx.send(f"{E_SUCCESS} Slowmode has been **disabled**.")
            else:
                await ctx.send(f"{E_SUCCESS} Slowmode set to **{seconds} seconds**.")
        except Exception as e:
            await ctx.send(f"{E_XMARK} Failed to set slowmode: {e}")

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Moderation(bot))
