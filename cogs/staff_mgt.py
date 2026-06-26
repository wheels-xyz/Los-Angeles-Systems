import os
import random
import time
import logging
from typing import Optional

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands
import motor.motor_asyncio
from dotenv import load_dotenv

load_dotenv()
MONGO_URL = os.getenv("MONGO_URL", "")

log = logging.getLogger("staff_mgt")

E_SUCCESS   = "<:success:1507419575371956295>"
E_XMARK     = "<:X_:1507419580283486258>"
E_WARNING   = "<:warning:1507419751075283005>"
E_CHECK     = "<:check_mark:1507419575371956295>"
E_LOGO      = "<:lancrp:1507495868482191411>"
E_PUNISH    = "<:punishment:1508172010088304782>"
E_MEMBER    = "<:Member:1507419550507995227>"
E_STATS     = "<:stats:1507419613498179755>"

def _container(*comps: dict, accent: int | None = None) -> dict:
    d: dict = {"type": 17, "components": list(comps)}
    if accent is not None:
        d["accent_color"] = accent
    return d

def _text(content: str) -> dict:
    return {"type": 10, "content": content}

def _sep(spacing: int = 1, divider: bool = True) -> dict:
    return {"type": 14, "spacing": spacing, "divider": divider}

def _action_row(*comps: dict) -> dict:
    return {"type": 1, "components": list(comps)}

def _button(label: str, custom_id: str, style: int = 2, disabled: bool = False, emoji: dict | None = None) -> dict:
    d: dict = {"type": 2, "label": label, "style": style, "custom_id": custom_id, "disabled": disabled}
    if emoji:
        d["emoji"] = emoji
    return d

def _v2(*comps: dict) -> dict:
    return {"flags": 32768, "components": list(comps)}

def _image(url: str) -> dict:
    return {"type": 12, "items": [{"media": {"url": url}}]}

INFRACTION_BANNER = "https://media.discordapp.net/attachments/1507742053143023817/1507742133455556790/Copy_of_Copy_of_MARKETPLACE_13.png?ex=6a1301c9&is=6a11b049&hm=eed3c525ea56e6215b086bc7449a3d915ba9373fcf226e7c0ceb6e48daf0222f&=&format=webp&quality=lossless&width=928&height=310"
PROMOTION_BANNER = "https://media.discordapp.net/attachments/1507742053143023817/1507742133891760249/Copy_of_Copy_of_MARKETPLACE_12.png?ex=6a1301c9&is=6a11b049&hm=4ca846b12c791df8dcae63eecff2fcfd09dec72d74c075c3502c973e5b25f55f&=&format=webp&quality=lossless&width=928&height=310"
FOOTER_URL = "https://media.discordapp.net/attachments/1507742053143023817/1507743157385826334/Copy_of_Copy_of_MARKETPLACE_14.png?ex=6a1302bd&is=6a11b13d&hm=6e75e217683255760fe18cabbf401738a3f017f92451b9e5cd95d1823b9dfe34&=&format=webp&quality=lossless&width=1032&height=71"

EMPLOYEE_ROLE_ID = 1507418682597572718
STAFF_BLACKLISTED_ROLE_ID = 1490039272948891678
TERMINATED_ROLE_ID = 1311020755814973541
REFERENCE_ROLE_ID = 1311020771711127594
PUBLIC_INFRACTIONS_CHANNEL_ID = 1507417220433842187
APPEALS_CHANNEL_ID = 1507417269532098691
PROMOTIONS_CHANNEL_ID = 1507417217891958884
PROMO_INFRACTION_PERM_ROLE = 1507418641099001911

WARN_1 = 1507418790172954794
WARN_2 = 1507418792672628897
WARN_3 = 1507418794933620987
STRIKE_1 = 1507418797215059978
STRIKE_2 = 1507418801514348705

PUNISHMENT_ROLES = {
    "Warning 1": WARN_1,
    "Warning 2": WARN_2,
    "Warning 3": WARN_3,
    "Strike 1": STRIKE_1,
    "Strike 2": STRIKE_2,
}

PUNISHMENT_ORDER = ["Warning 1", "Warning 2", "Warning 3", "Strike 1", "Strike 2"]

def generate_random_code(length=6):
    chars = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
    return "".join(random.choice(chars) for _ in range(length))

