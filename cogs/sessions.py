import os
import time
import traceback
import aiohttp
import asyncio
import discord
from discord import app_commands
from discord.ext import commands, tasks
import certifi
import motor.motor_asyncio
from dotenv import load_dotenv

load_dotenv()
MONGO_URL      = os.getenv("MONGO_URL", "")
PRC_SERVER_KEY = os.getenv("PRC_SERVER_KEY", "")
PRC_BASE       = "https://api.erlc.gg/v1"

PING_CONTENT = "@here | <@&1507418775543218319>"
REQUIRED_ROLE_ID     = 1507418644441731222
SESSION_ROLE_TO_GIVE = 1507418775543218319

E_SUCCESS = "<:check_mark:1507419575371956295>"
E_XMARK   = "<:X_:1507419580283486258>"
E_WARNING = "<:warning:1507419751075283005>"
E_CHECK   = "<:check_mark:1507419575371956295>"

BANNER_URL = (
    "https://media.discordapp.net/attachments/1499153192796164099/1499534938763165696/"
    "Roleplay_banner.png?ex=69f5263d&is=69f3d4bd&hm=cc436274037196b998c2a6d853ab4fb561d36d11148ae161222d373c51bcc11b&"
    "=&format=webp&quality=lossless"
)
FOOTER_URL = (
    "https://media.discordapp.net/attachments/1507742053143023817/1507743157385826334/Copy_of_Copy_of_MARKETPLACE_14.png?ex=6a1302bd&is=6a11b13d&hm=6e75e217683255760fe18cabbf401738a3f017f92451b9e5cd95d1823b9dfe34&=&format=webp&quality=lossless&width=1032&height=71"
)

def build_v2_components(text: str, buttons: list[dict] = None, shutdown_format: bool = False, banner_url: str = None) -> list:
    inner = {
        "type": 10,
        "content": text,
    }

    container_children = [
        ({"type": 12, "items": [{"media": {"url": banner_url}}]} if banner_url else {"type": 14, "divider": False, "spacing": 0}),
        {"type": 14},
        inner,
        {"type": 14},
        {"type": 12, "items": [{"media": {"url": FOOTER_URL}}]},
    ]

    components = [{"type": 17, "components": container_children}]
    if buttons:
        components.append({"type": 1, "components": buttons})
    return components

async def send_v2(http, channel_id: int, text: str, buttons: list[dict] = None, shutdown_format: bool = False, banner_url: str = None) -> dict:
    route = discord.http.Route("POST", "/channels/{channel_id}/messages", channel_id=channel_id)
    return await http.request(route, json={
        "flags": 32768,
        "components": build_v2_components(text, buttons, shutdown_format, banner_url),
    })

async def edit_v2(http, channel_id: int, message_id: int, text: str, buttons: list[dict] = None, banner_url: str = None) -> None:
    route = discord.http.Route(
        "PATCH", "/channels/{channel_id}/messages/{message_id}",
        channel_id=channel_id, message_id=message_id,
    )
    await http.request(route, json={
        "flags": 32768,
        "components": build_v2_components(text, buttons, False, banner_url),
    })

def vote_buttons(amount: int, required: int) -> list[dict]:
    return [
        {
            "type": 2,
            "style": 1,
            "label": f"{amount}/{required}",
            "custom_id": "florida_vote",
            "disabled": amount >= required,
        },
        {
            "type": 2,
            "style": 2,
            "label": "Votes",
            "custom_id": "florida_votes",
        },
    ]

def session_role_buttons(is_online: bool) -> list[dict]:
    return [
        {"type": 2, "style": 2, "label": "Session Role", "custom_id": "florida_session_role"},
        {
            "type": 2,
            "style": 3 if is_online else 4,
            "label": "Session Online" if is_online else "Session Offline",
            "custom_id": "florida_session_status",
            "disabled": True,
        },
    ]

