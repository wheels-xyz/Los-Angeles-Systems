import discord
import time
import logging
import os
import json
import aiohttp
import asyncio
from discord.ext import commands, tasks
from dotenv import load_dotenv
from cogs.sessions import SessionsDB

load_dotenv()

log = logging.getLogger("erlc-mod")

PRC_SERVER_KEY        = os.getenv("PRC_SERVER_KEY", "")
PRC_BASE              = "https://api.erlc.gg/v1"
PANEL_UPDATE_INTERVAL = 30
PANEL_STATE_FILE      = "panel_state.json"
LIFETIME_STATE_FILE   = "lifetime_state.json"

SERVER_NAME  = "Los Angeles Roleplay I New I Strict"
SERVER_OWNER = "`Larper29`"
SERVER_CODE  = "LANCRPS"

BANNER_URL = (
    "https://media.discordapp.net/attachments/1507742053143023817/1507747792494399640/Copy_of_Copy_of_MARKETPLACE_16.png?ex=6a13070e&is=6a11b58e&hm=4c697a470061127f11d2f3b8d948c56b241631b9943816d0a3a9b64acd49e7b4&=&format=webp&quality=lossless&width=1032&height=344"
)
FOOTER_URL = "https://cdn.discordapp.com/attachments/1507742053143023817/1507743157385826334/Copy_of_Copy_of_MARKETPLACE_14.png?ex=6a393e3d&is=6a37ecbd&hm=89e82c25ae7644c9fad0edb70c0a4e2391e99595c667cc950e3f1c0677918be6&animated=true"

STAFF_PERMISSIONS = {
    "Server Moderator",
    "Server Administrator",
    "Server Owner",
}

PING_ROLE_ID = 1507418775543218319

def save_panel_state(channel_id: int, message_id: int):
    with open(PANEL_STATE_FILE, "w") as f:
        json.dump({"channel_id": channel_id, "message_id": message_id}, f)
    log.info(f"[PANEL] State saved — channel={channel_id} message={message_id}")

def load_panel_state() -> tuple[int, int] | tuple[None, None]:
    if not os.path.exists(PANEL_STATE_FILE):
        return None, None
    try:
        with open(PANEL_STATE_FILE) as f:
            data = json.load(f)
        return data["channel_id"], data["message_id"]
    except Exception as e:
        log.warning(f"[PANEL] Could not load state: {e}")
        return None, None

def clear_panel_state():
    if os.path.exists(PANEL_STATE_FILE):
        os.remove(PANEL_STATE_FILE)
    log.info("[PANEL] State cleared")

def load_lifetime_state() -> tuple[int, set[str]]:
    if not os.path.exists(LIFETIME_STATE_FILE):
        return 0, set()
    try:
        with open(LIFETIME_STATE_FILE) as f:
            data = json.load(f)
        return data.get("lifetime", 0), set(data.get("seen_ids", []))
    except Exception as e:
        log.warning(f"[LIFETIME] Could not load state: {e}")
        return 0, set()

def save_lifetime_state(lifetime: int, seen_ids: set[str]):
    with open(LIFETIME_STATE_FILE, "w") as f:
        json.dump({"lifetime": lifetime, "seen_ids": list(seen_ids)}, f)

class PanelPRC:
    def __init__(self, key: str):
        self.key = key
        self._s: aiohttp.ClientSession | None = None

    async def _sess(self) -> aiohttp.ClientSession:
        if not self._s or self._s.closed:
            self._s = aiohttp.ClientSession(
                headers={"Server-Key": self.key, "Accept": "*/*"}
            )
        return self._s

    async def fetch(self) -> dict | None:
        try:
            s = await self._sess()
            
            async def get_json(endpoint: str):
                async with s.get(f"{PRC_BASE}{endpoint}", timeout=aiohttp.ClientTimeout(total=8)) as r:
                    if r.ok:
                        return await r.json()
                    return None
            
            server_info, players, queue = await asyncio.gather(
                get_json("/server"),
                get_json("/server/players"),
                get_json("/server/queue")
            )
            
            if not server_info:
                log.warning("[PANEL PRC] fetch failed to get /server")
                return None
                
            data = server_info.copy()
            data["Players"] = players if players is not None else []
            data["Queue"] = queue if queue is not None else []
            return data
        except Exception as e:
            log.warning(f"[PANEL PRC] fetch error: {e}")
            return None

    async def close(self):
        if self._s and not self._s.closed:
            await self._s.close()

