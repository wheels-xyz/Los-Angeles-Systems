import io
import discord
from discord.ext import commands

E_SUCCESS    = "<:check_mark:1507419575371956295>"
E_XMARK      = "<:X_:1507419580283486258>"
E_WARNING    = "<:warning:1507419751075283005>"
E_INFO       = "<:info:1508171924914569407>"
E_ARROW      = "<:arrow2:1507419535894904958>"
E_SAVE       = "<:Save:1507419686466228264>"
E_FOLDER     = "<:folder:1507419716871000134>"

class ServerInfo(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.hybrid_command(
        name="server",
        description="Export all server channel IDs and role IDs to a text file."
    )
    @discord.app_commands.describe(server_id="Optional: The server ID to pull info from")
    async def server_info(self, ctx: commands.Context, server_id: str = None):
        if ctx.author.id != 597419454665588746:
            return await ctx.send(f"{E_XMARK} You are not authorized to use this command.", ephemeral=True)
            
        await ctx.defer(ephemeral=False)
        
        if server_id:
            try:
                guild = self.bot.get_guild(int(server_id))
            except ValueError:
                return await ctx.send(f"{E_WARNING} Invalid server ID.")
            if not guild:
                return await ctx.send(f"{E_XMARK} I am not in that server.")
        else:
            guild = ctx.guild
            
        if not guild:
            return await ctx.send(f"{E_XMARK} Please provide a server ID or run this in a server.")

        output_lines = []
        
        output_lines.append(f"=== SERVER EXPORT: {guild.name} (ID: {guild.id}) ===")
        output_lines.append(f"Total Members: {guild.member_count}")
        output_lines.append("")
        
        output_lines.append("=== ROLES ===")
        roles = sorted(guild.roles, key=lambda r: r.position, reverse=True)
        for role in roles:
            output_lines.append(f"{role.name}: {role.id}")
            
        output_lines.append("")
        output_lines.append("=== CHANNELS ===")
        
        for category in guild.categories:
            output_lines.append(f"📁 {category.name} (ID: {category.id})")
            for channel in category.channels:
                if isinstance(channel, discord.TextChannel):
                    output_lines.append(f"  └─ 💬 #{channel.name}: {channel.id}")
                elif isinstance(channel, discord.VoiceChannel):
                    output_lines.append(f"  └─ 🔊 {channel.name}: {channel.id}")
                elif isinstance(channel, discord.ForumChannel):
                    output_lines.append(f"  └─ 📋 {channel.name}: {channel.id}")
                else:
                    output_lines.append(f"  └─ 📌 {channel.name}: {channel.id}")
            output_lines.append("")
            
        uncategorized = [c for c in guild.channels if c.category_id is None]
        if uncategorized:
            output_lines.append("📁 No Category")
            for channel in uncategorized:
                if isinstance(channel, discord.TextChannel):
                    output_lines.append(f"  └─ 💬 #{channel.name}: {channel.id}")
                elif isinstance(channel, discord.VoiceChannel):
                    output_lines.append(f"  └─ 🔊 {channel.name}: {channel.id}")
                else:
                    output_lines.append(f"  └─ 📌 {channel.name}: {channel.id}")

        file_buffer = io.BytesIO()
        file_buffer.write("\n".join(output_lines).encode("utf-8"))
        file_buffer.seek(0)
        
        file_attachment = discord.File(file_buffer, filename=f"{guild.name}_export.txt")
        
        embed = discord.Embed(
            title=f"{E_SAVE} Server Export Complete",
            description=(
                f"{E_ARROW} **Roles Exported:** {len(guild.roles)}\n"
                f"{E_ARROW} **Channels Exported:** {len(guild.channels)}\n\n"
                f"{E_INFO} *The list of IDs has been attached as a text file to prevent hitting chat limits.*"
            ),
            color=0x2b2d31
        )
        try:
            await ctx.send(embed=embed, file=file_attachment)
        except discord.Forbidden:
            try:
                file_buffer.seek(0)
                new_attachment = discord.File(file_buffer, filename=f"{guild.name}_export.txt")
                await ctx.author.send(embed=embed, file=new_attachment)
                await ctx.send(f"{E_SUCCESS} I didn't have permission to send files here, so I DM'd it to you instead!")
            except discord.Forbidden:
                await ctx.send(f"{E_XMARK} I don't have permission to send files here, and your DMs are closed!")

async def setup(bot: commands.Bot):
    await bot.add_cog(ServerInfo(bot))
