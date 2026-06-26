import re
import time
import asyncio
import logging
import os
import aiohttp
import discord
from collections import defaultdict
from discord.ext import commands, tasks
from dotenv import load_dotenv

load_dotenv()
log = logging.getLogger("automations")

PRC_SERVER_KEY = os.getenv("PRC_SERVER_KEY", "")
PRC_BASE = "https://api.erlc.gg/v2"

CMD_LOG_CHANNEL_ID      = 1507417310556717128
KICK_BAN_LOG_CHANNEL_ID = 1507417313278689290
AUTOMATION_LOG_CHANNEL  = 1512603632678338682

E_SIREN      = "<:siren:1508172170784674043>"
E_XMARK      = "<:X_:1507419580283486258>"
E_CHECK      = "<:check_mark:1507419575371956295>"
E_WARNING    = "<:warning:1507419751075283005>"
E_MEMBER     = "<:Member:1507419550507995227>"
E_SHIELD     = "<:MP_Shield:1507419546124947617>"
E_LOGO       = "<:lancrp:1507495868482191411>"
E_PUNISH     = "<:punishment:1508172010088304782>"
E_LIVERY     = "<:liveries:1508171866039255131>"
E_DANGER     = "<:gdanger:1507419618527150222>"
E_STATS      = "<:stats:1507419613498179755>"

LIVERY_TEAMS = {
    "Sheriff", "Police", "SWAT", "Highway Patrol",
    "Fire Department", "DOT", "Park Ranger",
}

MASS_KICK_THRESHOLD = 10
MASS_BAN_THRESHOLD  = 5
MASS_KILL_COUNT     = 5
MASS_KILL_WINDOW    = 60

def _container(*comps: dict, accent: int | None = None) -> dict:
    d: dict = {"type": 17, "components": list(comps)}
    if accent is not None:
        d["accent_color"] = accent
    return d

def _text(content: str) -> dict:
    return {"type": 10, "content": content}

def _sep(spacing: int = 1, divider: bool = True) -> dict:
    return {"type": 14, "spacing": spacing, "divider": divider}

def _v2(*comps: dict) -> dict:
    return {"flags": 32768, "components": list(comps)}

