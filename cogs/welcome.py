import discord
from discord.ext import commands

class Welcome(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.auto_role_id = 1507418770329698505
        self.welcome_channel_id = 1507417164091625546

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if member.guild.id != 1507415735247573052:
            return
            
        guild = member.guild

        channel = self.bot.get_channel(self.welcome_channel_id)
        if channel is not None:
            member_count = guild.member_count
            content = (
                f"<a:catwave:1508160806250876968> Welcome {member.mention}! "
                f"to <:lancrp:1507495868482191411> **Los Angeles Roleplay**"
            )
            view = discord.ui.View()
            view.add_item(
                discord.ui.Button(
                    label=f"{member_count:,}",
                    style=discord.ButtonStyle.secondary,
                    disabled=True,
                )
            )
            try:
                await channel.send(content, view=view)
            except discord.Forbidden:
                print(f"Missing permissions to send welcome message in {channel}")

        import asyncio
        await asyncio.sleep(10)
        
        try:
            await member.add_roles(discord.Object(id=self.auto_role_id), reason="Auto-role on join")
        except discord.Forbidden:
            print(f"Missing permissions to add role to {member}")
        except Exception as e:
            print(f"Failed to add auto-role: {e}")

async def setup(bot):
    await bot.add_cog(Welcome(bot))
