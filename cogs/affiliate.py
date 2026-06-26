import json
import discord
import aiohttp
from discord.ext import commands

class Affiliate(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="affiliate", aliases=["affiliations"])
    @commands.has_permissions(administrator=True)
    async def affiliate_cmd(self, ctx: commands.Context):
        payload = {
            "flags": 32768,
            "components": [
                {
                    "type": 17,
                    "components": [
                        {
                            "type": 12,
                            "items": [
                                {
                                    "media": {
                                        "url": "https://media.discordapp.net/attachments/1507417114603163892/1510379503850098789/Copy_of_Copy_of_MARKETPLACE_20.png?ex=6a1c9a07&is=6a1b4887&hm=859be9c256c27c526bf8551dce0071c61ff7c0215a71a9c13fe371c758f17976&=&format=webp&quality=lossless&width=1032&height=344"
                                    }
                                }
                            ]
                        },
                        {
                            "type": 10,
                            "content": "# <:partner:1507419740862283848> Los Angeles Affiliations\n\nOur partnerships center on community, team work, and common growth. We work with respectful, inclusive, and creative servers. This provides more visibility and networking opportunities. All affiliate partnerships are by invitation only."
                        },
                        {
                            "type": 14,
                            "divider": True,
                            "spacing": 1
                        },
                        {
                            "type": 1,
                            "components": [
                                {
                                    "type": 3,
                                    "custom_id": "affiliate_dropdown",
                                    "placeholder": "Select an affiliate",
                                    "min_values": 1,
                                    "max_values": 1,
                                    "options": [
                                        {
                                            "label": "Florida State Roleplay",
                                            "description": "Click to view our affiliate information.",
                                            "value": "fsrp",
                                            "emoji": {
                                                "id": "1513884706326843533",
                                                "name": "Fsrp"
                                            }
                                        }
                                    ]
                                }
                            ]
                        },
                        {
                            "type": 12,
                            "items": [
                                {
                                    "media": {
                                        "url": "https://media.discordapp.net/attachments/1507742053143023817/1507743157385826334/Copy_of_Copy_of_MARKETPLACE_14.png?ex=6a1c3d3d&is=6a1aebbd&hm=4e5d4a08cdac88c41832b0ae952978c3144f29f195bb4a198ae3c969e591bbf4&=&format=webp&quality=lossless&width=1032&height=71"
                                    }
                                }
                            ]
                        }
                    ]
                }
            ]
        }

        token = self.bot.http.token
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"https://discord.com/api/v10/channels/{ctx.channel.id}/messages",
                json=payload,
                headers={"Authorization": f"Bot {token}"},
            ) as resp:
                if resp.status not in (200, 201):
                    error = await resp.text()
                    await ctx.send(f"<:X_:1507419580283486258> Failed to post affiliations message. (`{resp.status}`)\n```json\n{error[:1900]}\n```")
                else:
                    try:
                        await ctx.message.delete()
                    except discord.Forbidden:
                        pass
                    except discord.HTTPException:
                        pass

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type == discord.InteractionType.component:
            if interaction.data.get("custom_id") == "affiliate_dropdown":
                values = interaction.data.get("values", [])
                if not values:
                    return
                value = values[0]
                if value == "fsrp":
                    payload = {
                        "type": 4,
                        "data": {
                            "flags": 32832,
                            "components": [
                                {
                                    "type": 17,
                                    "components": [
                                        {
                                            "type": 10,
                                            "content": "# <:Fsrp:1513884706326843533> Florida State Roleplay\n\n<:partner:1507419740862283848> Welcome to **Florida State Roleplay**, a premier Florida-based roleplay community! We are dedicated to providing a highly immersive, engaging, and realistic environment for all our members. Dive into diverse roleplay scenarios, explore vast opportunities, and become part of a thriving, respectful team focused on common growth.\n\n<:partner:1507419740862283848> **Vanity & Invite:**\nhttps://discord.gg/fsrpst"
                                        },
                                        {
                                            "type": 14,
                                            "divider": True,
                                            "spacing": 1
                                        }
                                    ]
                                }
                            ]
                        }
                    }
                    async with aiohttp.ClientSession() as session:
                        async with session.post(
                            f"https://discord.com/api/v10/interactions/{interaction.id}/{interaction.token}/callback",
                            json=payload
                        ) as resp:
                            if resp.status not in (200, 201, 204):
                                print(f"Interaction callback failed: {resp.status} {await resp.text()}")
                                embed = discord.Embed(
                                    title="<:Fsrp:1513884706326843533> Florida State Roleplay",
                                    description="<:partner:1507419740862283848> Welcome to **Florida State Roleplay**, a premier Florida-based roleplay community! We are dedicated to providing a highly immersive, engaging, and realistic environment for all our members.\n\n<:partner:1507419740862283848> **Vanity & Invite:**\nhttps://discord.gg/fsrpst",
                                    color=0x2b2d31
                                )
                                await interaction.response.send_message(embed=embed, ephemeral=True)
                            else:
                                interaction.response._responded = True

async def setup(bot: commands.Bot):
    await bot.add_cog(Affiliate(bot))