def vote_text(required: int, amount: int) -> str:
    return (
        f"# <:lancrp:1507495868482191411> Session Vote\n"
        f"A session vote has been initiated for Los Angeles Roleplay! We want to know if you're ready "
        f"to dive into our next roleplay session. If we reach **{required}** votes, we will launch "
        f"the server! Make sure to cast your vote below if you are strictly available to play.\n\n"
        f"**Votes Required:** {amount}/{required}\n"
        f"-# Pings: {PING_CONTENT}"
    )

def panel_text(data: dict, is_online: bool, last_updated: int) -> str:
    """
    Build the Components V2 text for the live session panel from stored DB data.
    This means we never have to read back Discord message embeds.
    """
    status_line = "🟢 Online" if is_online else "🔴 Offline"
    lines = [
        f"# <:lancrp:1507495868482191411> Session Panel",
        f"**Status:** {status_line}",
        f"**Last Updated:** <t:{last_updated}:R>",
        "",
    ]

    if is_online and data:
        lines += [
            f"**Server Name:** {data.get('name', 'N/A')}",
            f"**Server Owner:** [@{data.get('ownerUsername', 'N/A')}]"
            f"(https://www.roblox.com/users/{data.get('ownerId', '0')}/profile)",
            f"**Server Code:** {data.get('joinKey', 'N/A')}",
            "",
            f"**Players:** {data.get('currentPlayers', 0)}/{data.get('maxPlayers', 0)}",
            f"**Active Staff:** {data.get('staffCount', 0)}",
            f"**Queue:** {data.get('queueCount', 0)}",
        ]

    return "\n".join(lines)

class SessionsDB:
    """
    Collections
    -----------
    session     – singleton doc tracking the current session state + panel location
    ssuvote     – singleton doc for the active vote
    session_history – append-only log of every session start/shutdown
    """

    _SESSION_DEFAULTS = {
        "status":         "offline",
        "channelId":      None,
        "messageId":      None,
        "startedAt":      None,
        "shutdownAt":     None,
        "joinKey":        None,
        "serverName":     None,
        "ownerUsername":  None,
        "ownerId":        None,
    }

    def __init__(self):
        self.client = motor.motor_asyncio.AsyncIOMotorClient(
            MONGO_URL, tlsCAFile=certifi.where()
        )
        db = self.client["florida_bot"]
        self.session_col = db["session"]
        self.ssuvote_col = db["ssuvote"]
        self.history_col = db["session_history"]

    async def get_session(self) -> dict:
        doc = await self.session_col.find_one({})
        if not doc:
            doc = dict(self._SESSION_DEFAULTS)
            await self.session_col.insert_one(doc)
        return doc

    async def update_session(self, data: dict) -> None:
        await self.session_col.update_one({}, {"$set": data}, upsert=True)

    async def get_vote(self) -> dict | None:
        return await self.ssuvote_col.find_one({})

    async def set_vote(self, data: dict | None) -> None:
        await self.ssuvote_col.delete_many({})
        if data:
            await self.ssuvote_col.insert_one(data)

    async def update_vote(self, data: dict) -> None:
        await self.ssuvote_col.update_one({}, {"$set": data})

    async def log_event(self, event: str, extra: dict = None) -> None:
        """Append a record to session_history (never mutated, grow-only)."""
        doc = {
            "event":     event,
            "timestamp": int(time.time()),
            **(extra or {}),
        }
        await self.history_col.insert_one(doc)

    async def get_history(self, limit: int = 20) -> list[dict]:
        cursor = self.history_col.find({}, {"_id": 0}).sort("timestamp", -1).limit(limit)
        return await cursor.to_list(length=limit)

async def get_roblox_username(user_id) -> str:
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get(f"https://users.roblox.com/v1/users/{user_id}") as r:
                if r.status == 200:
                    return (await r.json()).get("name", "Unknown")
    except Exception:
        pass
    return "Unknown"