class StaffDB:
    def __init__(self):
        try:
            import certifi
            ca_file = certifi.where()
            self.client = motor.motor_asyncio.AsyncIOMotorClient(MONGO_URL, tlsCAFile=ca_file)
        except ImportError:
            self.client = motor.motor_asyncio.AsyncIOMotorClient(MONGO_URL, tls=True, tlsAllowInvalidCertificates=True)
            
        self.db = self.client["florida_bot"]
        self.infractions = self.db["infractions"]
        self.promotions = self.db["promotions"]
        self.staff_data = self.db["staff_data"]
        self.appeals = self.db["infraction_appeals"]

class InfractionsView(discord.ui.View):
    def __init__(self, infractions_length):
        super().__init__(timeout=None)
        
        self.void_button = discord.ui.Button(
            label="Void Infraction", 
            custom_id="voidInfraction:button", 
            style=discord.ButtonStyle.danger, 
            emoji=discord.PartialEmoji.from_str(E_XMARK), 
            disabled=infractions_length == 0
        )
        self.add_item(self.void_button)

class AppealModal(discord.ui.Modal, title='Appeal Infraction'):
    reason = discord.ui.TextInput(
        label='Reason for Appeal',
        style=discord.TextStyle.paragraph,
        placeholder='Explain why this infraction should be revoked...',
        required=True,
        max_length=1000
    )

    def __init__(self, db: StaffDB, case_id: str):
        super().__init__(timeout=None)
        self.db = db
        self.case_id = case_id

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        existing_appeal = await self.db.appeals.find_one({"case_id": self.case_id})
        if existing_appeal:
            return await interaction.followup.send(f"{E_WARNING} An appeal has already been submitted for this case.", ephemeral=True)
            
        await self.db.appeals.insert_one({
            "case_id": self.case_id,
            "user_id": interaction.user.id,
            "reason": self.reason.value,
            "timestamp": int(time.time())
        })
        
        channel = interaction.guild.get_channel(APPEALS_CHANNEL_ID)
        if channel:
            payload = _v2(
                _container(
                    _image(INFRACTION_BANNER),
                    _sep(2),
                    _text(f"<@&{PROMO_INFRACTION_PERM_ROLE}>\n## {E_WARNING} New Infraction Appeal"),
                    _sep(),
                    _text(
                        f"{E_MEMBER} **User:** {interaction.user.mention}\n"
                        f"{E_PUNISH} **Case ID:** `{self.case_id}`"
                    ),
                    _sep(),
                    _text(f"**Appeal Reason**\n{self.reason.value}"),
                    _sep(2),
                    _image(FOOTER_URL),
                    accent=0xFEE75C,
                ),
                _action_row(
                    _button("Accept Appeal (Revoke)", f"hr_accept_appeal_{self.case_id}", style=3),
                    _button("Deny Appeal", f"hr_deny_appeal_{self.case_id}", style=4),
                ),
            )

            async with aiohttp.ClientSession() as s:
                async with s.post(
                    f"https://discord.com/api/v10/channels/{APPEALS_CHANNEL_ID}/messages",
                    headers={
                        "Authorization": f"Bot {interaction.client.http.token}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                ) as resp:
                    if not resp.ok:
                        log.warning("[STAFF_MGT] Appeal POST failed: %s", resp.status)

        await interaction.followup.send(f"{E_CHECK} Your appeal has been submitted successfully to the HR team.", ephemeral=True)

class DynamicInfractionView(discord.ui.View):
    def __init__(self, case_id: str):
        super().__init__(timeout=None)
        
        self.add_item(discord.ui.Button(
            label="Appeal Infraction", 
            style=discord.ButtonStyle.primary, 
            custom_id=f"appeal_btn_{case_id}",
            emoji=discord.PartialEmoji.from_str(E_WARNING)
        ))

class StaffManagement(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.db = StaffDB()

    async def _post_v2(self, channel_id: int, payload: dict) -> dict:
        """Send a Components v2 message via REST."""
        if "allowed_mentions" not in payload:
            payload["allowed_mentions"] = {"parse": ["users"]}
        async with aiohttp.ClientSession() as s:
            async with s.post(
                f"https://discord.com/api/v10/channels/{channel_id}/messages",
                headers={
                    "Authorization": f"Bot {self.bot.http.token}",
                    "Content-Type": "application/json",
                },
                json=payload,
            ) as resp:
                if resp.status == 204:
                    return {}
                try:
                    data = await resp.json(content_type=None)
                except Exception:
                    return {}
                if not resp.ok:
                    log.warning("[STAFF_MGT] REST POST → %s | %s", resp.status, data)
                return data if isinstance(data, dict) else {}

    async def _update_appeal_message(self, interaction: discord.Interaction, accepted: bool):
        async with aiohttp.ClientSession() as s:
            async with s.get(
                f"https://discord.com/api/v10/channels/{interaction.channel_id}/messages/{interaction.message.id}",
                headers={"Authorization": f"Bot {self.bot.http.token}"}
            ) as resp:
                if not resp.ok:
                    return
                msg_data = await resp.json()
                components = msg_data.get("components", [])
                
                for comp in components:
                    if comp.get("type") == 1:
                        for child in comp.get("components", []):
                            if child.get("type") == 2:
                                child["disabled"] = True
                
                for comp in components:
                    if comp.get("type") == 17:
                        comps = comp.setdefault("components", [])
                        content = f"{E_CHECK} **Appeal Accepted (Revoked)** by {interaction.user.mention}" if accepted else f"{E_XMARK} **Appeal Denied** by {interaction.user.mention}"
                        color = 0x00FF3F if accepted else 0xFF4444
                        
                        insert_idx = len(comps)
                        if len(comps) > 0 and comps[-1].get("type") == 12:
                            insert_idx = len(comps) - 1
                            
                        comps.insert(insert_idx, {"type": 14, "spacing": 2, "divider": True})
                        comps.insert(insert_idx + 1, {"type": 10, "content": content})
                        comp["accent_color"] = color
                        break
                        
                await s.patch(
                    f"https://discord.com/api/v10/channels/{interaction.channel_id}/messages/{interaction.message.id}",
                    headers={
                        "Authorization": f"Bot {self.bot.http.token}",
                        "Content-Type": "application/json"
                    },
                    json={"components": components}
                )

    def has_permission(self, interaction: discord.Interaction):
        if not interaction.guild:
            return False
        member = interaction.guild.get_member(interaction.user.id)
        if member and any(r.id == PROMO_INFRACTION_PERM_ROLE for r in member.roles):
            return True
        return False

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type == discord.InteractionType.component:
            custom_id = interaction.data.get("custom_id", "")
            
            if custom_id.startswith("appeal_btn_"):
                case_id = custom_id.split("_")[-1]
                infraction = await self.db.infractions.find_one({"infractionID": case_id})
                if not infraction:
                    return await interaction.response.send_message(f"{E_XMARK} Could not find this infraction.", ephemeral=True)
                if infraction["userID"] != interaction.user.id:
                    return await interaction.response.send_message(f"{E_XMARK} You can only appeal your own infractions.", ephemeral=True)
                
                await interaction.response.send_modal(AppealModal(self.db, case_id))
                
            elif custom_id.startswith("hr_accept_appeal_"):
                if not self.has_permission(interaction):
                    return await interaction.response.send_message(f"{E_WARNING} You do not have permissions to review appeals.", ephemeral=True)
                    
                await interaction.response.defer()
                case_id = custom_id.split("_")[-1]
                
                infraction = await self.db.infractions.find_one_and_delete({"infractionID": case_id})
                await self.db.appeals.delete_one({"case_id": case_id})
                
                if infraction:
                    role_to_remove = None
                    if infraction["infraction"] in PUNISHMENT_ROLES:
                        role_to_remove = interaction.guild.get_role(PUNISHMENT_ROLES[infraction["infraction"]])
                    
                    target = interaction.guild.get_member(infraction["userID"])
                    if target and role_to_remove:
                        try:
                            await target.remove_roles(role_to_remove)
                        except discord.Forbidden:
                            pass
                    
                    try:
                        target_user = self.bot.get_user(infraction["userID"]) or await self.bot.fetch_user(infraction["userID"])
                        await target_user.send(f"{E_CHECK} Your appeal for infraction **{case_id}** has been accepted by an HR. Your roles have been restored.")
                    except Exception:
                        pass
                
                await self._update_appeal_message(interaction, accepted=True)

            elif custom_id.startswith("hr_deny_appeal_"):
                if not self.has_permission(interaction):
                    return await interaction.response.send_message(f"{E_WARNING} You do not have permissions to review appeals.", ephemeral=True)
                    
                await interaction.response.defer()
                case_id = custom_id.split("_")[-1]
                
                await self.db.appeals.delete_one({"case_id": case_id})
                infraction = await self.db.infractions.find_one({"infractionID": case_id})
                
                if infraction:
                    try:
                        target_user = self.bot.get_user(infraction["userID"]) or await self.bot.fetch_user(infraction["userID"])
                        await target_user.send(f"{E_XMARK} Your appeal for infraction **{case_id}** has been denied by an HR.")
                    except Exception:
                        pass
                
                await self._update_appeal_message(interaction, accepted=False)

    infractions = app_commands.Group(name="infractions", description="Manage infractions.")
    promotions = app_commands.Group(name="promotion", description="Manage staff promotions.")

    @infractions.command(name="issue", description="Issue an infraction.")
    @app_commands.describe(user="The infracted user", infraction="The punishment", reason="The reason for the infraction")
    @app_commands.choices(infraction=[
        app_commands.Choice(name="Warning 1", value="Warning 1"),
        app_commands.Choice(name="Warning 2", value="Warning 2"),
        app_commands.Choice(name="Warning 3", value="Warning 3"),
        app_commands.Choice(name="Strike 1", value="Strike 1"),
        app_commands.Choice(name="Strike 2", value="Strike 2"),
        app_commands.Choice(name="Staff Blacklisted", value="Staff Blacklisted"),
        app_commands.Choice(name="Terminated", value="Terminated"),
        app_commands.Choice(name="Demoted", value="Demoted"),
    ])
    async def infractions_issue(self, interaction: discord.Interaction, user: discord.User, infraction: app_commands.Choice[str], reason: str):
        if not self.has_permission(interaction):
            return await interaction.response.send_message(f"{E_WARNING} You do not have **permissions** to use this command.", ephemeral=True)
            
        await interaction.response.defer(ephemeral=True)

        member = interaction.guild.get_member(user.id)
        if not member:
            return await interaction.followup.send(f"{E_XMARK} User not found in this server.", ephemeral=True)

        if user.id == interaction.user.id:
            return await interaction.followup.send(f"{E_WARNING} You cannot **issue** an infraction to yourself.", ephemeral=True)

        executor = interaction.guild.get_member(interaction.user.id)
        if executor.top_role.position <= member.top_role.position:
            return await interaction.followup.send(f"{E_WARNING} You cannot **issue** an infraction to someone with the same or higher rank as you.", ephemeral=True)

        if not any(r.id == EMPLOYEE_ROLE_ID for r in member.roles):
            return await interaction.followup.send(f"{E_WARNING} The **user** does not have the Employee role.", ephemeral=True)

        infraction_val = infraction.value
        
        if infraction_val in PUNISHMENT_ORDER:
            current_index = -1
            for i, p in enumerate(PUNISHMENT_ORDER):
                role_id = PUNISHMENT_ROLES[p]
                if any(r.id == role_id for r in member.roles):
                    current_index = max(current_index, i)
            
            selected_index = PUNISHMENT_ORDER.index(infraction_val)
            if selected_index <= current_index and current_index + 1 < len(PUNISHMENT_ORDER):
                escalated = PUNISHMENT_ORDER[current_index + 1]
                e_info = str(discord.utils.get(self.bot.emojis, name="info")) or "ℹ️"
                await interaction.followup.send(f"{e_info} **Smart System:** User already has {PUNISHMENT_ORDER[current_index]}, escalating {infraction_val} to **{escalated}**.", ephemeral=True)
                infraction_val = escalated

        infractionID = generate_random_code(6)

        appealable = "No" if infraction_val in ['Terminated', 'Staff Blacklisted'] else "Yes"
        comps = [
            _container(
                _image(INFRACTION_BANNER),
                _sep(2),
                _text(f"{user.mention}\n## {E_PUNISH} Staff Infraction"),
                _sep(),
                _text(
                    f"> The high-ranking team has decided to take disciplinary action against you.\n\n"
                    f"{E_MEMBER} **Issued By:** {interaction.user.mention}\n"
                    f"{E_MEMBER} **User:** {user.mention}\n"
                    f"{E_PUNISH} **Punishment:** {infraction_val}\n"
                    f"{E_WARNING} **Reason:** {reason}\n"
                    f"-# Appealable: {appealable}"
                ),
                _sep(2),
                _image(FOOTER_URL),
                accent=0xFF4444,
            ),
        ]
        if infraction_val not in ['Terminated', 'Staff Blacklisted']:
            comps.append(
                _action_row(
                    _button("Appeal Infraction", f"appeal_btn_{infractionID}", style=2),
                ),
            )
        payload = _v2(*comps)

        channel = interaction.guild.get_channel(PUBLIC_INFRACTIONS_CHANNEL_ID)
        if not channel:
            try:
                channel = await interaction.guild.fetch_channel(PUBLIC_INFRACTIONS_CHANNEL_ID)
            except discord.NotFound:
                pass
        
        try:
            try:
                await user.send(f"We're sorry to inform you that you have received an infraction at **Los Angeles Roleplay**.\n\n- **Punishment:** {infraction_val}\n- **Reason:** {reason}\n- **Case ID:** {infractionID}\n\nYou can review and appeal this infraction in the infractions channel.")
            except discord.Forbidden:
                pass

            message_link = ""
            if channel:
                data = await self._post_v2(PUBLIC_INFRACTIONS_CHANNEL_ID, payload)
                msg_id = data.get("id")
                if msg_id:
                    message_link = f"https://discord.com/channels/{interaction.guild.id}/{PUBLIC_INFRACTIONS_CHANNEL_ID}/{msg_id}"

            await self.db.infractions.insert_one({
                "infractionID": infractionID,
                "userID": user.id,
                "infraction": infraction_val,
                "reason": reason,
                "issuedBy": interaction.user.id,
                "issuedOn": int(time.time()),
                "messageLink": message_link
            })

            if infraction_val in PUNISHMENT_ROLES:
                roles_to_remove = [interaction.guild.get_role(PUNISHMENT_ROLES[p]) for p in PUNISHMENT_ORDER if interaction.guild.get_role(PUNISHMENT_ROLES[p])]
                roles_to_remove = [r for r in roles_to_remove if r and r in member.roles]
                if roles_to_remove:
                    await member.remove_roles(*roles_to_remove)
                
                role_to_add = interaction.guild.get_role(PUNISHMENT_ROLES[infraction_val])
                if role_to_add:
                    await member.add_roles(role_to_add)

            if infraction_val in ("Terminated", "Staff Blacklisted"):
                try:
                    if infraction_val == "Staff Blacklisted":
                        blackout_role = interaction.guild.get_role(STAFF_BLACKLISTED_ROLE_ID)
                        if blackout_role:
                            await member.add_roles(blackout_role)
                    elif infraction_val == "Terminated":
                        terminated_role = interaction.guild.get_role(TERMINATED_ROLE_ID)
                        if terminated_role:
                            await member.add_roles(terminated_role)

                    await self.db.staff_data.delete_one({"userId": user.id})
                except Exception as e:
                    print(f"Error handling termination/blacklist: {e}")

            await interaction.followup.send(f"{E_CHECK} **Successfully** issued an infraction for **@{user.name}**.")

        except Exception as e:
            import traceback
            err_str = "".join(traceback.format_exception(type(e), e, e.__traceback__))
            print("Error issuing infraction:", err_str)
            await interaction.followup.send(f"{E_XMARK} An **error** occurred while issuing the infraction:\n```py\n{err_str[:1800]}\n```", ephemeral=True)

    @infractions.command(name="view", description="View all infractions for a user.")
    @app_commands.describe(user="The user to view infractions for")
    async def infractions_view(self, interaction: discord.Interaction, user: discord.User):
        if not self.has_permission(interaction):
            return await interaction.response.send_message(f"{E_WARNING} You do not have **permissions** to use this command.", ephemeral=True)
            
        await interaction.response.defer(ephemeral=True)
        
        cursor = self.db.infractions.find({"userID": user.id})
        infractions = await cursor.to_list(length=100)

        if not infractions:
            body = f"{E_XMARK} This user has no infractions."
        else:
            lines = []
            for inf in infractions:
                lines.append(
                    f"**Case `{inf.get('infractionID')}`**\n"
                    f"{E_PUNISH} **Punishment:** {inf.get('infraction')}\n"
                    f"{E_WARNING} **Reason:** {inf.get('reason')}\n"
                    f"{E_MEMBER} **Issued By:** <@{inf.get('issuedBy')}>\n"
                    f"{E_STATS} **Date:** <t:{inf.get('issuedOn', int(time.time()))}:F>"
                )
            body = "\n\n".join(lines)

        payload = _v2(
            _container(
                _text(f"## {E_PUNISH} Infractions — {user.name}"),
                _sep(),
                _text(body),
                _sep(),
                _text(f"-# {E_LOGO} Los Angeles Roleplay — Staff Management"),
                accent=0x254DA2,
            )
        )

        await interaction.followup.send(
            content=f"{E_PUNISH} **Infractions for {user.mention}** ({len(infractions)} total)",
            ephemeral=True,
        )

    @infractions.command(name="revoke", description="Revoke an infraction by its ID.")
    @app_commands.describe(infraction_id="The ID of the infraction to revoke")
    async def infractions_revoke(self, interaction: discord.Interaction, infraction_id: str):
        if not self.has_permission(interaction):
            return await interaction.response.send_message(f"{E_WARNING} You do not have **permissions** to use this command.", ephemeral=True)
            
        await interaction.response.defer(ephemeral=False)
        result = await self.db.infractions.delete_one({"infractionID": infraction_id})
        
        if result.deleted_count > 0:
            await interaction.followup.send(f"{E_SUCCESS} **Successfully** revoked infraction `{infraction_id}`.")
        else:
            await interaction.followup.send(f"{E_WARNING} Could not find an infraction with ID `{infraction_id}`.")

    @promotions.command(name="issue", description="Issue a promotion to a staff member.")
    @app_commands.describe(user="The staff member to issue a promotion to", rank="Select the rank for the promotion", reason="Reason for the promotion")
    async def promos_issue(self, interaction: discord.Interaction, user: discord.User, rank: discord.Role, reason: str):
        if not self.has_permission(interaction):
            return await interaction.response.send_message(f"{E_WARNING} You do not have **permissions** to use this command.", ephemeral=True)
            
        await interaction.response.defer(ephemeral=True)

        member = interaction.guild.get_member(user.id)
        if not member:
            return await interaction.followup.send(f"{E_XMARK} User not found in this server.", ephemeral=True)
            
        moderator = interaction.guild.get_member(interaction.user.id)

        if user.id == interaction.user.id:
            return await interaction.followup.send(f"{E_WARNING} You cannot **promote** yourself.", ephemeral=True)

        if moderator.top_role.position <= member.top_role.position:
            return await interaction.followup.send(f"{E_WARNING} You cannot **promote** someone with the same or higher rank as you.", ephemeral=True)

        if moderator.top_role.position <= rank.position:
            return await interaction.followup.send(f"{E_WARNING} You cannot **assign** a rank higher than your own.", ephemeral=True)

        if not any(r.id == EMPLOYEE_ROLE_ID for r in member.roles):
            return await interaction.followup.send(f"{E_WARNING} The **user** does not have the Employee role.", ephemeral=True)

        try:
            promotionId = generate_random_code(6)

            promo_payload = _v2(
                _container(
                    _image(PROMOTION_BANNER),
                    _sep(2),
                    _text(f"{user.mention}\n## {E_CHECK} Staff Promotion"),
                    _sep(),
                    _text(
                        f"> The high-ranking team have decided to grant you a promotion, congratulations!\n\n"
                        f"{E_MEMBER} **Issued By:** {interaction.user.mention}\n"
                        f"{E_MEMBER} **User:** {user.mention}\n"
                        f"{E_STATS} **New Rank:** {rank.mention}\n"
                        f"{E_WARNING} **Reason:** {reason}"
                    ),
                    _sep(2),
                    _image(FOOTER_URL),
                    accent=0x00FF3F,
                )
            )

            target_channel = interaction.guild.get_channel(PROMOTIONS_CHANNEL_ID)
            if not target_channel:
                try:
                    target_channel = await interaction.guild.fetch_channel(PROMOTIONS_CHANNEL_ID)
                except discord.NotFound:
                    pass
            message_link = ""
            if target_channel:
                data = await self._post_v2(PROMOTIONS_CHANNEL_ID, promo_payload)
                msg_id = data.get("id")
                if msg_id:
                    message_link = f"https://discord.com/channels/{interaction.guild.id}/{PROMOTIONS_CHANNEL_ID}/{msg_id}"

            await self.db.promotions.insert_one({
                "userId": user.id,
                "rankId": rank.id,
                "date": int(time.time()),
                "moderatorId": interaction.user.id,
                "promotionId": promotionId,
                "messageLink": message_link
            })

            staff_data = await self.db.staff_data.find_one({"userId": user.id})
            if staff_data:
                await self.db.staff_data.update_one({"userId": user.id}, {"$set": {"rank": rank.id}})
            else:
                await self.db.staff_data.insert_one({"userId": user.id, "robloxId": None, "rank": rank.id})

            if not any(r.id == rank.id for r in member.roles):
                await member.add_roles(rank)

            await interaction.followup.send(f"{E_CHECK} **Successfully** issued a promotion for **@{user.name}**.")
            
        except Exception as e:
            print("Error issuing promotion:", e)
            await interaction.followup.send(f"{E_XMARK} There was an **error** while executing this command.", ephemeral=True)

    @promotions.command(name="view", description="View all promotions for a specified user.")
    @app_commands.describe(user="The user to view promotion for")
    async def promos_view(self, interaction: discord.Interaction, user: discord.User):
        if not self.has_permission(interaction):
            return await interaction.response.send_message(f"{E_WARNING} You do not have **permissions** to use this command.", ephemeral=True)

        await interaction.response.defer(ephemeral=True)

        cursor = self.db.promotions.find({"userId": user.id})
        promotions = await cursor.to_list(length=100)

        if not promotions:
            return await interaction.followup.send(f"{E_WARNING} No **promotions** found for **@{user.name}**.", ephemeral=True)

        lines = []
        for p in promotions:
            rank = interaction.guild.get_role(p.get("rankId"))
            rank_name = rank.name if rank else "*Rank not found.*"
            link = p.get("messageLink", "None")
            link_md = f"[Click Here]({link})" if link and link.startswith("http") else "None"

            lines.append(
                f"**Case `{p.get('promotionId')}`**\n"
                f"{E_STATS} **New Rank:** {rank_name}\n"
                f"{E_MEMBER} **Issued By:** <@{p.get('moderatorId')}>\n"
                f"{E_STATS} **Time:** <t:{p.get('date')}:F>\n"
                f"-# **Message Link:** {link_md}"
            )

        body = "\n\n".join(lines)

        await interaction.followup.send(
            content=(
                f"{E_CHECK} **Promotions for {user.mention}** ({len(promotions)} total)\n\n"
                f"{body}"
            ),
            ephemeral=True,
        )

    @promotions.command(name="revoke", description="Revoke a promotion by its ID.")
    @app_commands.describe(promo_id="The ID of the promotion to delete")
    async def promos_revoke(self, interaction: discord.Interaction, promo_id: str):
        if not self.has_permission(interaction):
            return await interaction.response.send_message(f"{E_WARNING} You do not have **permissions** to use this command.", ephemeral=True)

        await interaction.response.defer(ephemeral=True)

        promotion = await self.db.promotions.find_one_and_delete({"promotionId": promo_id})
        if not promotion:
            return await interaction.followup.send(f"{E_WARNING} No **promotion** found with ID: {promo_id}", ephemeral=True)

        try:
            if promotion.get("messageLink"):
                msg_id_str = promotion["messageLink"].split("/")[-1]
                if msg_id_str.isdigit():
                    target_channel = interaction.guild.get_channel(PROMOTIONS_CHANNEL_ID)
                    if target_channel:
                        promo_msg = await target_channel.fetch_message(int(msg_id_str))
                        if promo_msg:
                            await promo_msg.reply(f"{E_XMARK} This **promotion** has been successfully revoked.")

            await interaction.followup.send(f"{E_CHECK} **Successfully** revoked the promotion.", ephemeral=True)
        except Exception as e:
            print("Error revoking promotion:", e)
            await interaction.followup.send(f"{E_XMARK} There was an **error** while executing this command.", ephemeral=True)

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(StaffManagement(bot))