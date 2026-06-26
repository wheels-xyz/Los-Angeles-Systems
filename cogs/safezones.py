import discord
from discord.ext import commands, tasks
import aiohttp
import os
import logging
import asyncio
from dotenv import load_dotenv

load_dotenv()
log = logging.getLogger("safezones")

PRC_SERVER_KEY = os.getenv("PRC_SERVER_KEY", "")
PRC_BASE = "https://api.erlc.gg/v2"

def _container(*comps: dict) -> dict:
    return {"type": 17, "components": list(comps)}

def _text(content: str) -> dict:
    return {"type": 10, "content": content}

def _sep(spacing: int = 2, divider: bool = True) -> dict:
    return {"type": 14, "spacing": spacing, "divider": divider}

def _v2(*comps: dict) -> dict:
    return {"flags": 32768, "components": list(comps)}

async def _rest_post(token: str, channel_id: int, payload: dict) -> dict:
    async with aiohttp.ClientSession() as s:
        async with s.post(
            f"https://discord.com/api/v10/channels/{channel_id}/messages",
            headers={"Authorization": f"Bot {token}", "Content-Type": "application/json"},
            json=payload,
        ) as resp:
            data = await resp.json()
            if not resp.ok:
                log.warning("[SAFEZONES] POST failed %s: %s", resp.status, data)
            return data

SAFEZONES = {
    "Civ Spawn": (764.035, 905.292, 2425.447, 2520.0),
    "Police Department": (1402.837, 1567.588, 1996.916, 2144.159),
    "Jail": (1679.796, 1820.048, 1852.269, 1963.386),
    "Gun Store": (485.806, 565.138, 1965.425, 2075.009)
}

LEO_TEAMS = {
    "Sheriff", "Police", "SWAT", "Highway Patrol",
    "Fire Department", "DOT", "Park Ranger",
}

ALERT_CHANNEL_ID = 1507417246014636052
import math

def distance(x1, z1, x2, z2) -> float:
    return math.sqrt((x2 - x1) ** 2 + (z2 - z1) ** 2)

def is_in_safezone(x: float, z: float) -> str | None:
    if x is None or z is None:
        return None
    for zone_name, (min_x, max_x, min_z, max_z) in SAFEZONES.items():
        if min_x <= x <= max_x and min_z <= z <= max_z:
            return zone_name
    return None

