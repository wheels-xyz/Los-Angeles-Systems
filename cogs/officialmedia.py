import json
import discord
import aiohttp
from discord import app_commands
from discord.ext import commands

REQUIRED_ROLE_ID = 1507418692504391760
MEDIA_CHANNEL_ID = 1507417152305496266

class OfficialMedia(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(
        name="officialmedia",
        description="Post official media to the media channel",
    )
    @app_commands.describe(image="The image to post as official media")
    async def officialmedia(
        self,
        interaction: discord.Interaction,
        image: discord.Attachment,
    ):
        has_role = any(role.id == REQUIRED_ROLE_ID for role in interaction.user.roles)
        is_admin = interaction.user.guild_permissions.administrator
        
        if not (has_role or is_admin):
            return await interaction.response.send_message(
                "<:X_:1507419580283486258> You do not have permission to use this command.",
                ephemeral=True,
            )

        if not image.content_type or not image.content_type.startswith("image/"):
            return await interaction.response.send_message(
                "<:X_:1507419580283486258> Please attach a valid image file (PNG, JPG, etc.).",
                ephemeral=True,
            )

        await interaction.response.defer(ephemeral=True)

        async with aiohttp.ClientSession() as session:
            async with session.get(image.url) as resp:
                if resp.status != 200:
                    return await interaction.followup.send(
                        "<:X_:1507419580283486258> Failed to download the image.",
                        ephemeral=True,
                    )
                image_data = await resp.read()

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
                                        "url": f"attachment://{image.filename}"
                                    }
                                }
                            ]
                        },
                        {
                            "type": 14,
                            "divider": True,
                            "spacing": 1
                        },
                        {
                            "type": 10,
                            "content": f"<:Arrow:1507419535894904958> ` - ` <@{interaction.user.id}>"
                        }
                    ]
                }
            ]
        }

        form = aiohttp.FormData()
        form.add_field(
            "payload_json",
            json.dumps(payload),
            content_type="application/json",
        )
        form.add_field(
            "files[0]",
            image_data,
            filename=image.filename,
            content_type=image.content_type or "image/png",
        )

        token = self.bot.http.token
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"https://discord.com/api/v10/channels/{MEDIA_CHANNEL_ID}/messages",
                data=form,
                headers={"Authorization": f"Bot {token}"},
            ) as resp:
                if resp.status in (200, 201):
                    await interaction.followup.send(
                        "<:check_mark:1490870199707054181> Your media has been posted!",
                        ephemeral=True,
                    )
                else:
                    error = await resp.text()
                    await interaction.followup.send(
                        f"<:X_:1507419580283486258> Failed to post media. (`{resp.status}`)",
                        ephemeral=True,
                    )

async def setup(bot: commands.Bot):
    await bot.add_cog(OfficialMedia(bot))
