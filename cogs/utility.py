import discord
from discord.ext import commands
from discord import app_commands
import motor.motor_asyncio
import os
import aiohttp
from dotenv import load_dotenv

load_dotenv()
MONGO_URL = os.getenv("MONGO_URL", "")
BLOXLINK_API_KEY = os.getenv("BLOXLINK", "")

E_SUCCESS   = "<:success:1507419575371956295>"
E_XMARK     = "<:X_:1507419580283486258>"
E_WARNING   = "<:warning:1507419751075283005>"
E_CHECK     = "<:check_mark:1507419575371956295>"

class UtilityDB:
    def __init__(self):
        try:
            import certifi
            ca_file = certifi.where()
            self.client = motor.motor_asyncio.AsyncIOMotorClient(MONGO_URL, tlsCAFile=ca_file)
        except ImportError:
            self.client = motor.motor_asyncio.AsyncIOMotorClient(MONGO_URL, tls=True, tlsAllowInvalidCertificates=True)
            
        self.db = self.client["florida_bot"]
        self.afk = self.db["afk_users"]

class Utility(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.db = UtilityDB()

    @commands.hybrid_command(name="afk", description="Set your AFK status.")
    @app_commands.describe(reason="The reason you are AFK")
    async def afk(self, ctx: commands.Context, *, reason: str = "AFK"):
        await ctx.defer(ephemeral=False)
        await self.db.afk.update_one(
            {"user_id": ctx.author.id},
            {"$set": {"reason": reason}},
            upsert=True
        )
        await ctx.send(f"{E_SUCCESS} {ctx.author.mention}, I set your AFK: {reason}")

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot:
            return

        afk_user = await self.db.afk.find_one({"user_id": message.author.id})
        if afk_user:
            await self.db.afk.delete_one({"user_id": message.author.id})
            try:
                e_info = str(discord.utils.get(self.bot.emojis, name="info")) or "ℹ️"
                await message.reply(f"{e_info} Welcome back {message.author.mention}, I removed your AFK.")
            except discord.HTTPException:
                pass

        if message.mentions:
            for mentioned in message.mentions:
                if mentioned.id == message.author.id:
                    continue
                is_afk = await self.db.afk.find_one({"user_id": mentioned.id})
                if is_afk:
                    reason = is_afk.get("reason", "AFK")
                    try:
                        await message.reply(f"💤 **{mentioned.name}** is currently AFK: {reason}")
                    except discord.HTTPException:
                        pass

    @commands.hybrid_command(name="avatar", description="Get the avatar of the given user.")
    @app_commands.describe(member="The user to get the avatar of")
    async def avatar(self, ctx: commands.Context, member: discord.Member = None):
        user = member or ctx.author
        await ctx.defer(ephemeral=False)
        
        embed = discord.Embed(
            title=f"{user.name}'s Avatar",
            color=0x2b2d31
        )
        embed.set_image(url=user.display_avatar.url)
        
        view = discord.ui.View()
        view.add_item(discord.ui.Button(label="Download Avatar", url=user.display_avatar.url, style=discord.ButtonStyle.link))
        
        await ctx.send(embed=embed, view=view)

    @commands.hybrid_group(name="user", description="Get user information", invoke_without_command=True)
    async def user_group(self, ctx: commands.Context):
        await ctx.send_help(ctx.command)

    @user_group.command(name="discord", description="View a Discord user's info.")
    @app_commands.describe(member="The user to inspect")
    async def user_discord(self, ctx: commands.Context, member: discord.Member = None):
        user = member or ctx.author
        await ctx.defer(ephemeral=False)
        
        roles = [role.mention for role in reversed(user.roles) if role.name != "@everyone"]
        roles_str = "\n".join([f"> {r}" for r in roles[:15]])
        if len(roles) > 15:
            roles_str += f"\n> ... and {len(roles)-15} more"
        if not roles_str:
            roles_str = "> None"
            
        flags_str = "> " + ", ".join([f.name for f in user.public_flags.all()]) if user.public_flags.all() else "> None"

        e_person = str(discord.utils.get(self.bot.emojis, name="person")) or "👤"
        e_gear = str(discord.utils.get(self.bot.emojis, name="UserGear")) or "⚙️"
        e_x = str(discord.utils.get(self.bot.emojis, name="X_")) or "❌"
        e_member = str(discord.utils.get(self.bot.emojis, name="Member")) or "🏠"
        e_flag = str(discord.utils.get(self.bot.emojis, name="warning")) or "🚩"

        description = f"""
**{e_person} User Information:**
> **Name:** {user.name} (@{user.name})
> **ID:** `{user.id}`
> **Mention:** {user.mention}
> **Created:** <t:{int(user.created_at.timestamp())}:f>

**{e_gear} User Settings:**
> **Timezone:** {e_x} *(Unavailable)*

**{e_member} Member Information:**
> **Nickname:** {user.nick or user.name}
> **Joined:** <t:{int(user.joined_at.timestamp())}:f>
> **Roles:**
{roles_str}

**{e_flag} Flags:**
{flags_str}
"""
        embed = discord.Embed(
            title=f"{user.name}",
            description=description,
            color=user.color if user.color.value else 0x2b2d31
        )
        embed.set_thumbnail(url=user.display_avatar.url)
        await ctx.send(embed=embed)

    @user_group.command(name="roblox", description="View a Roblox player's info via Bloxlink.")
    @app_commands.describe(member="The Discord user to fetch Roblox info for")
    async def user_roblox(self, ctx: commands.Context, member: discord.Member = None):
        user = member or ctx.author
        await ctx.defer(ephemeral=False)
        
        if not BLOXLINK_API_KEY:
            return await ctx.send(f"{E_WARNING} Bloxlink API key is missing in the `.env` file!")
            
        try:
            async with aiohttp.ClientSession() as session:
                headers = {"Authorization": BLOXLINK_API_KEY}
                bl_url = f"https://api.blox.link/v4/public/guilds/{ctx.guild.id}/discord-to-roblox/{user.id}"
                async with session.get(bl_url, headers=headers) as resp:
                    if resp.status == 404 or resp.status == 400:
                        e_info = str(discord.utils.get(self.bot.emojis, name="info")) or "ℹ️"
                        return await ctx.send(f"{e_info} **{user.name}** does not have a Roblox account linked to Bloxlink.")
                    elif resp.status != 200:
                        return await ctx.send(f"{x_emoji} Bloxlink API returned an error: {resp.status}")
                        
                    bl_data = await resp.json()
                    roblox_id = bl_data.get("robloxID")
                    
                if not roblox_id:
                    e_info = str(discord.utils.get(self.bot.emojis, name="info")) or "ℹ️"
                    return await ctx.send(f"{e_info} **{user.name}** does not have a Roblox account linked.")
                    
                roblox_url = f"https://users.roblox.com/v1/users/{roblox_id}"
                async with session.get(roblox_url) as r_resp:
                    if r_resp.status != 200:
                        return await ctx.send(f"{x_emoji} Failed to fetch info from Roblox API.")
                    r_data = await r_resp.json()
                    
                thumb_url = f"https://thumbnails.roblox.com/v1/users/avatar-headshot?userIds={roblox_id}&size=420x420&format=Png&isCircular=false"
                async with session.get(thumb_url) as t_resp:
                    thumb_data = await t_resp.json()
                    avatar_url = thumb_data["data"][0]["imageUrl"] if thumb_data.get("data") else None
                    
        except Exception as e:
            return await ctx.send(f"{E_XMARK} An error occurred while communicating with the APIs: {e}")
            
        roblox_name = r_data.get("name", "Unknown")
        display_name = r_data.get("displayName", roblox_name)
        description = r_data.get("description", "No description provided.")
        created_at = r_data.get("created", None)
        
        created_str = "Unknown"
        if created_at:
            from dateutil.parser import parse
            parsed_date = parse(created_at)
            created_str = f"<t:{int(parsed_date.timestamp())}:f>"
            
        desc = f"""
> **Name:** {display_name} (@{roblox_name})
> **ID:** `{roblox_id}`
> **Description:** {description[:1000]}
> **Created:** {created_str}
"""
        embed = discord.Embed(
            title=f"{str(discord.utils.get(self.bot.emojis, name='info')) or 'ℹ️'} {roblox_name}",
            description=desc,
            color=0x2b2d31
        )
        if avatar_url:
            embed.set_thumbnail(url=avatar_url)
            
        await ctx.send(embed=embed)

    @commands.hybrid_command(name="info", description="View information about the bot.")
    async def info(self, ctx: commands.Context):
        import psutil
        import os
        await ctx.defer(ephemeral=False)
        
        cpu_used = psutil.cpu_percent()
        ram_used = psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024)
        
        total_lines = 0
        for root, dirs, files in os.walk("."):
            for file in files:
                if file.endswith(".py"):
                    try:
                        with open(os.path.join(root, file), "r", encoding="utf-8") as f:
                            total_lines += sum(1 for _ in f)
                    except:
                        pass
        
        ping = round(self.bot.latency * 1000)
        e_coding = str(discord.utils.get(self.bot.emojis, name="python")) or "🐍"
        if e_coding == "🐍":
            e_coding = str(discord.utils.get(self.bot.emojis, name="coding")) or "🐍"
        
        embed = discord.Embed(
            description=(
                "heya - i'm **Los Angeles Systems!**\n"
                f"your friendly robot, serving Los Angeles Roleplay. this bot was fully created by <@597419454665588746> using {e_coding} Python. some random dev information can be found below.\n\n"
                "my main goal is to serve this community and provide utils to members when needed. you may see me around often doing my job, don't be scared to say hi, i don't bite lol\n\n"
                "**cpu used**\n"
                f"{cpu_used}%\n"
                "**ram used**\n"
                f"{ram_used:.2f} MB\n"
                "**discord.py version**\n"
                f"{discord.__version__}\n"
                "**owned by**\n"
                "<@597419454665588746>\n"
                "**total lines of code**\n"
                f"{total_lines:,}\n"
                "**bot ping**\n"
                f"{ping}ms"
            ),
            color=0x2b2d31
        )
        embed.set_thumbnail(url=self.bot.user.display_avatar.url)
        await ctx.send(embed=embed)

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Utility(bot))