async def get_server_data() -> dict | None:
    """Fetch server data from the PRC API (now uses separate endpoints)."""
    headers = {"server-key": PRC_SERVER_KEY}
    try:
        async with aiohttp.ClientSession(headers=headers) as s:
            async def fetch_endpoint(ep):
                async with s.get(f"{PRC_BASE}{ep}", timeout=aiohttp.ClientTimeout(total=8)) as r:
                    if r.status == 200:
                        return await r.json()
                    return None
            
            data, players, queue = await asyncio.gather(
                fetch_endpoint("/server"),
                fetch_endpoint("/server/players"),
                fetch_endpoint("/server/queue")
            )
            
            if not data:
                return None
                
            data["Players"] = players if players is not None else []
            data["Queue"] = queue if queue is not None else []
    except Exception:
        return None

    owner_id       = data.get("OwnerId")
    co_owner_ids   = data.get("CoOwnerIds", []) or []
    owner_username = await get_roblox_username(owner_id) if owner_id else "Unknown"

    players    = data.get("Players") or []
    staff_count = sum(
        1 for p in players
        if p.get("Permission", "Normal") != "Normal"
        or (
            ":" in p.get("Player", "") and
            int(p["Player"].split(":")[1]) in co_owner_ids
        )
    )

    queue = data.get("Queue") or []
    return {
        "name":           data.get("Name", "Unknown"),
        "ownerId":        owner_id or "N/A",
        "ownerUsername":  owner_username,
        "joinKey":        data.get("JoinKey", "N/A"),
        "currentPlayers": data.get("CurrentPlayers", 0),
        "maxPlayers":     data.get("MaxPlayers", 0),
        "staffCount":     staff_count,
        "queueCount":     len(queue) if isinstance(queue, list) else 0,
    }