class Safezones(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.last_kill_timestamp = 0
        self.last_command_timestamp = 0
        self.prev_player_data: dict[str, tuple] = {}
        self.safezone_monitor.start()

    def cog_unload(self):
        self.safezone_monitor.cancel()

    async def send_erlc_command(self, session: aiohttp.ClientSession, command_string: str) -> bool:
        if not PRC_SERVER_KEY:
            return False
        url = f"{PRC_BASE}/server/command"
        headers = {
            "Server-Key": PRC_SERVER_KEY,
            "Content-Type": "application/json"
        }
        payload = {"command": command_string}
        
        for attempt in range(5):
            try:
                async with session.post(url, headers=headers, json=payload) as resp:
                    if resp.status == 200:
                        return True
                    elif resp.status == 429:
                        data = await resp.text()
                        import json
                        try:
                            json_data = json.loads(data)
                            retry_after = json_data.get("retry_after", 3.0)
                        except:
                            retry_after = 3.0
                        await asyncio.sleep(retry_after)
                        continue
                    else:
                        log.error(f"Failed to send command {command_string}: status {resp.status}")
                        return False
            except Exception as e:
                log.error(f"Failed to send command {command_string}: {e}")
                await asyncio.sleep(2.0)
        return False

    async def punish_player(self, killer: str, victim: str, zone_name: str):
        async with aiohttp.ClientSession() as session:
            await self.send_erlc_command(session, f":jail {killer}")
            await self.send_erlc_command(session, f":pm {killer} You have been jailed for Safezone killing.")
            await self.send_erlc_command(session, f":heal {victim}")
            
            title = "## <:siren:1508172170784674043> Safezone Kill Detected"
            desc = (
                f"<:X_:1507419580283486258> **Killer:** `{killer}`\n"
                f"<:Member:1507419550507995227> **Victim:** `{victim}`\n"
                f"**Location:** `{zone_name}`"
            )
            
            payload = _v2(
                _container(
                    _text(title),
                    _sep(),
                    _text(desc)
                )
            )
            
            await _rest_post(self.bot.http.token, ALERT_CHANNEL_ID, payload)

            await asyncio.sleep(3.0)
            
            await self.send_erlc_command(session, f":unjail {killer}")

    async def handle_autojail(self, victim_name: str, officer_name: str):
        """Handle command-based jail abuse at Civ Spawn: unjail victim, want the officer."""
        async with aiohttp.ClientSession() as session:
            await self.send_erlc_command(session, f":unjail {victim_name}")
            await self.send_erlc_command(session, f":wanted {officer_name}")
            await self.send_erlc_command(session, f":pm {officer_name} You have been wanted for illegally jailing at Civ Spawn.")

            title = "## <:siren:1508172170784674043> Illegal Jail Detected at Civ Spawn"
            desc = (
                f"<:Member:1507419550507995227> **Victim:** `{victim_name}` (unjailed)\n"
                f"<:X_:1507419580283486258> **Officer:** `{officer_name}` (wanted)\n"
                f"<:MP_Shield:1507419546124947617> **Method:** Command / Remote Server"
            )

            payload = _v2(
                _container(
                    _text(title),
                    _sep(),
                    _text(desc)
                )
            )

            await _rest_post(self.bot.http.token, ALERT_CHANNEL_ID, payload)

    @tasks.loop(seconds=10.0)
    async def safezone_monitor(self):
        if not PRC_SERVER_KEY:
            return
            
        url = f"{PRC_BASE}/server?Players=true&KillLogs=true&CommandLogs=true"
        headers = {"Server-Key": PRC_SERVER_KEY, "Accept": "application/json"}
        
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(url, headers=headers) as resp:
                    if resp.status != 200:
                        return
                    data = await resp.json()
            except Exception as e:
                log.error(f"Failed to fetch data for safezone monitor: {e}")
                return

        kill_logs = data.get("KillLogs", [])
        players = data.get("Players", [])
        command_logs = data.get("CommandLogs", [])

        current_player_data = {}
        for p in players:
            player_str = p.get("Player", "")
            username = player_str.split(":")[0] if ":" in player_str else player_str
            loc = p.get("Location", {})
            x = loc.get("LocationX")
            z = loc.get("LocationZ")
            team = p.get("Team", "")
            zone = is_in_safezone(x, z) if x is not None and z is not None else None
            current_player_data[username.lower()] = (x, z, zone, team)

        new_commands = []
        for cmd in command_logs:
            ts = cmd.get("Timestamp", 0)
            if ts > self.last_command_timestamp:
                new_commands.append(cmd)
        if command_logs:
            self.last_command_timestamp = max(c.get("Timestamp", 0) for c in command_logs)

        for uname_lower, (cur_x, cur_z, cur_zone, cur_team) in current_player_data.items():
            if cur_zone != "Jail":
                continue
            prev = self.prev_player_data.get(uname_lower)
            if not prev:
                continue
            prev_x, prev_z, prev_zone, prev_team = prev
            if prev_zone == "Civ Spawn" and cur_team not in LEO_TEAMS:
                officer_name = None
                for cmd in new_commands:
                    cmd_text = cmd.get("Command", "").lower().strip()
                    if cmd_text.startswith(":jail ") and uname_lower in cmd_text.lower():
                        cmd_player = cmd.get("Player", "")
                        officer_name = cmd_player.split(":")[0] if ":" in cmd_player else cmd_player
                        break

                if not officer_name:
                    continue
                    
                if "remote server" in officer_name.lower().strip():
                    continue

                display_name = uname_lower
                for p in players:
                    ps = p.get("Player", "")
                    un = ps.split(":")[0] if ":" in ps else ps
                    if un.lower() == uname_lower:
                        display_name = un
                        break
                asyncio.create_task(self.handle_autojail(display_name, officer_name))

        self.prev_player_data = current_player_data

        player_locations = {k: (v[0], v[1]) for k, v in current_player_data.items()}

        kill_logs.sort(key=lambda k: k.get("Timestamp", 0))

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

            killer_x, killer_z = player_locations.get(killer_name.lower(), (None, None))
            killer_zone = is_in_safezone(killer_x, killer_z)

            victim_x, victim_z = player_locations.get(victim_name.lower(), (None, None))
            victim_zone = is_in_safezone(victim_x, victim_z)
            
            zone_name = killer_zone or victim_zone
            
            if zone_name:
                asyncio.create_task(self.punish_player(killer_name, victim_name, zone_name))

    @safezone_monitor.before_loop
    async def before_safezone_monitor(self):
        await self.bot.wait_until_ready()
        
        if not PRC_SERVER_KEY:
            return
            
        url = f"{PRC_BASE}/server?KillLogs=true&CommandLogs=true"
        headers = {"Server-Key": PRC_SERVER_KEY, "Accept": "application/json"}
        
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(url, headers=headers) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        kill_logs = data.get("KillLogs", [])
                        command_logs = data.get("CommandLogs", [])
                        if kill_logs:
                            self.last_kill_timestamp = max(k.get("Timestamp", 0) for k in kill_logs)
                        if command_logs:
                            self.last_command_timestamp = max(c.get("Timestamp", 0) for c in command_logs)
            except Exception as e:
                log.error(f"Failed to initialize timestamps: {e}")

async def setup(bot: commands.Bot):
    await bot.add_cog(Safezones(bot))
