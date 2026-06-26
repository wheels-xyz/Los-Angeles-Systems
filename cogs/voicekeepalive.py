
import discord
from discord.ext import commands, tasks
import asyncio

VOICE_CHANNEL_ID = 1507417131787096195

class VoiceKeepAlive(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.vc: discord.VoiceClient | None = None
        self.keep_alive.start()

    def cog_unload(self):
        self.keep_alive.cancel()

    def is_connected(self) -> bool:
        return (
            self.vc is not None
            and self.vc.is_connected()
        )

    async def connect(self):
        channel = self.bot.get_channel(VOICE_CHANNEL_ID)
        if not isinstance(channel, discord.VoiceChannel):
            print(f"[Voice] Channel {VOICE_CHANNEL_ID} not found or not a voice channel.")
            return

        try:
            if self.vc and self.vc.is_connected():
                await self.vc.disconnect(force=True)

            self.vc = await channel.connect(reconnect=True, self_deaf=True, self_mute=True)
            print(f"[Voice] Connected to {channel.name}")
        except Exception as e:
            print(f"[Voice] Failed to connect: {e}")
            self.vc = None

    @tasks.loop(seconds=10)
    async def keep_alive(self):

        if not self.is_connected():
            print("[Voice] Not connected — reconnecting...")
            await self.connect()

    @keep_alive.before_loop
    async def before_keep_alive(self):
        await self.bot.wait_until_ready()
        await asyncio.sleep(2)

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ):
        if member.id != self.bot.user.id:
            return

        if before.channel and before.channel.id == VOICE_CHANNEL_ID and after.channel is None:
            print("[Voice] Kicked from voice — reconnecting in 3s...")
            await asyncio.sleep(3)
            await self.connect()

async def setup(bot: commands.Bot):
    await bot.add_cog(VoiceKeepAlive(bot))
