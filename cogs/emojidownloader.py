import discord
from discord.ext import commands
import io
import zipfile
import logging

class EmojiDownloader(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="emojizip", aliases=["downloademojis", "zipemojis"])
    @commands.has_permissions(administrator=True)
    async def cmd_emojizip(self, ctx):
        """Downloads all server emojis and sends them in a zip file."""
        if not ctx.guild.emojis:
            await ctx.send("This server has no emojis to download.")
            return

        msg = await ctx.send(f"Downloading {len(ctx.guild.emojis)} emojis... Please wait.")
        
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            for emoji in ctx.guild.emojis:
                try:
                    emoji_bytes = await emoji.read()
                    
                    extension = "gif" if emoji.animated else "png"
                    filename = f"{emoji.name}.{extension}"
                    
                    zip_file.writestr(filename, emoji_bytes)
                except Exception as e:
                    logging.warning(f"Failed to download emoji {emoji.name}: {e}")
                    
        buffer.seek(0)
        
        safe_guild_name = "".join(c if c.isalnum() else "_" for c in ctx.guild.name)
        file = discord.File(fp=buffer, filename=f"{safe_guild_name}_emojis.zip")
        
        await ctx.send(f"Here are all the emojis from **{ctx.guild.name}**:", file=file)
        await msg.delete()

async def setup(bot):
    await bot.add_cog(EmojiDownloader(bot))
