import discord
import aiohttp
import logging
from discord.ext import commands

log = logging.getLogger("erlc-mod")

DASHBOARD_IMG = "https://media.discordapp.net/attachments/1507742053143023817/1507742178754166956/Copy_of_Copy_of_MARKETPLACE_1.png?ex=6a1301d3&is=6a11b053&hm=28e42d8a5dd025686d769086bb9a8307f3c307ec7a2a62872be54beee9b01df1&=&format=webp&quality=lossless&width=928&height=310"
FOOTER_URL = "https://media.discordapp.net/attachments/1507742053143023817/1507743157385826334/Copy_of_Copy_of_MARKETPLACE_14.png?ex=6a1302bd&is=6a11b13d&hm=6e75e217683255760fe18cabbf401738a3f017f92451b9e5cd95d1823b9dfe34&=&format=webp&quality=lossless&width=1032&height=71"

class Dashboard(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="dashboard", aliases=["dash"])
    @commands.has_permissions(manage_messages=True)
    async def cmd_dashboard(self, ctx: commands.Context):
        """Post the Los Angeles Roleplay dashboard (Components v2)."""

        payload = {
            "flags": 32768,
            "components": [
                {
                    "type": 17,
                    "components": [
                        
                        {"type": 12, "items": [{"media": {"url": DASHBOARD_IMG}}]},
                        {"type": 14, "divider": True, "spacing": 2},
                        {
                            "type": 10,
                            "content": "# <:lancrp:1507495868482191411> **Dashboard**"
                        },
                        {
                            "type": 10,
                            "content": (
                                "> Welcome to the <:lancrp:1507495868482191411> **Los Angeles Roleplay** dashboard. "
                                "This is your central hub for everything you may need while in the server. "
                                "The dashboard is designed to provide clear and efficient access to important "
                                "information, resources, and other, so you can navigate the server without "
                                "confusion or delays. Our goal is to maintain a roleplay environment that is "
                                "both realistic and enjoyable. We aim to keep interactions natural and engaging, "
                                "allowing everyone to be part of a community where roleplay feels smooth rather than forced."
                            )
                        },
                        {"type": 14, "divider": True, "spacing": 2},
                        {
                            "type": 10,
                            "content": (
                                "<:Save:1507419686466228264>  **Channels**\n"
                                "<:Arrow:1507419535894904958> <#1507417122052112525>\n"
                                "<:Arrow:1507419535894904958> <#1507417152305496266>\n"
                                "<:Arrow:1507419535894904958> <#1507417190075465878>"
                            )
                        },
                        {"type": 14, "divider": True, "spacing": 2},
                        {
                            "type": 10,
                            "content": (
                                "<:CC_Link:1507419657223667802> **Links**\n"
                                "<:Arrow:1507419535894904958> [Staff Application](https://discord.com/channels/1507415735247573052/1507417190075465878)\n"
                                "<:Arrow:1507419535894904958> [Ban Appeal](https://discord.com/channels/1507415735247573052/1507417190075465878)"
                            )
                        },
                        {"type": 12, "items": [{"media": {"url": FOOTER_URL}}]}
                    ]
                }
            ]
        }

        token      = ctx.bot.http.token
        channel_id = ctx.channel.id

        async with aiohttp.ClientSession() as s:
            resp = await s.post(
                f"https://discord.com/api/v10/channels/{channel_id}/messages",
                headers={
                    "Authorization": f"Bot {token}",
                    "Content-Type":  "application/json",
                },
                json=payload,
            )
            if not resp.ok:
                body = await resp.text()
                log.warning(f"[DASHBOARD] Post failed {resp.status}: {body}")
            else:
                log.info(f"[DASHBOARD] Posted by {ctx.author}")

        try:
            await ctx.message.delete()
        except discord.Forbidden:
            pass

async def setup(bot: commands.Bot):
    await bot.add_cog(Dashboard(bot))