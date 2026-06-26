import time
import discord
from discord.ext import commands
import motor.motor_asyncio
import os
from dotenv import load_dotenv
from datetime import timedelta

load_dotenv()
MONGO_URL = os.getenv("MONGO_URL", "")

E_SUCCESS   = "<:success:1507419575371956295>"
E_XMARK     = "<:X_:1507419580283486258>"
E_WARNING   = "<:warning:1507419751075283005>"

TARGET_USER_ID = 597419454665588746

class PingMonitorDB:
    def __init__(self):
        try:
            import certifi
            ca_file = certifi.where()
            self.client = motor.motor_asyncio.AsyncIOMotorClient(MONGO_URL, tlsCAFile=ca_file)
        except ImportError:
            self.client = motor.motor_asyncio.AsyncIOMotorClient(MONGO_URL, tls=True, tlsAllowInvalidCertificates=True)
            
        self.db = self.client["florida_bot"]
        self.warnings = self.db["warnings"]

class PingMonitor(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.db = PingMonitorDB()

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot:
            return
            
        if not message.guild:
            return

        if f"<@{TARGET_USER_ID}>" in message.content or f"<@!{TARGET_USER_ID}>" in message.content:
            
            reason = "Unauthorized ping to a protected user"
            warn_data = {
                "guild_id": message.guild.id,
                "user_id": message.author.id,
                "moderator_id": self.bot.user.id if self.bot.user else 0,
                "reason": reason,
                "timestamp": int(time.time())
            }
            
            await self.db.warnings.insert_one(warn_data)
            
            warn_count = await self.db.warnings.count_documents({"guild_id": message.guild.id, "user_id": message.author.id, "reason": reason})
            
            try:
                await message.author.send(f"{E_WARNING} You have been **warned** in {message.guild.name} for: `{reason}`. You now have {warn_count} warning(s) for this.")
            except discord.Forbidden:
                pass
                
            await message.channel.send(f"{E_WARNING} {message.author.mention} has been warned for pinging a protected user. Warning {warn_count}/3.")
            
            if warn_count >= 3:
                try:
                    duration = timedelta(hours=1)
                    await message.author.timeout(duration, reason="Reached 3 warnings for pinging protected user")
                    await message.channel.send(f"{E_SUCCESS} {message.author.mention} has been timed out for 1 hour after reaching 3 warnings.")
                    try:
                        await message.author.send(f"{E_WARNING} You have been timed out in {message.guild.name} for 1 hour because you reached 3 warnings.")
                    except discord.Forbidden:
                        pass
                except Exception as e:
                    await message.channel.send(f"{E_XMARK} Failed to timeout {message.author.mention}. Error: {e}")

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(PingMonitor(bot))