def build_panel_payload(prc_data: dict | None, lifetime: int, session_started_at: int | None = None) -> dict:
    if prc_data:
        players       = prc_data.get("Players") or []
        queue         = prc_data.get("Queue") or []
        player_count  = prc_data.get("CurrentPlayers", len(players))
        max_players   = prc_data.get("MaxPlayers", 40)
        co_owner_ids  = prc_data.get("CoOwnerIds", []) or []
        staff_count   = sum(
            1 for p in players
            if p.get("Permission", "Normal") in STAFF_PERMISSIONS
            or (
                ":" in p.get("Player", "") and
                p["Player"].split(":")[1].isdigit() and
                int(p["Player"].split(":")[1]) in co_owner_ids
            )
        )
        queue_count   = len(queue) if isinstance(queue, list) else 0

        session_label    = "Status: Online"
        session_style    = 3
        is_online        = True
    else:
        player_count  = 0
        max_players   = 40
        staff_count   = 0
        queue_count   = 0

        session_label    = "Status: Offline"
        session_style    = 4
        is_online        = False

    if is_online and not session_started_at:
        session_started_at = 1781134380

    session_text = (
        "## <:lancrp:1507495868482191411>  Los Angeles Roleplay Sessions\n"
        "> Welcome to Los Angeles Roleplay sessions. We run on a session-based operating system — sessions are managed by our Session Managers, but please don't demand a session management action be taken."
    )

    server_info = (
        "### ER:LC Server Information\n"
        f"- Server Name: `{SERVER_NAME}`\n"
        f"- Server Join Code: `{SERVER_CODE}`\n"
        f"- Server Owner: {SERVER_OWNER}"
    )

    server_stats = (
        "### Server Statistics\n"
        f"- Player Count: `{player_count}/{max_players}`\n"
        f"- Staff In-Game: `{staff_count}`\n"
        f"- In Queue: `{queue_count}`"
    )

    now = int(time.time())
    timestamp_block = None
    if is_online and session_started_at:
        timestamp_block = {
            "type": 10,
            "content": f"-# Session active since <t:{int(session_started_at)}:R> · updated <t:{now}:R>"
        }

    components = [
        {
            "type": 17,
            "components": [
                {
                    "type": 12,
                    "items": [{"media": {"url": BANNER_URL}}]
                },
                {
                    "type": 10,
                    "content": session_text
                },
                {"type": 14, "divider": True, "spacing": 2},
                {
                    "type": 10,
                    "content": server_info
                },
                {"type": 14, "divider": True, "spacing": 2},
                {
                    "type": 10,
                    "content": server_stats
                },
                *( [timestamp_block] if timestamp_block else [] ),
                {"type": 14, "divider": True, "spacing": 2},
                {
                    "type": 12,
                    "items": [{"media": {"url": FOOTER_URL}}]
                },
                {
                    "type": 1,
                    "components": [
                        {
                            "type": 2,
                            "style": 2,
                            "label": "Session Notification",
                            "custom_id": "session_ping_toggle"
                        },
                        {
                            "type": 2,
                            "disabled": True,
                            "style": session_style,
                            "label": session_label,
                            "custom_id": "session_status"
                        },
                        {
                            "type": 2,
                            "style": 5,
                            "label": "Game Quick-Join",
                            "url": f"https://erlc.gg/join/{SERVER_CODE}",
                        }
                    ]
                }
            ]
        }
    ]

    return {"flags": 32768, "components": components, "embeds": []}

async def send_panel(bot: commands.Bot, channel_id: int, payload: dict) -> dict:
    url = f"https://discord.com/api/v10/channels/{channel_id}/messages"
    headers = {
        "Authorization": f"Bot {bot.http.token}",
        "Content-Type":  "application/json",
    }
    async with aiohttp.ClientSession() as session:
        async with session.post(url, headers=headers, json=payload) as resp:
            data = await resp.json()
            if not resp.ok:
                raise discord.HTTPException(resp, data)
            return data

async def edit_panel(
    bot: commands.Bot,
    channel_id: int,
    message_id: int,
    payload: dict,
):
    url = f"https://discord.com/api/v10/channels/{channel_id}/messages/{message_id}"
    headers = {
        "Authorization": f"Bot {bot.http.token}",
        "Content-Type":  "application/json",
    }
    async with aiohttp.ClientSession() as session:
        async with session.patch(url, headers=headers, json=payload) as resp:
            if not resp.ok:
                data = await resp.json()
                raise discord.HTTPException(resp, data)

