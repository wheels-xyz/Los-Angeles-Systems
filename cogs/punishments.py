"""
cogs/punishments.py — ERLC in-game (Roblox) moderation, Components V2 only.

Commands
--------
/punishments create <player> <type> <reason> [duration]   Issue & log a punishment
/punishments view <roblox_username>                        Paginated history + void (admin)
/search <roblox_username>                                  Active punishments summary (staff)
/bolo create <roblox_username> <description>               File a BOLO (staff)
/bolo pending                                              Manage active BOLOs (admin)

Background tasks
----------------
* :log parser  — polls the PRC command-logs API and runs in-game `:log` commands.
* tempban expiry — auto-unbans players whose tempban has elapsed.
"""

from __future__ import annotations

import time
import logging

import discord
from discord import app_commands, ui
from discord.ext import commands, tasks

import erlc_common as ec
from erlc_common import E, db

log = logging.getLogger("punishments")

_TYPE_CANON = {"warn": "Warn", "kick": "Kick", "ban": "Ban", "tempban": "Tempban"}

def _emoji(raw: str) -> discord.PartialEmoji:
    return discord.PartialEmoji.from_str(raw)

class _VoidButton(ui.Button):
    def __init__(self, case_id: int):
        super().__init__(label=f"Void #{case_id}", style=discord.ButtonStyle.danger,
                         emoji=_emoji(E.VOID))
        self.case_id = case_id

    async def callback(self, interaction: discord.Interaction):
        await self.view.void_case(interaction, self.case_id)

class _PageNav(ui.ActionRow):
    @ui.button(label="Previous", style=discord.ButtonStyle.secondary)
    async def prev(self, interaction: discord.Interaction, button: ui.Button):
        self.view.page = max(0, self.view.page - 1)
        await interaction.response.edit_message(view=self.view.rebuild())

    @ui.button(label="Next", style=discord.ButtonStyle.secondary)
    async def nxt(self, interaction: discord.Interaction, button: ui.Button):
        self.view.page = min(self.view.max_page, self.view.page + 1)
        await interaction.response.edit_message(view=self.view.rebuild())

