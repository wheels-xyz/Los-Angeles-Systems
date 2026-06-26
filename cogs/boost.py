import discord
from discord.ext import commands
import logging

log = logging.getLogger("boost-tracker")

BOOST_CHANNEL_ID = 1507417196526047343
PERKS_CHANNEL_LINK = "https://discord.com/channels/1507415735247573052/1507417136572666020"

class BoostTracker(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if before.premium_since is None and after.premium_since is not None:
            channel = self.bot.get_channel(BOOST_CHANNEL_ID)
            if channel:
                party_emoji = str(discord.utils.get(self.bot.emojis, name="Party")) or "🎉"
                msg = (
                    f"{party_emoji} {after.mention}, Thanks for boosting! "
                    f"Check your perks in the {PERKS_CHANNEL_LINK} market channel."
                )
                try:
                    await channel.send(msg)
                except discord.HTTPException as e:
                    log.warning(f"[Boost] Failed to send boost message: {e}")

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.type in (
            discord.MessageType.premium_guild_subscription,
            discord.MessageType.premium_guild_tier_1,
            discord.MessageType.premium_guild_tier_2,
            discord.MessageType.premium_guild_tier_3,
        ):
            pass

async def setup(bot: commands.Bot):
    await bot.add_cog(BoostTracker(bot))