class Sessions(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.db  = SessionsDB()

    session_group = app_commands.Group(name="session", description="Manage Los Angeles sessions")

    @commands.Cog.listener()
    async def on_ready(self):
        if not self.session_updater.is_running():
            self.session_updater.start()
        print("[Sessions] Cog ready.")

    def cog_unload(self):
        self.session_updater.cancel()

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type != discord.InteractionType.component:
            return
        custom_id = interaction.data.get("custom_id", "")
        try:
            if custom_id == "florida_vote":
                await self._handle_vote(interaction)
            elif custom_id == "florida_votes":
                await self._handle_view_votes(interaction)
            elif custom_id == "florida_session_role":
                await self._handle_session_role(interaction)
        except Exception:
            print(f"[on_interaction:{custom_id}] ERROR\n{traceback.format_exc()}")
            try:
                if not interaction.response.is_done():
                    await interaction.response.send_message(f"{E_XMARK} An error occurred.", ephemeral=True)
                else:
                    await interaction.followup.send(f"{E_XMARK} An error occurred.", ephemeral=True)
            except Exception:
                pass

    async def _handle_vote(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        vote_data = await self.db.get_vote()
        if not vote_data:
            return await interaction.followup.send(f"{E_XMARK} No active session vote.", ephemeral=True)

        if str(interaction.message.id) != str(vote_data.get("messageId")):
            return await interaction.followup.send(
                f"{E_WARNING} This vote is no longer active.", ephemeral=True
            )

        user_id  = str(interaction.user.id)
        voters   = vote_data.get("voters", [])
        amount   = vote_data.get("amount", 0)
        required = vote_data.get("amountRequired", 0)

        if user_id in voters:
            voters.remove(user_id)
            amount -= 1
            msg = "You have **unvoted** for this session."
        else:
            voters.append(user_id)
            amount += 1
            msg = f"{E_SUCCESS} You have **voted** for this session!"

        await self.db.update_vote({"voters": voters, "amount": amount})

        if amount >= required and (amount - (0 if msg.startswith(E_SUCCESS) else 1)) < required:
            await self.db.log_event("vote_reached", {"required": required, "voters": voters})

        await edit_v2(
            interaction.client.http,
            interaction.channel_id,
            interaction.message.id,
            vote_text(required, amount),
            vote_buttons(amount, required),
            banner_url="https://media.discordapp.net/attachments/1507742053143023817/1507742135670018069/Copy_of_Copy_of_MARKETPLACE_7.png?ex=6a1301c9&is=6a11b049&hm=0961189f4ee4c1cba5fb8ac38636ee77cf1f2ba0bc688041009c2dc2bb8bad20&=&format=webp&quality=lossless&width=928&height=310"
        )
        await interaction.followup.send(msg, ephemeral=True)

    async def _handle_view_votes(self, interaction: discord.Interaction):
        vote_data = await self.db.get_vote()
        if not vote_data:
            return await interaction.response.send_message(
                f"{E_XMARK} No active session vote.", ephemeral=True
            )
        voters = vote_data.get("voters", [])
        if not voters:
            return await interaction.response.send_message("No one has voted yet.", ephemeral=True)

        lines = []
        for vid in voters:
            m = interaction.guild.get_member(int(vid))
            lines.append(f"**@{m.name if m else 'Unknown'} ({vid})**")

        embed = discord.Embed(
            title="Current Voters",
            description="\n".join(lines)[:4000],
            color=0x254DA2,
            timestamp=discord.utils.utcnow(),
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    async def _handle_session_role(self, interaction: discord.Interaction):
        role = interaction.guild.get_role(SESSION_ROLE_TO_GIVE)
        if not role:
            return await interaction.response.send_message(f"{E_XMARK} Role not found.", ephemeral=True)

        if role in interaction.user.roles:
            await interaction.user.remove_roles(role)
            await interaction.response.send_message(f"Removed **{role.name}** from you.", ephemeral=True)
        else:
            await interaction.user.add_roles(role)
            await interaction.response.send_message(f"{E_SUCCESS} Given you **{role.name}**.", ephemeral=True)

    def has_permission(self, interaction: discord.Interaction) -> bool:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            return False
        return any(r.id == REQUIRED_ROLE_ID for r in interaction.user.roles)

    @session_group.command(name="shutdown", description="Issue a Los Angeles session shutdown.")
    async def cmd_ssd(self, interaction: discord.Interaction):
        if not self.has_permission(interaction):
            return await interaction.response.send_message(f"{E_WARNING} Missing permissions.", ephemeral=True)
        await interaction.response.defer(ephemeral=True)

        now = int(time.time())
        text = (
            f"# <:lancrp:1507495868482191411> Session Shutdown\n"
            f"The in-game server has been shut down! Do not join during this period or moderation "
            f"action will be taken. Another session will start soon — thank you!\n\n"
            f"**Shutdown:** <t:{now}:R>"
        )
        await send_v2(interaction.client.http, interaction.channel_id, text, shutdown_format=True, banner_url="https://media.discordapp.net/attachments/1507742053143023817/1507742136177655859/Copy_of_Copy_of_MARKETPLACE_6.png?ex=6a1301c9&is=6a11b049&hm=6a68bd68423343c6ced547a556fbc8d44756ba919d3a584674e73cfba235eb8d&=&format=webp&quality=lossless&width=928&height=310")

        await self.db.update_session({"status": "offline", "shutdownAt": now, "joinKey": None})
        await self.db.log_event("shutdown", {"channelId": str(interaction.channel_id)})

        await self._refresh_panel()
        await interaction.delete_original_response()

    @session_group.command(name="start", description="Issue a Los Angeles session startup.")
    async def cmd_ssu(self, interaction: discord.Interaction):
        if not self.has_permission(interaction):
            return await interaction.response.send_message(f"{E_WARNING} Missing permissions.", ephemeral=True)
        await interaction.response.defer(ephemeral=True)

        data = await get_server_data() or {
            "name": "Unknown", "ownerUsername": "Unknown",
            "ownerId": "0", "joinKey": "N/A",
        }
        now = int(time.time())

        vote_data  = await self.db.get_vote()
        voters_str = (
            ", ".join(f"<@{v}>" for v in vote_data.get("voters", []))
            if vote_data else ""
        )

        text = (
            f"# <:lancrp:1507495868482191411> Session Started\n"
            f"A session has started! Voters must join or face moderation.\n\n"
            f"- **Server Name:** {data['name']}\n"
            f"- **Server Owner:** [@{data['ownerUsername']}](https://www.roblox.com/users/{data['ownerId']}/profile)\n"
            f"- **Server Code:** {data['joinKey']}\n\n"
            f"-# Pings: {PING_CONTENT}\n"
            f"-# Voters: {voters_str}"
        )

        buttons = []
        if data.get("joinKey") and data["joinKey"] != "N/A":
            buttons.append({
                "type": 2, "style": 5, "label": "Quick Join",
                "url": f"https://erlc.gg/join/LANCRPS",
            })

        await send_v2(interaction.client.http, interaction.channel_id, text, buttons or None, banner_url="https://media.discordapp.net/attachments/1507742053143023817/1507742136605347931/Copy_of_Copy_of_MARKETPLACE_5.png?ex=6a1301c9&is=6a11b049&hm=8048a3e70f48710377b4ce1447e6d98b3988f288842f0df84bf21ffac66f179a&=&format=webp&quality=lossless&width=928&height=310")

        await self.db.update_session({
            "status":        "online",
            "startedAt":     now,
            "shutdownAt":    None,
            "joinKey":       data.get("joinKey"),
            "serverName":    data.get("name"),
            "ownerUsername": data.get("ownerUsername"),
            "ownerId":       str(data.get("ownerId", "")),
        })
        await self.db.log_event("start", {
            "serverName":    data.get("name"),
            "ownerUsername": data.get("ownerUsername"),
            "joinKey":       data.get("joinKey"),
            "channelId":     str(interaction.channel_id),
            "voterCount":    len(vote_data.get("voters", [])) if vote_data else 0,
        })

        await self._refresh_panel()
        await interaction.delete_original_response()

    @session_group.command(name="vote", description="Issue a Los Angeles session vote.")
    @app_commands.describe(amount_required="Required number of votes to launch.")
    async def cmd_ssuvote(self, interaction: discord.Interaction, amount_required: int):
        if not self.has_permission(interaction):
            return await interaction.response.send_message(f"{E_WARNING} Missing permissions.", ephemeral=True)
        if amount_required <= 0:
            return await interaction.response.send_message(f"{E_WARNING} Amount must be > 0.", ephemeral=True)
        await interaction.response.defer(ephemeral=True)

        res = await send_v2(
            interaction.client.http,
            interaction.channel_id,
            vote_text(amount_required, 0),
            vote_buttons(0, amount_required),
            banner_url="https://media.discordapp.net/attachments/1507742053143023817/1507742135670018069/Copy_of_Copy_of_MARKETPLACE_7.png?ex=6a1301c9&is=6a11b049&hm=0961189f4ee4c1cba5fb8ac38636ee77cf1f2ba0bc688041009c2dc2bb8bad20&=&format=webp&quality=lossless&width=928&height=310"
        )

        now = int(time.time())
        await self.db.set_vote({
            "messageId":      str(res["id"]),
            "channelId":      str(interaction.channel_id),
            "amountRequired": amount_required,
            "amount":         0,
            "voters":         [],
            "createdAt":      now,
            "createdBy":      str(interaction.user.id),
        })
        await self.db.log_event("vote_created", {
            "required":  amount_required,
            "channelId": str(interaction.channel_id),
            "messageId": str(res["id"]),
        })
        await interaction.delete_original_response()

    @session_group.command(name="low", description="Ping that the session is low on players.")
    async def cmd_low(self, interaction: discord.Interaction):
        if not self.has_permission(interaction):
            return await interaction.response.send_message(f"{E_WARNING} Missing permissions.", ephemeral=True)
        await interaction.response.defer(ephemeral=True)

        data     = await get_server_data()
        join_key = (data or {}).get("joinKey", "")
        text = (
            f"# <:lancrp:1507495868482191411> Session Low\n"
            f"Our session is experiencing a **low player count**. Join now and bring friends!\n\n"
            f"**Status:** <t:{int(time.time())}:R>\n"
            f"-# Pings: {PING_CONTENT}"
        )
        buttons = []
        if join_key and join_key != "N/A":
            buttons.append({
                "type": 2, "style": 5, "label": "Quick Join",
                "url": f"https://erlc.gg/join/LANCRPS",
            })
        await send_v2(interaction.client.http, interaction.channel_id, text, buttons or None, banner_url="https://media.discordapp.net/attachments/1507742053143023817/1507742135288594673/Copy_of_Copy_of_MARKETPLACE_8.png?ex=6a1301c9&is=6a11b049&hm=1752cfd80371bf2b3152e7770fa16dc5a65a9177a867283da6d453538b9511c9&=&format=webp&quality=lossless&width=928&height=310")
        await interaction.delete_original_response()

    @session_group.command(name="full", description="Ping that the server is full.")
    async def cmd_full(self, interaction: discord.Interaction):
        if not self.has_permission(interaction):
            return await interaction.response.send_message(f"{E_WARNING} Missing permissions.", ephemeral=True)
        await interaction.response.defer(ephemeral=True)

        data     = await get_server_data()
        join_key = (data or {}).get("joinKey", "")
        text = (
            f"# <:lancrp:1507495868482191411> Session Full\n"
            f"The server has reached max capacity! Keep trying to join.\n\n"
            f"**Got Full:** <t:{int(time.time())}:R>"
        )
        buttons = []
        if join_key and join_key != "N/A":
            buttons.append({
                "type": 2, "style": 5, "label": "Quick Join",
                "url": f"https://erlc.gg/join/LANCRPS",
            })
        await send_v2(interaction.client.http, interaction.channel_id, text, buttons or None, banner_url="https://media.discordapp.net/attachments/1507742053143023817/1507742135670018069/Copy_of_Copy_of_MARKETPLACE_7.png?ex=6a1301c9&is=6a11b049&hm=0961189f4ee4c1cba5fb8ac38636ee77cf1f2ba0bc688041009c2dc2bb8bad20&=&format=webp&quality=lossless&width=928&height=310")
        await interaction.delete_original_response()

    @session_group.command(name="history", description="View recent session history.")
    async def cmd_history(self, interaction: discord.Interaction):
        if not self.has_permission(interaction):
            return await interaction.response.send_message(f"{E_WARNING} Missing permissions.", ephemeral=True)

        records = await self.db.get_history(limit=10)
        if not records:
            return await interaction.response.send_message("No session history yet.", ephemeral=True)

        lines = []
        for r in records:
            ts    = r.get("timestamp", 0)
            event = r.get("event", "unknown")
            extra = ""
            if event == "start":
                extra = f" · {r.get('serverName', '')} · `{r.get('joinKey', 'N/A')}`"
            elif event == "vote_created":
                extra = f" · required {r.get('required', '?')} votes"
            lines.append(f"<t:{ts}:d> **{event}**{extra}")

        embed = discord.Embed(
            title="Session History",
            description="\n".join(lines),
            color=0x254DA2,
            timestamp=discord.utils.utcnow(),
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    async def _refresh_panel(self):
        """
        Edit the static panel message using data from MongoDB + a live PRC call.
        The panel message is purely Components V2, so we never read back Discord embeds.
        """
        try:
            session_doc = await self.db.get_session()
            channel_id  = session_doc.get("channelId")
            message_id  = session_doc.get("messageId")
            is_online   = session_doc.get("status") == "online"

            if not channel_id or not message_id:
                return

            live_data = await get_server_data() if is_online else None

            now = int(time.time())
            text = panel_text(live_data, is_online, now)

            extra_buttons: list[dict] = []
            join_key = (live_data or {}).get("joinKey") or session_doc.get("joinKey")
            if is_online and join_key and join_key != "N/A":
                extra_buttons.append({
                    "type": 2, "style": 5, "label": "Quick Join",
                    "url": f"https://erlc.gg/join/LANCRPS",
                })

            await edit_v2(
                self.bot.http,
                int(channel_id),
                int(message_id),
                text,
                session_role_buttons(is_online) + extra_buttons,
            )

            if live_data and live_data.get("joinKey"):
                await self.db.update_session({"joinKey": live_data["joinKey"]})

        except Exception:
            print(f"[_refresh_panel] ERROR\n{traceback.format_exc()}")

    @tasks.loop(seconds=60)
    async def session_updater(self):
        try:
            session_doc = await self.db.get_session()
            if session_doc.get("status") == "online":
                await self._refresh_panel()
        except Exception:
            print(f"[session_updater] ERROR\n{traceback.format_exc()}")

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Sessions(bot))