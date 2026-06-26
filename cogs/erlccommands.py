import discord
import aiohttp
import os
import logging
from discord.ext import commands
from discord import app_commands
from dotenv import load_dotenv

import erlc_common as ec

load_dotenv()
log = logging.getLogger("erlc-mod")

PRC_SERVER_KEY = os.getenv("PRC_SERVER_KEY", "")
PRC_BASE = "https://api.erlc.gg/v1"

class ERLCCommands(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def send_erlc_command(self, command_string: str) -> tuple[bool, str]:
        """Send a command to the ERLC server via the PRC API."""
        import json
        import asyncio

        normalized_cmd = " ".join(command_string.lower().split())
        if normalized_cmd.startswith((":ban all", "ban all", ":kick all", "kick all", ":shutdown", "shutdown")):
            return False, "This command is marked as a raid command and cannot be executed."

        if not PRC_SERVER_KEY:
            return False, "Server Key is not configured in the bot's environment."

        url = f"{PRC_BASE}/server/command"
        headers = {
            "Server-Key": PRC_SERVER_KEY,
            "Content-Type": "application/json"
        }
        payload = {"command": command_string}

        async with aiohttp.ClientSession() as session:
            for attempt in range(3):
                try:
                    async with session.post(url, headers=headers, json=payload) as resp:
                        if resp.status == 200:
                            return True, "Command executed successfully."
                        elif resp.status == 429:
                            data = await resp.text()
                            try:
                                json_data = json.loads(data)
                                retry_after = json_data.get("retry_after", 3.0)
                            except:
                                retry_after = 3.0
                                
                            if attempt < 2:
                                await asyncio.sleep(retry_after)
                                continue
                            else:
                                safe_data = data.replace(PRC_SERVER_KEY, "[REDACTED]")
                                return False, f"Server returned error {resp.status} (Rate Limited): {safe_data}"
                        else:
                            data = await resp.text()
                            safe_data = data.replace(PRC_SERVER_KEY, "[REDACTED]")
                            return False, f"Server returned error {resp.status}: {safe_data}"
                except Exception as e:
                    log.error(f"[ERLC CMD] Request failed on attempt {attempt+1}: {e}")
                    if attempt < 2:
                        await asyncio.sleep(2.0)
                        continue
                    return False, f"Failed to reach the API: {e}"

    erlc = app_commands.Group(name="erlc", description="ERLC Private Server Commands")

    @erlc.command(name="command", description="Execute a command in the private server")
    @app_commands.describe(
        command="Command to run",
        input="Any additional input (e.g. message, player name)"
    )
    @app_commands.choices(command=[
        app_commands.Choice(name=":refresh", value=":refresh"),
        app_commands.Choice(name=":respawn", value=":respawn"),
        app_commands.Choice(name=":heal", value=":heal"),
        app_commands.Choice(name=":jail", value=":jail"),
        app_commands.Choice(name=":wanted", value=":wanted"),
        app_commands.Choice(name=":unwanted", value=":unwanted"),
        app_commands.Choice(name=":time", value=":time"),
        app_commands.Choice(name=":weather", value=":weather"),
        app_commands.Choice(name=":startfire", value=":startfire"),
        app_commands.Choice(name=":stopfire", value=":stopfire"),
        app_commands.Choice(name=":pt", value=":pt"),
        app_commands.Choice(name=":m", value=":m"),
        app_commands.Choice(name=":h", value=":h"),
        app_commands.Choice(name=":kick", value=":kick"),
        app_commands.Choice(name=":ban", value=":ban"),
        app_commands.Choice(name=":slock", value=":slock"),
        app_commands.Choice(name=":unslock", value=":unslock"),
    ])
    async def erlc_command_slash(self, interaction: discord.Interaction, command: app_commands.Choice[str], input: str = None):
        if not interaction.user.guild_permissions.manage_messages:
            return await interaction.response.send_message(
                view=ec.error_view("You do not have permission to use in-game commands."), ephemeral=True)

        await interaction.response.defer()

        full_command = f"{command.value} {input}" if input else command.value
        success, message = await self.send_erlc_command(full_command)

        if success:
            await interaction.followup.send(view=ec.success_view(f"Successfully sent command: `{full_command}`"))
        else:
            await interaction.followup.send(view=ec.error_view(f"Failed to send command: `{message}`"))

    @commands.command(name="erlc", aliases=["erlccommand"])
    async def erlc_prefix(self, ctx: commands.Context, *, raw_command: str):
        """Execute a raw in-game ERLC command (e.g. -erlc :m Hello)."""
        if not ctx.author.guild_permissions.manage_messages:
            return await ctx.send(view=ec.error_view("You do not have permission to use in-game commands."))

        if raw_command.lower().startswith("command "):
            raw_command = raw_command[8:]

        success, message = await self.send_erlc_command(raw_command)
        if success:
            await ctx.send(view=ec.success_view(f"Successfully sent command: `{raw_command}`"))
        else:
            await ctx.send(view=ec.error_view(f"Failed to send command: `{message}`"))

    async def fetch_server_info(self) -> dict | None:
        if not PRC_SERVER_KEY:
            return None
        url = f"{PRC_BASE}/server"
        headers = {"Server-Key": PRC_SERVER_KEY, "Accept": "*/*"}
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(url, headers=headers) as resp:
                    if resp.status == 200:
                        return await resp.json()
            except Exception as e:
                log.error(f"[ERLC Fetch Info] {e}")
        return None

    async def fetch_players(self) -> list:
        if not PRC_SERVER_KEY:
            return []
        url = f"{PRC_BASE}/server/players"
        headers = {"Server-Key": PRC_SERVER_KEY, "Accept": "*/*"}
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(url, headers=headers) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return data if isinstance(data, list) else data.get("Players", [])
            except Exception as e:
                log.error(f"[ERLC Fetch Players] {e}")
        return []

    @erlc.command(name="players", description="Get current players")
    async def erlc_players(self, interaction: discord.Interaction):
        await interaction.response.defer()

        server_info = await self.fetch_server_info()
        players = await self.fetch_players()

        server_name = server_info.get("Name", "Los Angeles City Roleplay") if server_info else "Los Angeles City Roleplay"
        max_players = server_info.get("MaxPlayers", 40) if server_info else 40
        current_players = len(players)

        if not players:
            return await interaction.followup.send(
                view=ec.error_view("There are no players in-game."))

        player_lines = []
        for p in players:
            player_str = p.get("Player", "")
            username = player_str.split(":")[0] if ":" in player_str else player_str
            team = p.get("Team", "Civilian")
            player_lines.append(f"{ec.E.MEMBER} `{username}` — {team}")

        body = "\n".join(player_lines)
        if len(body) > 3800:
            body = body[:3800] + "\n-# …and more"

        await interaction.followup.send(view=ec.panel(
            title=f"{ec.E.MEMBER} **Server Players** ({current_players}/{max_players})",
            body=body,
            foot=ec.footer(server_name),
            accent=0xEBBD34,
        ))

    @erlc.command(name="staff", description="Get current staff in-game")
    async def erlc_staff(self, interaction: discord.Interaction):
        await interaction.response.defer()

        server_info = await self.fetch_server_info()
        players = await self.fetch_players()

        server_name = server_info.get("Name", "Los Angeles City Roleplay") if server_info else "Los Angeles City Roleplay"

        staff = []
        for p in players:
            if p.get("Permission", "Normal") != "Normal":
                player_str = p.get("Player", "")
                username = player_str.split(":")[0] if ":" in player_str else player_str
                permission = p.get("Permission", "Staff")
                staff.append(f"{ec.E.SHIFT} `{username}` — {permission}")

        if not staff:
            return await interaction.followup.send(
                view=ec.error_view("There are no staff members in-game."))

        await interaction.followup.send(view=ec.panel(
            title=f"{ec.E.SHIFT} **Server Staff** ({len(staff)})",
            body="\n".join(staff),
            foot=ec.footer(server_name),
            accent=0xEBBD34,
        ))

    @erlc.command(name="tempban", description="Temporarily ban a player in-game (auto-unban on expiry).")
    @app_commands.describe(
        roblox_username="Roblox username to tempban",
        duration="Duration (e.g. 30m, 1h, 2h)",
        reason="Reason for the tempban",
    )
    async def erlc_tempban(self, interaction: discord.Interaction, roblox_username: str,
                           duration: str, reason: str):
        if not await ec.check_tier(interaction, "erlc_staff"):
            return
        member = interaction.guild.get_member(interaction.user.id)

        minutes = ec.parse_duration(duration)
        if not minutes:
            return await interaction.response.send_message(
                view=ec.error_view("Invalid duration. Use formats like `30m`, `1h`, `2h30m`."),
                ephemeral=True)
        if ec.highest_tier(member) == "erlc_staff" and minutes > ec.PUNISHMENTS["tempban_mod_max_minutes"]:
            return await interaction.response.send_message(
                view=ec.error_view(
                    f"ERLC Staff may not tempban for longer than "
                    f"**{ec.PUNISHMENTS['tempban_mod_max_minutes']} minutes**."),
                ephemeral=True)

        await interaction.response.defer(ephemeral=True)
        rbx = await ec.resolve_roblox(roblox_username)
        if not rbx:
            return await interaction.followup.send(
                view=ec.error_view(f"Couldn't find a Roblox user named `{roblox_username}`."),
                ephemeral=True)

        result = await ec.execute_punishment(
            self.bot,
            ptype="Tempban",
            roblox_username=rbx["name"],
            roblox_id=rbx["id"],
            reason=reason,
            duration_minutes=minutes,
            moderator_discord_id=member.id,
            moderator_roblox_username=ec.roblox_name_of(member),
            moderator_display=member.mention,
        )
        msg = f"Tempban logged — **Case #{result['case_id']}** (`{rbx['name']}` for {ec.fmt_minutes(minutes)})."
        if not result["ingame_ok"]:
            msg += f"\n{ec.E.WARNING} In-game action failed: {result['ingame_msg']}"
        await interaction.followup.send(view=ec.success_view(msg), ephemeral=True)

    @commands.command(name="getpos", aliases=["pos"], description="Get the exact X and Z coordinates of a player in-game")
    async def erlc_getpos(self, ctx: commands.Context, *, player_name: str):
        if not PRC_SERVER_KEY:
            return await ctx.send(view=ec.error_view("Server Key is not configured."))

        url = "https://api.erlc.gg/v2/server?Players=true"
        headers = {"Server-Key": PRC_SERVER_KEY, "Accept": "application/json"}

        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(url, headers=headers) as resp:
                    if resp.status != 200:
                        return await ctx.send(view=ec.error_view(f"Failed to fetch data. Status: {resp.status}"))

                    data = await resp.json()
                    players = data.get("Players", [])

                    for p in players:
                        player_str = p.get("Player", "")
                        username = player_str.split(":")[0] if ":" in player_str else player_str

                        if username.lower() == player_name.lower():
                            location = p.get("Location", {})
                            x = location.get("LocationX")
                            z = location.get("LocationZ")
                            street = location.get("StreetName", "Unknown")
                            postal = location.get("PostalCode", "Unknown")

                            if x is None or z is None:
                                return await ctx.send(view=ec.error_view(f"Could not find location data for `{username}`."))

                            await ctx.send(view=ec.panel(
                                title=f"{ec.E.SEARCH} **Location — `{username}`**",
                                body=(
                                    f"{ec.E.STATS} **X Coordinate:** `{x}`\n"
                                    f"{ec.E.STATS} **Z Coordinate:** `{z}`\n"
                                    f"{ec.E.MEMBER} **Street:** {street}\n"
                                    f"{ec.E.MEMBER} **Postal:** {postal}"
                                ),
                                foot=ec.footer(),
                                accent=ec.COLOR_INFO,
                            ))
                            return

                    return await ctx.send(view=ec.error_view(f"Could not find a player named `{player_name}` in the server."))

            except Exception as e:
                log.error(f"[ERLC GetPos] {e}")
                return await ctx.send(view=ec.error_view("An error occurred while fetching position."))

async def setup(bot: commands.Bot):
    await bot.add_cog(ERLCCommands(bot))