class PunishmentsView(ui.LayoutView):
    PER_PAGE = 5

    def __init__(self, invoker_id: int, roblox_username: str, items: list[dict]):
        super().__init__(timeout=300)
        self.invoker_id = invoker_id
        self.roblox_username = roblox_username
        self.items = items
        self.page = 0
        self._recalc()
        self._render()

    def _recalc(self):
        self.max_page = max(0, (len(self.items) - 1) // self.PER_PAGE)
        self.page = min(self.page, self.max_page)

    def rebuild(self) -> "PunishmentsView":
        for item in list(self.children):
            self.remove_item(item)
        self._recalc()
        self._render()
        return self

    def _render(self):
        start = self.page * self.PER_PAGE
        chunk = self.items[start:start + self.PER_PAGE]
        if not chunk:
            body = f"{E.SEARCH} No punishments on record for `{self.roblox_username}`."
        else:
            blocks = []
            for p in chunk:
                meta = ec.PUNISH_META.get(p["type"], {"emoji": E.PUNISH})
                voided = "  ~~(voided)~~" if p.get("voided") else ""
                dur = (f" · {ec.fmt_minutes(p['duration_minutes'])}"
                       if p.get("type") == "Tempban" and p.get("duration_minutes") else "")
                mod = p.get("moderator_roblox_username") or (
                    f"<@{p['moderator_discord_id']}>" if p.get("moderator_discord_id") else "Unknown")
                blocks.append(
                    f"{meta['emoji']} **{p['type']} | Case #{p['case_id']}**{dur}{voided}\n"
                    f"{E.WARNING} **Reason:** {p.get('reason', 'N/A')}\n"
                    f"-# By {mod} • <t:{int(p.get('timestamp', 0))}:f>"
                )
            body = "\n\n".join(blocks)

        container = ui.Container(
            ui.TextDisplay(f"{E.SEARCH} **Punishment History — `{self.roblox_username}`**"),
            ui.Separator(),
            ui.TextDisplay(body),
            ui.Separator(spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(ec.footer(f"Page {self.page + 1}/{self.max_page + 1} • {len(self.items)} total")),
            accent_colour=ec.COLOR_INFO,
        )
        self.add_item(container)

        void_row = ui.ActionRow()
        added = False
        for p in chunk:
            if not p.get("voided"):
                void_row.add_item(_VoidButton(p["case_id"]))
                added = True
        if added:
            self.add_item(void_row)
        if self.max_page > 0:
            self.add_item(_PageNav())

    async def void_case(self, interaction: discord.Interaction, case_id: int):
        await db.punishments.update_one({"case_id": case_id}, {"$set": {"voided": True}})
        for p in self.items:
            if p["case_id"] == case_id:
                p["voided"] = True
        await interaction.response.edit_message(view=self.rebuild())

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.invoker_id:
            await interaction.response.send_message(
                view=ec.error_view("This isn't your view."), ephemeral=True)
            return False
        return True

class _BoloButton(ui.Button):
    def __init__(self, bolo_id, action: str, label: str, style: discord.ButtonStyle, emoji_raw: str):
        super().__init__(label=label, style=style, emoji=_emoji(emoji_raw))
        self.bolo_id = bolo_id
        self.action = action

    async def callback(self, interaction: discord.Interaction):
        await self.view.update_status(interaction, self.bolo_id, self.action)

class BoloPendingView(ui.LayoutView):
    PER_PAGE = 4

    def __init__(self, invoker_id: int, items: list[dict]):
        super().__init__(timeout=300)
        self.invoker_id = invoker_id
        self.items = items
        self.page = 0
        self._recalc()
        self._render()

    def _recalc(self):
        self.max_page = max(0, (len(self.items) - 1) // self.PER_PAGE)
        self.page = min(self.page, self.max_page)

    def rebuild(self) -> "BoloPendingView":
        for item in list(self.children):
            self.remove_item(item)
        self._recalc()
        self._render()
        return self

    def _render(self):
        start = self.page * self.PER_PAGE
        chunk = self.items[start:start + self.PER_PAGE]
        if not chunk:
            body = f"{E.BOLO} There are no active BOLOs."
        else:
            blocks = []
            for b in chunk:
                blocks.append(
                    f"{E.BOLO} **`{b['roblox_username']}`**\n"
                    f"{E.WARNING} {b.get('description', 'N/A')}\n"
                    f"-# Filed by <@{b['created_by_discord_id']}> • <t:{int(b.get('created_at', 0))}:f>"
                )
            body = "\n\n".join(blocks)

        container = ui.Container(
            ui.TextDisplay(f"{E.BOLO} **Pending BOLOs** ({len(self.items)})"),
            ui.Separator(),
            ui.TextDisplay(body),
            ui.Separator(spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(ec.footer(f"Page {self.page + 1}/{self.max_page + 1}")),
            accent_colour=ec.COLOR_BOLO,
        )
        self.add_item(container)

        for b in chunk:
            row = ui.ActionRow()
            row.add_item(_BoloButton(b["_id"], "completed", f"Complete ({b['roblox_username']})",
                                     discord.ButtonStyle.success, E.SUCCESS))
            row.add_item(_BoloButton(b["_id"], "cancelled", "Cancel",
                                     discord.ButtonStyle.danger, E.ERROR))
            self.add_item(row)
        if self.max_page > 0:
            self.add_item(_PageNav())

    async def update_status(self, interaction: discord.Interaction, bolo_id, status: str):
        await db.bolos.update_one({"_id": bolo_id}, {"$set": {"status": status}})
        self.items = [b for b in self.items if b["_id"] != bolo_id]
        await interaction.response.edit_message(view=self.rebuild())

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.invoker_id:
            await interaction.response.send_message(
                view=ec.error_view("This isn't your view."), ephemeral=True)
            return False
        return True

class Punishments(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    punishments_group = app_commands.Group(name="punishments", description="ERLC in-game moderation")
    bolo_group = app_commands.Group(name="bolo", description="Be On the Look Out alerts")

    @commands.Cog.listener()
    async def on_ready(self):
        if not self.log_poll_loop.is_running():
            self.log_poll_loop.start()
        if not self.tempban_expiry_loop.is_running():
            self.tempban_expiry_loop.start()
        log.info("[Punishments] cog ready")

    def cog_unload(self):
        self.log_poll_loop.cancel()
        self.tempban_expiry_loop.cancel()

    async def _player_autocomplete(self, interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        """Autocomplete: show all currently in-game players matching the typed text."""
        try:
            usernames = await ec.get_player_usernames()
        except Exception:
            usernames = []
        lower = current.lower()
        matches = [u for u in usernames if lower in u.lower()][:25]
        return [app_commands.Choice(name=u, value=u) for u in matches]

    @punishments_group.command(name="create", description="Issue and log an in-game punishment.")
    @app_commands.describe(
        player="Roblox username of the player",
        type="Punishment type",
        reason="Reason for the punishment",
        duration="Tempban duration (e.g. 30m, 1h, 2h) — required for Tempban",
    )
    @app_commands.autocomplete(player=_player_autocomplete)
    @app_commands.choices(type=[
        app_commands.Choice(name="Warn", value="Warn"),
        app_commands.Choice(name="Kick", value="Kick"),
        app_commands.Choice(name="Ban", value="Ban"),
        app_commands.Choice(name="Tempban", value="Tempban"),
    ])
    async def punishments_create(self, interaction: discord.Interaction, player: str,
                                 type: app_commands.Choice[str], reason: str,
                                 duration: str | None = None):
        if not await ec.check_tier(interaction, "erlc_staff"):
            return
        ptype = type.value
        member = interaction.guild.get_member(interaction.user.id)

        minutes = None
        if ptype == "Tempban":
            if not duration:
                return await interaction.response.send_message(
                    view=ec.error_view("Tempban requires a **duration** (e.g. `30m`, `1h`, `2h`)."),
                    ephemeral=True)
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

        rbx = await ec.resolve_roblox(player)
        if not rbx:
            return await interaction.followup.send(
                view=ec.error_view(f"Couldn't find a Roblox user named `{player}`."), ephemeral=True)

        result = await ec.execute_punishment(
            self.bot,
            ptype=ptype,
            roblox_username=rbx["name"],
            roblox_id=rbx["id"],
            reason=reason,
            duration_minutes=minutes,
            moderator_discord_id=member.id,
            moderator_roblox_username=ec.roblox_name_of(member),
            moderator_display=member.mention,
        )

        msg = f"Punishment logged — **Case #{result['case_id']}** ({ptype} for `{rbx['name']}`)."
        if ec.PUNISH_META[ptype]["ingame"] and not result["ingame_ok"]:
            msg += f"\n{E.WARNING} In-game action failed: {result['ingame_msg']}"
        await interaction.followup.send(view=ec.success_view(msg), ephemeral=True)

    @punishments_group.command(name="view", description="View all punishments for a player (Admin only).")
    @app_commands.describe(roblox_username="Roblox username to look up")
    async def punishments_view(self, interaction: discord.Interaction, roblox_username: str):
        if not await ec.check_tier(interaction, "erlc_admin"):
            return
        await interaction.response.defer(ephemeral=True)
        items = await db.punishments.find(
            {"roblox_username": {"$regex": f"^{_escape(roblox_username)}$", "$options": "i"}}
        ).sort("case_id", -1).to_list(length=500)
        view = PunishmentsView(interaction.user.id, roblox_username, items)
        await interaction.followup.send(view=view, ephemeral=True)

    @app_commands.command(name="search", description="Search a player's active punishments.")
    @app_commands.describe(roblox_username="Roblox username to search")
    async def search(self, interaction: discord.Interaction, roblox_username: str):
        if not await ec.check_tier(interaction, "erlc_staff"):
            return
        await interaction.response.defer(ephemeral=True)
        items = await db.punishments.find({
            "roblox_username": {"$regex": f"^{_escape(roblox_username)}$", "$options": "i"},
            "voided": {"$ne": True},
        }).sort("case_id", -1).to_list(length=500)

        if not items:
            return await interaction.followup.send(
                view=ec.panel(
                    title=f"{E.SEARCH} **Search — `{roblox_username}`**",
                    body=f"{E.SUCCESS} No active punishments found.",
                    foot=ec.footer(), accent=ec.COLOR_SUCCESS),
                ephemeral=True)

        counts = {}
        for p in items:
            counts[p["type"]] = counts.get(p["type"], 0) + 1
        count_line = " • ".join(
            f"{ec.PUNISH_META.get(t, {'emoji': E.PUNISH})['emoji']} {t}: **{c}**"
            for t, c in counts.items())

        blocks = []
        for p in items[:15]:
            meta = ec.PUNISH_META.get(p["type"], {"emoji": E.PUNISH})
            mod = p.get("moderator_roblox_username") or "Unknown"
            blocks.append(
                f"{meta['emoji']} **{p['type']} | Case #{p['case_id']}** — {p.get('reason', 'N/A')}\n"
                f"-# By {mod} • <t:{int(p.get('timestamp', 0))}:f>")
        body = count_line + "\n\n" + "\n\n".join(blocks)
        if len(items) > 15:
            body += f"\n-# …and {len(items) - 15} more"

        await interaction.followup.send(view=ec.panel(
            title=f"{E.SEARCH} **Search — `{roblox_username}`** ({len(items)} active)",
            body=body, foot=ec.footer(), accent=ec.COLOR_WARN), ephemeral=True)

    @bolo_group.command(name="create", description="File a BOLO for a player.")
    @app_commands.describe(roblox_username="Roblox username", description="What to look out for")
    async def bolo_create(self, interaction: discord.Interaction, roblox_username: str, description: str):
        if not await ec.check_tier(interaction, "erlc_staff"):
            return
        await interaction.response.defer(ephemeral=True)

        now = int(time.time())
        await db.bolos.insert_one({
            "roblox_username": roblox_username,
            "description": description,
            "created_by_discord_id": str(interaction.user.id),
            "created_at": now,
            "status": "active",
        })

        rbx = await ec.resolve_roblox(roblox_username)
        profile = (f"[`{roblox_username}`](https://www.roblox.com/users/{rbx['id']}/profile)"
                   if rbx else f"`{roblox_username}`")
        prior = await db.punishments.count_documents({
            "roblox_username": {"$regex": f"^{_escape(roblox_username)}$", "$options": "i"},
            "voided": {"$ne": True},
        })
        active_bolos = await db.bolos.count_documents(
            {"roblox_username": {"$regex": f"^{_escape(roblox_username)}$", "$options": "i"},
             "status": "active"})

        mention_roles = await db.get_bolo_mention_roles()
        mention_line = (" ".join(f"<@&{rid}>" for rid in mention_roles) + "\n") if mention_roles else ""

        await ec.send_channel(self.bot, ec.CHANNELS["bolo_logs"], ec.panel(
            title=f"{mention_line}{E.BOLO} **BOLO — `{roblox_username}`**",
            body=(
                f"{E.MEMBER} **Player:** {profile}\n"
                f"{E.SHIFT} **Roblox ID:** `{rbx['id'] if rbx else 'Unknown'}`\n"
                f"{E.WARNING} **Description:** {description}\n"
                f"{E.MEMBER} **Filed By:** {interaction.user.mention}\n"
                f"{E.HISTORY} **Prior Records:** {prior}  •  **Active BOLOs:** {active_bolos}\n"
                f"{E.CALENDAR} **Filed:** <t:{now}:F>"
            ),
            foot=ec.footer(),
            accent=ec.COLOR_BOLO,
        ), mention_roles=mention_roles or None)

        await interaction.followup.send(
            view=ec.success_view(f"BOLO filed for `{roblox_username}`."), ephemeral=True)

    @bolo_group.command(name="pending", description="Manage active BOLOs (Admin only).")
    async def bolo_pending(self, interaction: discord.Interaction):
        if not await ec.check_tier(interaction, "erlc_admin"):
            return
        await interaction.response.defer(ephemeral=True)
        items = await db.bolos.find({"status": "active"}).sort("created_at", -1).to_list(length=200)
        view = BoloPendingView(interaction.user.id, items)
        await interaction.followup.send(view=view, ephemeral=True)

    @tasks.loop(seconds=60)
    async def log_poll_loop(self):
        cursor_doc = await db.get_config("log_cursor")
        last_ts = int(cursor_doc.get("ts", 0)) if cursor_doc else 0

        logs = await ec.get_command_logs()
        if not logs:
            return

        if not last_ts:
            newest = max((int(l.get("Timestamp", 0)) for l in logs), default=int(time.time()))
            await db.set_config("log_cursor", {"ts": newest})
            return

        new_logs = [l for l in logs if int(l.get("Timestamp", 0)) > last_ts]
        new_logs.sort(key=lambda l: int(l.get("Timestamp", 0)))

        max_ts = last_ts
        players = None
        for entry in new_logs:
            max_ts = max(max_ts, int(entry.get("Timestamp", 0)))
            command = str(entry.get("Command", "")).strip()
            if not command.lower().startswith(":log "):
                continue
            staff_username = ec.player_username(entry)
            if staff_username == "Remote Server":
                continue
            if players is None:
                players = await ec.get_players()
            try:
                await self._process_log(staff_username, command, players)
            except Exception as exc:
                log.warning("[Punishments] :log processing error: %s", exc)

        if max_ts > last_ts:
            await db.set_config("log_cursor", {"ts": max_ts})

    async def _process_log(self, staff_username: str, command: str, players: list[dict]):
        tokens = command.split()
        if len(tokens) >= 2 and tokens[1].lower() == "shift":
            action = tokens[2].lower() if len(tokens) >= 3 else ""
            return await self._process_log_shift(staff_username, action)

        parts = command.split(maxsplit=3)
        if len(parts) < 4:
            await ec.pm_player(staff_username, "Usage: :log [player] [warn/kick/ban/tempban] [reason]")
            return
        _, partial, raw_type, reason = parts

        usernames = [ec.player_username(p) for p in players]
        matches = [u for u in usernames if partial.lower() in u.lower()]
        if not matches:
            await ec.pm_player(staff_username, f"No player found matching '{partial}'.")
            return
        if len(matches) > 1:
            await ec.pm_player(
                staff_username, f"Ambiguous — matched: {', '.join(matches)}. Be more specific.")
            return
        target_username = matches[0]

        ptype = _TYPE_CANON.get(raw_type.lower())
        if not ptype:
            await ec.pm_player(staff_username, f"Unknown type '{raw_type}'. Use warn/kick/ban/tempban.")
            return

        guild = self.bot.get_guild(ec.MAIN_GUILD_ID)
        member = ec.find_member_by_roblox(guild, staff_username) if guild else None
        if not member or not ec.member_has_tier(member, "erlc_staff"):
            await ec.pm_player(staff_username, "You don't have permission to log punishments.")
            return

        minutes = ec.PUNISHMENTS["tempban_mod_max_minutes"] if ptype == "Tempban" else None
        rbx = await ec.resolve_roblox(target_username)

        result = await ec.execute_punishment(
            self.bot,
            ptype=ptype,
            roblox_username=(rbx["name"] if rbx else target_username),
            roblox_id=(rbx["id"] if rbx else None),
            reason=reason,
            duration_minutes=minutes,
            moderator_discord_id=member.id,
            moderator_roblox_username=staff_username,
            moderator_display=member.mention,
        )
        note = f" (Duration: {ec.fmt_minutes(minutes)})" if minutes else ""
        await ec.pm_player(
            staff_username, f"Logged {ptype} on {target_username} — Case #{result['case_id']}{note}")

    async def _process_log_shift(self, staff_username: str, action: str):
        """Handle in-game ``:log shift start`` / ``:log shift end``."""
        guild = self.bot.get_guild(ec.MAIN_GUILD_ID)
        member = ec.find_member_by_roblox(guild, staff_username) if guild else None
        if not member or not ec.member_has_tier(member, "erlc_staff"):
            await ec.pm_player(staff_username, "🔴 You don't have permission to manage shifts.")
            return

        shifts_cog = self.bot.get_cog("Shifts")
        if not shifts_cog:
            await ec.pm_player(staff_username, "🔴 The shift system is currently unavailable.")
            return

        if action in ("start", "on", "in"):
            ok, reason = await shifts_cog.clock_in_member(member, "Normal Shift", bypass_gamelock=True)
            if ok:
                await ec.pm_player(staff_username, "🟢 Shift started — you are now on duty.")
            else:
                clean = reason.replace("**", "").replace("`", "")
                await ec.pm_player(staff_username, f"🔴 {clean}")
        elif action in ("end", "off", "out", "stop"):
            ok, total = await shifts_cog.clock_out_member(member)
            if ok:
                await ec.pm_player(staff_username, f"🔴 Shift ended — duration {ec.fmt_duration(total)}.")
            else:
                await ec.pm_player(staff_username, "🔴 You are not currently on duty.")
        else:
            await ec.pm_player(staff_username, "Usage: :log shift start  |  :log shift end")

    @log_poll_loop.before_loop
    async def _before_log(self):
        await self.bot.wait_until_ready()

    @tasks.loop(seconds=60)
    async def tempban_expiry_loop(self):
        now = int(time.time())
        expired = await db.punishments.find({
            "type": "Tempban",
            "voided": {"$ne": True},
            "unbanned": {"$ne": True},
            "end_unix": {"$lte": now},
        }).to_list(length=200)

        for p in expired:
            ok, msg = await ec.send_command(f":unban {p['roblox_username']}")
            await db.punishments.update_one({"_id": p["_id"]}, {"$set": {"unbanned": True}})
            await ec.send_channel(self.bot, ec.CHANNELS["erlc_kickban_logs"], ec.panel(
                title=f"{E.SUCCESS} **Tempban Expired — Case #{p['case_id']}**",
                body=(
                    f"{E.MEMBER} **Player:** `{p['roblox_username']}`\n"
                    f"{E.ACTIVE} **Auto-unban:** {(E.SUCCESS + ' Executed') if ok else (E.ERROR + ' Failed')}"
                    + (f"\n-# {msg}" if not ok else "")
                ),
                foot=ec.footer(f"Case #{p['case_id']}"),
                accent=ec.COLOR_SUCCESS if ok else ec.COLOR_ERROR,
            ))

    @tempban_expiry_loop.before_loop
    async def _before_tempban(self):
        await self.bot.wait_until_ready()

def _escape(text: str) -> str:
    """Escape regex metacharacters for an exact, case-insensitive match."""
    import re
    return re.escape(text)

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Punishments(bot))