class ERLCInfo(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot               = bot
        self.prc               = PanelPRC(PRC_SERVER_KEY)
        self.session_db        = SessionsDB()
        self.panel_channel_id: int | None = None
        self.panel_message_id: int | None = None

        self.lifetime_count, self.seen_player_ids = load_lifetime_state()
        log.info(f"[LIFETIME] Loaded — count={self.lifetime_count} seen={len(self.seen_player_ids)}")

        self.live_panel.start()

    def cog_unload(self):
        self.live_panel.cancel()

    def _update_lifetime(self, players: list[dict]) -> bool:
        changed = False
        for p in players:
            uid = str(p.get("Player") or p.get("id") or p.get("Username") or "")
            if uid and uid not in self.seen_player_ids:
                self.seen_player_ids.add(uid)
                self.lifetime_count += 1
                changed = True
        if changed:
            save_lifetime_state(self.lifetime_count, self.seen_player_ids)
            log.debug(f"[LIFETIME] Updated — count={self.lifetime_count}")
        return changed

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type != discord.InteractionType.component:
            return
        
        if interaction.data.get("custom_id") == "session_ping_toggle":
            x_emoji = str(discord.utils.get(interaction.client.emojis, name="X_")) or "❌"
            check_emoji = str(discord.utils.get(interaction.client.emojis, name="check_mark")) or "✅"
            if not interaction.guild:
                return await interaction.response.send_message(f"{x_emoji} This can only be used in a server.", ephemeral=True)
            role = interaction.guild.get_role(PING_ROLE_ID)
            if not role:
                return await interaction.response.send_message(f"{x_emoji} Ping role not found.", ephemeral=True)
            
            if role in interaction.user.roles:
                await interaction.user.remove_roles(role)
                await interaction.response.send_message(f"Removed **{role.name}** from you.", ephemeral=True)
            else:
                await interaction.user.add_roles(role)
                await interaction.response.send_message(f"{check_emoji} Given you **{role.name}**.", ephemeral=True)

    @commands.Cog.listener()
    async def on_ready(self):
        channel_id, message_id = load_panel_state()
        if not channel_id or not message_id:
            log.info("[PANEL] No saved state — run -erlcinfo to post the panel")
            return
        try:
            channel = self.bot.get_channel(channel_id) or await self.bot.fetch_channel(channel_id)
            await channel.fetch_message(message_id)
            self.panel_channel_id = channel_id
            self.panel_message_id = message_id
            log.info(f"[PANEL] ✅ Recovered after restart — message {message_id}")
        except discord.NotFound:
            log.warning("[PANEL] Saved message gone — clearing state")
            clear_panel_state()
        except Exception as e:
            log.warning(f"[PANEL] Recovery failed: {e}")

    @commands.command(name="erlcinfo", aliases=["erlci"])
    @commands.has_permissions(manage_messages=True)
    async def cmd_erlcinfo(self, ctx: commands.Context):
        """Post the live session panel. Updates every 30s and survives restarts."""

        if self.panel_channel_id and self.panel_message_id:
            try:
                ch  = self.bot.get_channel(self.panel_channel_id) or \
                      await self.bot.fetch_channel(self.panel_channel_id)
                msg = await ch.fetch_message(self.panel_message_id)
                await msg.delete()
            except (discord.NotFound, discord.Forbidden):
                pass
            self.panel_channel_id = None
            self.panel_message_id = None
            clear_panel_state()

        prc_data = await self.prc.fetch()
        if prc_data:
            self._update_lifetime(prc_data.get("Players") or [])

        session_doc = await self.session_db.get_session()
        session_started_at = session_doc.get("startedAt")
        if session_doc.get("status") != "online":
            session_started_at = None

        payload = build_panel_payload(prc_data, self.lifetime_count, session_started_at)
        raw = await send_panel(self.bot, ctx.channel.id, payload)

        self.panel_channel_id = ctx.channel.id
        self.panel_message_id = int(raw["id"])
        save_panel_state(self.panel_channel_id, self.panel_message_id)

        try:
            await ctx.message.delete()
        except discord.Forbidden:
            pass

        log.info(f"[PANEL] Posted (id={self.panel_message_id})")

    @tasks.loop(seconds=PANEL_UPDATE_INTERVAL)
    async def live_panel(self):
        if not self.panel_channel_id or not self.panel_message_id:
            channel_id, message_id = load_panel_state()
            if not channel_id or not message_id:
                return
            try:
                channel = self.bot.get_channel(channel_id) or await self.bot.fetch_channel(channel_id)
                await channel.fetch_message(message_id)
                self.panel_channel_id = channel_id
                self.panel_message_id = message_id
                log.info(f"[PANEL] ✅ Auto-recovered panel message {message_id}")
            except discord.NotFound:
                log.warning("[PANEL] Saved message gone — clearing state")
                clear_panel_state()
                return
            except Exception as e:
                log.debug(f"[PANEL] Recovery attempt failed (will retry): {e}")
                return

        try:
            prc_data = await self.prc.fetch()
            if prc_data:
                self._update_lifetime(prc_data.get("Players") or [])

            session_doc = await self.session_db.get_session()
            session_started_at = session_doc.get("startedAt")
            if session_doc.get("status") != "online":
                session_started_at = None

            payload = build_panel_payload(prc_data, self.lifetime_count, session_started_at)
            await edit_panel(self.bot, self.panel_channel_id, self.panel_message_id, payload)
            log.debug("[PANEL] Updated")
        except discord.NotFound:
            log.warning("[PANEL] Panel message deleted — clearing state")
            self.panel_channel_id = None
            self.panel_message_id = None
            clear_panel_state()
        except discord.HTTPException as e:
            log.warning(f"[PANEL] Edit failed: {e}")

    @live_panel.before_loop
    async def _before_panel(self):
        await self.bot.wait_until_ready()

async def setup(bot: commands.Bot):
    await bot.add_cog(ERLCInfo(bot))