import discord
import aiohttp
import logging
import os
import asyncio
from discord import ui
from discord.ext import commands

log = logging.getLogger("erlc-mod")

BANNER_IMG = "https://media.discordapp.net/attachments/1507742053143023817/1507742134277640382/Copy_of_Copy_of_MARKETPLACE_11.png?ex=6a1301c9&is=6a11b049&hm=6cefa81c6ab36225ec429059ae245a8f0ce12d5ea1629349c5dc1c49a037728d&=&format=webp&quality=lossless&width=928&height=310"
FOOTER_URL = "https://media.discordapp.net/attachments/1507742053143023817/1507743157385826334/Copy_of_Copy_of_MARKETPLACE_14.png?ex=6a1302bd&is=6a11b13d&hm=6e75e217683255760fe18cabbf401738a3f017f92451b9e5cd95d1823b9dfe34&=&format=webp&quality=lossless&width=1032&height=71"

class StaffGuide(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="staffguide", aliases=["sg"])
    @commands.has_permissions(manage_messages=True)
    async def cmd_staffguide(self, ctx: commands.Context):
        """Post the Los Angeles Roleplay staff guide hub (Components v2)."""

        payload = {
            "flags": 32768,
            "components": [
                {
                    "type": 17,
                    "components": [
                        
                        {"type": 12, "items": [{"media": {"url": BANNER_IMG}}]},
                        {"type": 14, "divider": True, "spacing": 2},
                        {
                            "type": 10,
                            "content": "# <:lancrp:1507495868482191411> **Employee Staff Guidelines**"
                        },
                        {
                            "type": 10,
                            "content": (
                                "> Welcome to the <:lancrp:1507495868482191411> **Los Angeles Roleplay** staff guide hub. "
                                "This is your central hub for everything you may need while moderating the server. "
                                "Staff guides are designed to provide clear and efficient access to important "
                                "information, and duty's you need to complete while moderating Los Angeles Roleplay. "
                                "Staff guides are needed to represent a clean & nice look, for our server. "
                                "Please read the drop down below, for necessary information. "
                                "Failing to follow this will result into a infraction."
                            )
                        },
                        {"type": 14, "divider": True, "spacing": 2},
                        {
                            "type": 1,
                            "components": [
                                {
                                    "type": 2,
                                    "style": 5,
                                    "label": "Staff Guidelines",
                                    "emoji": {
                                        "id": "1507495868482191411",
                                        "name": "lancrp",
                                        "animated": False
                                    },
                                    "url": "https://docs.google.com/document/d/1xB98lU8HSkSOvtQy8qabMHshY1k5Sby1l4ESBCewOVM/edit?usp=drivesdk"
                                },
                                {
                                    "type": 2,
                                    "style": 5,
                                    "label": "Melonly",
                                    "emoji": {
                                        "name": "🔗"
                                    },
                                    "url": "https://melon.ly/join/LANCRPS"
                                },
                                {
                                    "type": 2,
                                    "style": 5,
                                    "label": "Punishment Guide",
                                    "emoji": {
                                        "id": "1507419751075283005",
                                        "name": "warning",
                                        "animated": False
                                    },
                                    "url": "https://docs.google.com/document/d/1hLMHwENN2xMdTUtGPn7E3f8wZZn4IT_-07wgMHC_FLc/edit?tab=t.0"
                                }
                            ]
                        },
                        {"type": 14, "divider": True, "spacing": 2},
                        {
                            "type": 10,
                            "content": "### <:shield:1507419697115693098> Claim Moderator Commands\n> Click the button below to claim your in-game moderator commands."
                        },
                        {
                            "type": 1,
                            "components": [
                                {
                                    "type": 2,
                                    "style": 3,
                                    "label": "Get Commands",
                                    "custom_id": "get_mod_commands",
                                    "emoji": {
                                        "name": "shield",
                                        "id": "1507419697115693098"
                                    }
                                }
                            ]
                        },
                        {"type": 14, "divider": True, "spacing": 2},
                        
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
                log.warning(f"[STAFFGUIDE] Post failed {resp.status}: {body}")
            else:
                log.info(f"[STAFFGUIDE] Posted by {ctx.author}")

        try:
            await ctx.message.delete()
        except discord.Forbidden:
            pass

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type == discord.InteractionType.component:
            if interaction.data.get("custom_id") == "get_mod_commands":
                role_ids = [1507418659524448349, 1507418672577384460]
                if isinstance(interaction.user, discord.Member):
                    has_role = any(role.id in role_ids for role in interaction.user.roles)
                else:
                    has_role = False
                
                if not has_role:
                    return await interaction.response.send_message("this is ment for only Moderators", ephemeral=True)
                
                await interaction.response.defer(ephemeral=True)
                
                discord_name = interaction.user.display_name
                roblox_id = None
                
                async with aiohttp.ClientSession() as session:
                    url = "https://users.roblox.com/v1/usernames/users"
                    payload = {"usernames": [discord_name], "excludeBannedUsers": False}
                    async with session.post(url, json=payload) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            users = data.get("data", [])
                            if users:
                                roblox_id = users[0].get("id")
                                
                if not roblox_id:
                    return await interaction.followup.send("Your roblox user must be your discord username", ephemeral=True)
                            
                prc_key = os.getenv("PRC_SERVER_KEY")
                if not prc_key:
                    return await interaction.followup.send("PRC_SERVER_KEY not configured.", ephemeral=True)
                    
                erlc_url = "https://api.erlc.gg/v1/server/command"
                headers = {"Server-Key": prc_key, "Content-Type": "application/json"}
                command_str = f":mod {roblox_id}"
                loading_emoji = "<a:loading:1507419662378471668>"
                status_msg = await interaction.followup.send(f"{loading_emoji} Sending command to ERLC server... (Waiting for API rate limits)", ephemeral=True)
                
                async with aiohttp.ClientSession() as session:
                    while True:
                        async with session.post(erlc_url, headers=headers, json={"command": command_str}) as resp:
                            if resp.status == 200:
                                await status_msg.edit(content="You have gotten Mod commands in game")
                                break
                            elif resp.status == 429:
                                try:
                                    data = await resp.json()
                                    retry_after = data.get("retry_after", 3.0)
                                except:
                                    retry_after = 3.0
                                await asyncio.sleep(retry_after)
                                continue
                            else:
                                await status_msg.edit(content=f"Failed to execute command. Status: {resp.status}")
                                break

async def setup(bot: commands.Bot):
    await bot.add_cog(StaffGuide(bot))