from discord import app_commands
from discord.ext import commands
import discord
import traceback
import aiohttp
import asyncio

import os
from dotenv import load_dotenv  
from roblox import Client, UserNotFound, InternalServerError, AvatarThumbnailType

load_dotenv()

BLOXLINK_API_KEY = os.getenv("BLOXLINK", "")

COMMUNITY_MEMBER  = 1507418734019481761
UNVERIFIED_ROLE   = 1507418770329698505

class VerifyButton(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Verify", style=discord.ButtonStyle.green, custom_id="verify_button")
    async def verify_button_callback(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(VerifyHere())

    @discord.ui.button(label="Verify with Bloxlink", style=discord.ButtonStyle.blurple, custom_id="bloxlink_verify_button")
    async def bloxlink_verify_callback(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)

        loading_embed = discord.Embed(
            description="<a:loading:1507419662378471668> Looking you up on Bloxlink...",
            color=0xBC4442,
        )
        loading_msg = await interaction.followup.send(embed=loading_embed, ephemeral=True, wait=True)

        guild_id = interaction.guild.id
        user_id = interaction.user.id

        roblox_id = None
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"https://api.blox.link/v4/public/guilds/{guild_id}/discord-to-roblox/{user_id}",
                    headers={"Authorization": BLOXLINK_API_KEY},
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        roblox_id = data.get("robloxID")
                    else:
                        roblox_id = None
        except Exception as e:
            traceback.print_exc()
            roblox_id = None

        if not roblox_id:
            fail_embed = discord.Embed(
                description=(
                    "<:X_:1507419580283486258> You are not verified with **Bloxlink**.\n\n"
                    "Please try the other verification method by clicking the **Verify** button instead, "
                    "or verify with Bloxlink first at [blox.link](https://blox.link/) and try again."
                ),
                color=0xED4245,
            )
            await loading_msg.edit(embed=fail_embed)
            return

        try:
            client = Client()
            roblox_user = await client.get_user(int(roblox_id))
        except Exception:
            fail_embed = discord.Embed(
                description="<:X_:1507419580283486258> Could not fetch your Roblox profile. Please try the other verification method.",
                color=0xED4245,
            )
            await loading_msg.edit(embed=fail_embed)
            return

        user_ob = interaction.user
        try:
            await user_ob.add_roles(discord.Object(id=COMMUNITY_MEMBER))
            await user_ob.remove_roles(discord.Object(id=UNVERIFIED_ROLE))
        except discord.Forbidden:
            pass

        try:
            await user_ob.edit(nick=roblox_user.name)
        except discord.Forbidden:
            pass

        embed = discord.Embed(
            description=f"<:check_mark:1507419575371956295> You have been successfully verified as **[{roblox_user.name}](https://www.roblox.com/users/{roblox_user.id}/profile)**.",
            color=0x43B581
        )
        await loading_msg.edit(embed=embed)

class VerifyHere(discord.ui.Modal, title='Verify Here'):
    roblox_username = discord.ui.TextInput(
        label='Roblox Username',
        style=discord.TextStyle.short,
        placeholder='Enter your Roblox username',
        max_length=256,
        required=True,
    )

    def __init__(self):
        super().__init__(timeout=None)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        roblox_username = self.roblox_username.value
        client = Client()
        try:
            user = await client.get_user_by_username(roblox_username)

            user_ob = interaction.user

            embed = discord.Embed(
                description=f"<:check_mark:1507419575371956295> You have been successfully verified as **[{user.name}](https://www.roblox.com/users/{user.id}/profile)**.",
                color=0x43B581
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
            await user_ob.add_roles(discord.Object(id=COMMUNITY_MEMBER))
            await user_ob.remove_roles(discord.Object(id=UNVERIFIED_ROLE))
            try:
                await user_ob.edit(nick=user.name)
            except discord.Forbidden:
                await interaction.followup.send('I do not have permission to change your nickname.', ephemeral=True)
        except UserNotFound:
            await interaction.followup.send('User not found. Please check the username and try again.', ephemeral=True)
        except InternalServerError:
            await interaction.followup.send('An error occurred while fetching your Roblox information. Please try again later.', ephemeral=True)

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        try:
            await interaction.followup.send('Oops! Something went wrong.', ephemeral=True)
        except Exception:
            pass
        traceback.print_exception(type(error), error, error.__traceback__)

class Verification(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.bot.add_view(VerifyButton())

    @commands.command(name='verificationpanel')
    @commands.has_permissions(administrator=True)
    async def verification_panel(self, ctx):
        payload = {
            "flags": 32768,
            "components": [
                {
                    "type": 17,
                    "components": [
                        {"type": 12, "items": [{"media": {"url": "https://media.discordapp.net/attachments/1507742053143023817/1507747132075937803/Copy_of_Copy_of_MARKETPLACE_15.png?ex=6a130670&is=6a11b4f0&hm=e023f82a3da9f29088f1410ba99fe4b5bd082dd9894b50e6877e8ae3c5e2f13e&=&format=webp&quality=lossless&width=1032&height=344"}}]},
                        {"type": 14, "divider": True, "spacing": 1},
                        {"type": 10, "content": "<:arrow2:1507419535894904958> Before you can proceed in our server we require you to verify with your Roblox username, please use the button below to verify."},
                        {"type": 14, "divider": True, "spacing": 1},
                        {
                            "type": 1,
                            "components": [
                                {"type": 2, "style": 3, "label": "Verify", "custom_id": "verify_button"},
                                {"type": 2, "style": 1, "label": "Verify with Bloxlink", "custom_id": "bloxlink_verify_button"}
                            ]
                        },
                        {"type": 14, "divider": True, "spacing": 1},
                        {"type": 12, "items": [{"media": {"url": "https://media.discordapp.net/attachments/1507742053143023817/1507743157385826334/Copy_of_Copy_of_MARKETPLACE_14.png?ex=6a1302bd&is=6a11b13d&hm=6e75e217683255760fe18cabbf401738a3f017f92451b9e5cd95d1823b9dfe34&=&format=webp&quality=lossless&width=1032&height=71"}}]}
                    ]
                }
            ]
        }
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"https://discord.com/api/v10/channels/{ctx.channel.id}/messages",
                headers={"Authorization": f"Bot {self.bot.http.token}", "Content-Type": "application/json"},
                json=payload
            ) as resp:
                if not resp.ok:
                    print(await resp.text())

    @commands.command(name='verifyall')
    @commands.has_permissions(administrator=True)
    async def verifyall(self, ctx):
        guild = ctx.guild
        unverified_role = guild.get_role(UNVERIFIED_ROLE)
        verified_role = guild.get_role(COMMUNITY_MEMBER)
        
        if not unverified_role or not verified_role:
            return await ctx.send("Could not find the necessary roles in this server.")
            
        members_to_verify = [m for m in guild.members if unverified_role in m.roles]
        
        if not members_to_verify:
            return await ctx.send("No members found with the unverified role.")
            
        msg = await ctx.send(f"<a:loading:1507419662378471668> Starting verification for {len(members_to_verify)} members. This will take roughly {len(members_to_verify) * 1.5:.1f} seconds to respect API rate limits...")
        
        verified_count = 0
        failed_count = 0
        
        async with aiohttp.ClientSession() as session:
            for member in members_to_verify:
                url = f"https://api.blox.link/v4/public/guilds/{guild.id}/discord-to-roblox/{member.id}"
                try:
                    async with session.get(url, headers={"Authorization": BLOXLINK_API_KEY}, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            roblox_id = data.get("robloxID")
                            if roblox_id:
                                try:
                                    client = Client()
                                    roblox_user = await client.get_user(int(roblox_id))
                                    await member.add_roles(verified_role)
                                    await member.remove_roles(unverified_role)
                                    try:
                                        await member.edit(nick=roblox_user.name)
                                    except discord.Forbidden:
                                        pass
                                    verified_count += 1
                                except Exception:
                                    failed_count += 1
                            else:
                                failed_count += 1
                        elif resp.status == 429:
                            await asyncio.sleep(5)
                            failed_count += 1
                        else:
                            failed_count += 1
                except Exception:
                    failed_count += 1
                
                await asyncio.sleep(1.2)
                
        await msg.reply(f"<:check_mark:1507419575371956295> Finished checking. Successfully verified **{verified_count}** members. (**{failed_count}** were unlinked, failed, or skipped).")

async def setup(bot):
    await bot.add_cog(Verification(bot))