class Automations(commands.Cog):
    """
    Automated ERLC server protections:
    1. Kick-all detection → unadmin/unmod/ban the abuser
    2. Ban-all detection → unadmin/ban the abuser + unban all victims
    3. Standard livery warning → PM LEO/FD/DOT/Sheriff with default livery
    4. Mass-kill auto-ban → ban players with 5+ kills in 60 seconds
    """

    def __init__(self, bot: commands.Bot):
        self.bot = bot

        self._pending_ban_all_staff: tuple[str, str] | None = None
        self._handled_kick_all: set[str] = set()

        self.warned_livery_players: set[str] = set()

        self.kill_timestamps: dict[str, list[float]] = defaultdict(list)
        self.banned_killers: set[str] = set()
        self.last_kill_timestamp: float = 0.0

        self._livery_check_count: int = 0
        self._kill_check_count: int = 0
        self._HEARTBEAT_INTERVAL: int = 20

        self.livery_monitor.start()
        self.mass_kill_monitor.start()

    def cog_unload(self):
        self.livery_monitor.cancel()
        self.mass_kill_monitor.cancel()

    async def _post_v2(self, channel_id: int, payload: dict) -> dict:
        """Send a Components v2 message via REST."""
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
                    log.warning("[AUTOMATIONS] REST POST → %s | %s", resp.status, data)
                return data if isinstance(data, dict) else {}

    async def send_erlc_command(self, session: aiohttp.ClientSession, command_string: str) -> bool:
        """Send a command to the ERLC server with retry + rate-limit handling."""
        import json as _json
        if not PRC_SERVER_KEY:
            return False
        url = f"{PRC_BASE}/server/command"
        headers = {
            "Server-Key": PRC_SERVER_KEY,
            "Content-Type": "application/json",
        }
        payload = {"command": command_string}

        for attempt in range(5):
            try:
                async with session.post(url, headers=headers, json=payload) as resp:
                    if resp.status == 200:
                        return True
                    elif resp.status == 429:
                        text = await resp.text()
                        try:
                            retry_after = _json.loads(text).get("retry_after", 3.0)
                        except Exception:
                            retry_after = 3.0
                        await asyncio.sleep(retry_after)
                        continue
                    else:
                        log.error("[AUTOMATIONS] Command %s failed: %s", command_string, resp.status)
                        return False
            except Exception as e:
                log.error("[AUTOMATIONS] Command %s error: %s", command_string, e)
                await asyncio.sleep(2.0)
        return False

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        """Monitor PRC webhook channels for :kick all / :ban all abuse."""
        if not message.embeds:
            return
        if message.webhook_id is None:
            return

        if message.channel.id == CMD_LOG_CHANNEL_ID:
            for embed in message.embeds:
                desc = (embed.description or "").lower()
                full_text = desc
                for field in embed.fields:
                    full_text += " " + (field.value or "").lower()

                if ":kick all" in full_text:
                    staff_name, staff_id, _ = self._parse_webhook_embed(embed.description or "")
                    if staff_name:
                        log.warning("[AUTOMATIONS] :kick all command detected from %s", staff_name)
                        await self._punish_kick_all(staff_name, staff_id)
                elif ":ban all" in full_text:
                    staff_name, staff_id, _ = self._parse_webhook_embed(embed.description or "")
                    if staff_name:
                        log.warning("[AUTOMATIONS] :ban all command detected from %s", staff_name)
                        self._pending_ban_all_staff = (staff_name, staff_id)
            return

        if message.channel.id == KICK_BAN_LOG_CHANNEL_ID:
            for embed in message.embeds:
                title = (embed.title or "").strip().lower()
                desc = embed.description or ""

                if "kicked" in title:
                    await self._handle_mass_kick(desc)
                elif "banned" in title:
                    await self._handle_mass_ban(desc)

    def _parse_webhook_embed(self, description: str) -> tuple[str, str, list[str]]:
        """
        Parse the PRC webhook embed description.

        Format: [username:robloxId](url) kicked/banned `player1, player2, ...`
        Returns: (staff_username, staff_roblox_id, [victim1, victim2, ...])
        """
        staff_username = ""
        staff_roblox_id = ""
        victims = []

        staff_match = re.match(r'\[([^:]+):(\d+)\]', description)
        if staff_match:
            staff_username = staff_match.group(1)
            staff_roblox_id = staff_match.group(2)

        victims_match = re.search(r'`([^`]+)`', description)
        if victims_match:
            raw = victims_match.group(1)
            victims = [v.strip() for v in raw.split(",") if v.strip()]

        return staff_username, staff_roblox_id, victims

    async def _punish_kick_all(self, staff_name: str, staff_id: str):
        """Punish a staff member who used :kick all."""
        if staff_name.lower() in self._handled_kick_all:
            return
        self._handled_kick_all.add(staff_name.lower())

        async with aiohttp.ClientSession() as session:
            await self.send_erlc_command(session, f":unadmin {staff_name}")
            await asyncio.sleep(1.0)
            await self.send_erlc_command(session, f":unmod {staff_name}")
            await asyncio.sleep(1.0)
            await self.send_erlc_command(session, f":ban {staff_name}")

        payload = _v2(
            _container(
                _text(f"## {E_SIREN} :kick all Detected"),
                _sep(),
                _text(
                    f"{E_PUNISH} **Abuser:** `{staff_name}` (`{staff_id}`)\n"
                    f"{E_SHIELD} **Actions Taken:**\n"
                    f"> {E_XMARK} Removed admin permissions\n"
                    f"> {E_XMARK} Removed mod permissions\n"
                    f"> {E_XMARK} Banned from server"
                ),
                _sep(),
                _text(f"-# {E_LOGO} Los Angeles Roleplay — Automated Protection"),
                accent=0xFF4444,
            )
        )
        await self._post_v2(AUTOMATION_LOG_CHANNEL, payload)

    async def _handle_mass_kick(self, description: str):
        """Handle a kick webhook — detect :kick all from the result."""
        staff_name, staff_id, victims = self._parse_webhook_embed(description)
        if not staff_name or len(victims) < MASS_KICK_THRESHOLD:
            return

        log.warning("[AUTOMATIONS] :kick all detected! %s kicked %d players", staff_name, len(victims))

        await self._punish_kick_all(staff_name, staff_id)

        victim_names = ", ".join(f"`{v}`" for v in victims)
        if len(victim_names) > 1024:
            victim_names = victim_names[:1020] + "..."

        payload = _v2(
            _container(
                _text(f"## {E_MEMBER} :kick all — Kicked Players ({len(victims)})"),
                _sep(),
                _text(victim_names),
                _sep(),
                _text(f"-# {E_LOGO} Los Angeles Roleplay — Automated Protection"),
                accent=0xFF4444,
            )
        )
        await self._post_v2(AUTOMATION_LOG_CHANNEL, payload)

    async def _handle_mass_ban(self, description: str):
        """Handle a :ban all — punish the staff member and unban all victims."""
        staff_name, staff_id, victims = self._parse_webhook_embed(description)
        if not staff_name or len(victims) < MASS_BAN_THRESHOLD:
            return

        log.warning("[AUTOMATIONS] :ban all detected! %s banned %d players", staff_name, len(victims))

        filtered_victims = [v for v in victims if v.lower() != staff_name.lower()]

        id_map = {}
        async with aiohttp.ClientSession() as session:
            url = "https://users.roblox.com/v1/usernames/users"
            for i in range(0, len(filtered_victims), 100):
                chunk = filtered_victims[i:i+100]
                payload = {"usernames": chunk, "excludeBannedUsers": False}
                try:
                    async with session.post(url, json=payload) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            for u in data.get("data", []):
                                id_map[u["requestedUsername"].lower()] = u["id"]
                except Exception as e:
                    log.error("[AUTOMATIONS] Failed to fetch roblox IDs: %s", e)

        async with aiohttp.ClientSession() as session:
            await self.send_erlc_command(session, f":unadmin {staff_name}")
            await asyncio.sleep(1.0)
            await self.send_erlc_command(session, f":ban {staff_name}")
            await asyncio.sleep(1.0)

            unban_targets = []
            for i, victim in enumerate(filtered_victims):
                victim_id = id_map.get(victim.lower())
                target = str(victim_id) if victim_id else victim
                unban_targets.append(target)
                await self.send_erlc_command(session, f":unban {target}")
                if (i + 1) % 3 == 0:
                    await asyncio.sleep(2.0)
                else:
                    await asyncio.sleep(0.5)

        victim_names = ", ".join(f"`{v}`" for v in unban_targets)
        if len(victim_names) > 1024:
            victim_names = victim_names[:1020] + "..."

        unbanned_count = len(filtered_victims)

        payload = _v2(
            _container(
                _text(f"## {E_SIREN} :ban all Detected"),
                _sep(),
                _text(
                    f"{E_PUNISH} **Abuser:** `{staff_name}` (`{staff_id}`)\n"
                    f"{E_SHIELD} **Actions Taken:**\n"
                    f"> {E_XMARK} Removed admin permissions\n"
                    f"> {E_XMARK} Banned from server"
                ),
                _sep(),
                _text(
                    f"{E_CHECK} **Players Unbanned ({unbanned_count}):**\n"
                    f"{victim_names}"
                ),
                _sep(),
                _text(f"-# {E_LOGO} Los Angeles Roleplay — Automated Protection"),
                accent=0xFF4444,
            )
        )
        await self._post_v2(AUTOMATION_LOG_CHANNEL, payload)

    @tasks.loop(seconds=15.0)
    async def livery_monitor(self):
        """Poll vehicle data and warn LEO/FD/DOT/Sheriff players using standard liveries."""
        if not PRC_SERVER_KEY:
            return

        self._livery_check_count += 1

        if self._livery_check_count % self._HEARTBEAT_INTERVAL == 0:
            payload = _v2(
                _container(
                    _text(
                        f"{E_CHECK} **Livery Monitor** — Online\n"
                        f"-# Checked `{self._livery_check_count}` times · Running every `15s`"
                    ),
                    accent=0x2B2D31,
                )
            )
            await self._post_v2(AUTOMATION_LOG_CHANNEL, payload)

        url = f"{PRC_BASE}/server?Players=true&Vehicles=true"
        headers = {"Server-Key": PRC_SERVER_KEY, "Accept": "application/json"}

        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(url, headers=headers) as resp:
                    if resp.status != 200:
                        return
                    data = await resp.json()
            except Exception as e:
                log.error("[AUTOMATIONS] Livery fetch error: %s", e)
                return

        players = data.get("Players", [])
        vehicles = data.get("Vehicles", [])

        if not players or not vehicles:
            return

        player_lookup: dict[str, tuple[str, str]] = {}
        current_players: set[str] = set()
        for p in players:
            player_str = p.get("Player", "")
            if ":" not in player_str:
                continue
            username, roblox_id = player_str.split(":", 1)
            team = p.get("Team", "Civilian")
            player_lookup[roblox_id] = (username, team)
            current_players.add(username.lower())

        self.warned_livery_players = {
            p for p in self.warned_livery_players if p in current_players
        }

        players_to_warn: list[str] = []
        for v in vehicles:
            owner_str = str(v.get("Owner", ""))
            if ":" in owner_str:
                owner_id = owner_str.split(":")[1]
                owner_name = owner_str.split(":")[0]
            else:
                owner_id = owner_str
                owner_name = owner_str

            if owner_id in player_lookup:
                username, team = player_lookup[owner_id]
            else:
                username = owner_name
                team = "Civilian"

            if team not in LIVERY_TEAMS:
                continue

            texture = v.get("Texture")
            if texture is None or texture == 0 or texture == "" or texture == "0":
                if username.lower() not in self.warned_livery_players:
                    players_to_warn.append(username)
                    self.warned_livery_players.add(username.lower())

        if not players_to_warn:
            return

        async with aiohttp.ClientSession() as session:
            targets = ",".join(players_to_warn)
            await self.send_erlc_command(
                session,
                f":pm {targets} You are using a standard livery change the livery to a custom one to not get wanted."
            )

        warned_names = ", ".join(f"`{p}`" for p in players_to_warn)
        if len(warned_names) > 1024:
            warned_names = warned_names[:1020] + "..."

        payload = _v2(
            _container(
                _text(f"## {E_LIVERY} Standard Livery Warning"),
                _sep(),
                _text(
                    f"{E_WARNING} **Players Warned ({len(players_to_warn)}):**\n"
                    f"{warned_names}"
                ),
                _sep(),
                _text(f"-# {E_LOGO} Los Angeles Roleplay — Livery Enforcement"),
                accent=0xFFAA00,
            )
        )
        await self._post_v2(AUTOMATION_LOG_CHANNEL, payload)

    @livery_monitor.before_loop
    async def _before_livery(self):
        await self.bot.wait_until_ready()

    @tasks.loop(seconds=10.0)
    async def mass_kill_monitor(self):
        """Poll kill logs and ban players with 5+ kills in 60 seconds."""
        if not PRC_SERVER_KEY:
            return

        self._kill_check_count += 1

        if self._kill_check_count % self._HEARTBEAT_INTERVAL == 0:
            payload = _v2(
                _container(
                    _text(
                        f"{E_CHECK} **Kill Monitor** — Online\n"
                        f"-# Checked `{self._kill_check_count}` times · Running every `10s`"
                    ),
                    accent=0x2B2D31,
                )
            )
            await self._post_v2(AUTOMATION_LOG_CHANNEL, payload)

        url = f"{PRC_BASE}/server?KillLogs=true"
        headers = {"Server-Key": PRC_SERVER_KEY, "Accept": "application/json"}

        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(url, headers=headers) as resp:
                    if resp.status != 200:
                        return
                    data = await resp.json()
            except Exception as e:
                log.error("[AUTOMATIONS] Kill log fetch error: %s", e)
                return

        kill_logs = data.get("KillLogs", [])
        if not kill_logs:
            return

        kill_logs.sort(key=lambda k: k.get("Timestamp", 0))
        now = time.time()

        for kill in kill_logs:
            timestamp = kill.get("Timestamp", 0)
            if timestamp <= self.last_kill_timestamp:
                continue

            self.last_kill_timestamp = timestamp

            killer_full = kill.get("Killer", "")
            victim_full = kill.get("Killed", "")

            killer_name = killer_full.split(":")[0] if ":" in killer_full else killer_full
            victim_name = victim_full.split(":")[0] if ":" in victim_full else victim_full

            if killer_name == victim_name or not killer_name:
                continue

            killer_lower = killer_name.lower()

            if killer_lower in self.banned_killers:
                continue

            self.kill_timestamps[killer_lower].append(timestamp)

        players_to_ban: list[tuple[str, list[str]]] = []

        for killer_lower, timestamps in list(self.kill_timestamps.items()):
            cutoff = now - MASS_KILL_WINDOW
            self.kill_timestamps[killer_lower] = [t for t in timestamps if t > cutoff]

            if len(self.kill_timestamps[killer_lower]) >= MASS_KILL_COUNT:
                if killer_lower not in self.banned_killers:
                    self.banned_killers.add(killer_lower)

                    proper_name = killer_lower
                    for kill in kill_logs:
                        k = kill.get("Killer", "")
                        kn = k.split(":")[0] if ":" in k else k
                        if kn.lower() == killer_lower:
                            proper_name = kn
                            break

                    victims = []
                    for kill in kill_logs:
                        k = kill.get("Killer", "")
                        kn = k.split(":")[0] if ":" in k else k
                        if kn.lower() == killer_lower:
                            v = kill.get("Killed", "")
                            vn = v.split(":")[0] if ":" in v else v
                            if vn and vn != kn:
                                victims.append(vn)

                    players_to_ban.append((proper_name, victims))

            if not self.kill_timestamps[killer_lower]:
                del self.kill_timestamps[killer_lower]

        if not players_to_ban:
            return

        async with aiohttp.ClientSession() as session:
            for killer_name, victims in players_to_ban:
                await self.send_erlc_command(session, f":ban {killer_name}")
                await asyncio.sleep(1.0)

                unique_victims = list(dict.fromkeys(victims))
                victim_names = ", ".join(f"`{v}`" for v in unique_victims)
                if len(victim_names) > 1024:
                    victim_names = victim_names[:1020] + "..."

                kill_count = len(self.kill_timestamps.get(killer_name.lower(), [])) or len(victims)

                payload = _v2(
                    _container(
                        _text(f"## {E_DANGER} Mass Kill Detected"),
                        _sep(),
                        _text(
                            f"{E_PUNISH} **Killer:** `{killer_name}`\n"
                            f"{E_STATS} **Kills in 60s:** `{kill_count}`\n"
                            f"{E_XMARK} **Action:** Banned from server"
                        ),
                        _sep(),
                        _text(
                            f"{E_MEMBER} **Victims:**\n"
                            f"{victim_names}"
                        ),
                        _sep(),
                        _text(f"-# {E_LOGO} Los Angeles Roleplay — Automated Protection"),
                        accent=0xFF0000,
                    )
                )
                await self._post_v2(AUTOMATION_LOG_CHANNEL, payload)

    @mass_kill_monitor.before_loop
    async def _before_mass_kill(self):
        await self.bot.wait_until_ready()

        if not PRC_SERVER_KEY:
            return
        url = f"{PRC_BASE}/server?KillLogs=true"
        headers = {"Server-Key": PRC_SERVER_KEY, "Accept": "application/json"}
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(url, headers=headers) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        kill_logs = data.get("KillLogs", [])
                        if kill_logs:
                            self.last_kill_timestamp = max(k.get("Timestamp", 0) for k in kill_logs)
            except Exception as e:
                log.error("[AUTOMATIONS] Failed to initialize kill log watermark: %s", e)

async def setup(bot: commands.Bot):
    await bot.add_cog(Automations(bot))
