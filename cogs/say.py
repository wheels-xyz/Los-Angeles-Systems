import discord
import aiohttp
import logging
from discord.ext import commands

log = logging.getLogger("erlc-mod")

REQUIRED_ROLES = [1490041182422827212, 1490042271306092756]

class Say(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    def _has_required_role(self, member: discord.Member) -> bool:
        return any(role.id in REQUIRED_ROLES for role in member.roles)

    @commands.command(name="say")
    @commands.guild_only()
    async def say(self, ctx: commands.Context, *, message: str):
        """Make the bot say something."""
        if not self._has_required_role(ctx.author):
            await ctx.send(f"**{ctx.author}**, You do not have permission to use this command.")
            return

        await ctx.message.delete()
        log.info(f"{ctx.author} ({ctx.author.id}) used -say: {message}")
        await ctx.channel.send(message)

    @commands.command(name="sendembed")
    @commands.guild_only()
    async def sendembed(self, ctx: commands.Context, *, url: str):
        """Send an embed or Components v2 message from a Discohook share link."""
        if not self._has_required_role(ctx.author):
            await ctx.send(f"**{ctx.author}**, You do not have permission to use this command.")
            return

        if "=" not in url:
            await ctx.send(
                "<:X_:1507419580283486258> Please provide a valid URL. "
                "Make sure you are using [discohook.app](<https://discohook.app>)"
            )
            return

        share_id = url.split("=")[-1]

        async with aiohttp.ClientSession() as session:
            async with session.get(f"https://discohook.app/api/v1/share/{share_id}") as resp:
                if resp.status != 200:
                    await ctx.send(
                        f"<:X_:1507419580283486258> Failed to fetch Discohook link (HTTP {resp.status})."
                    )
                    return
                data = await resp.json()

            try:
                messages = data.get("data", {}).get("messages", [])
                if not messages:
                    await ctx.send("<:X_:1507419580283486258> No messages found in the provided Discohook link.")
                    return

                msg_data = messages[0].get("data", {})
                flags     = msg_data.get("flags", 0)
                components = msg_data.get("components", [])

                is_components_v2 = bool(flags & 32768) and components

                if is_components_v2:
                    payload = {
                        "flags":      flags,
                        "components": components,
                    }
                    content = msg_data.get("content")
                    if content:
                        payload["content"] = content

                    token      = ctx.bot.http.token
                    channel_id = ctx.channel.id

                    async with session.post(
                        f"https://discord.com/api/v10/channels/{channel_id}/messages",
                        headers={
                            "Authorization": f"Bot {token}",
                            "Content-Type":  "application/json",
                        },
                        json=payload,
                    ) as post_resp:
                        if not post_resp.ok:
                            body = await post_resp.text()
                            log.warning(f"[SENDEMBED] Components v2 post failed {post_resp.status}: {body}")
                            await ctx.send(f"<:X_:1507419580283486258> Failed to send message: `{post_resp.status}`")
                            return

                    log.info(f"[SENDEMBED] Components v2 posted by {ctx.author}")

                else:
                    content = msg_data.get("content")
                    raw_embeds = msg_data.get("embeds", [])
                    embeds = [discord.Embed.from_dict(e) for e in raw_embeds] if raw_embeds else []
                    await ctx.channel.send(content=content, embeds=embeds)
                    log.info(f"[SENDEMBED] Classic embed posted by {ctx.author}")

            except Exception as e:
                log.exception("[SENDEMBED] Unexpected error")
                await ctx.send(f"<:X_:1507419580283486258> An error occurred: `{e}`")
                return

        await ctx.message.delete()

async def setup(bot: commands.Bot):
    await bot.add_cog(Say(bot))