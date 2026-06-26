"""
cogs/shifts.py — ERLC shift logging (Ducky-style), Components V2 only.

Commands
--------
/shift manage              Interactive shift panel for yourself (clock in/out, break)
/shift admin <member>      Manage another member's shift (manager only, bypasses GameLock)
/shift active              List everyone currently on duty
/shift time [member]       Hours this wave / all time + last 5 shifts
/shift history [member]    Paginated shift history
/shift leaderboard         Top 10 on-duty staff this wave

Background tasks
----------------
* Auto clock-out — every 60s, clocks out staff who left the in-game server.
* Wave rotation — resets the leaderboard every Sunday 12:00 ET.
"""

from __future__ import annotations

import time
import logging

import discord
from discord import app_commands, ui
from discord.ext import commands, tasks

import erlc_common as ec
from erlc_common import E, db

log = logging.getLogger("shifts")

STATE_LABEL = {"off": "Off Duty", "on": "On Duty", "break": "On Break"}
STATE_COLOR = {"off": ec.COLOR_INFO, "on": ec.COLOR_CLOCK_IN, "break": ec.COLOR_AUTO_OUT}

def _emoji(raw: str) -> discord.PartialEmoji:
    return discord.PartialEmoji.from_str(raw)

class _OffDutyRow(ui.ActionRow):
    @ui.button(label="Clock In", style=discord.ButtonStyle.success, emoji=_emoji(E.CLOCK_IN))
    async def clock_in(self, interaction: discord.Interaction, button: ui.Button):
        await self.view.cog.show_type_select(interaction, self.view)

class _OnDutyRow(ui.ActionRow):
    @ui.button(label="Clock Out", style=discord.ButtonStyle.danger, emoji=_emoji(E.CLOCK_OUT))
    async def clock_out(self, interaction: discord.Interaction, button: ui.Button):
        await self.view.cog.do_clock_out(interaction, self.view)

    @ui.button(label="Break", style=discord.ButtonStyle.secondary, emoji=_emoji(E.PAUSE))
    async def take_break(self, interaction: discord.Interaction, button: ui.Button):
        await self.view.cog.do_break(interaction, self.view)

class _BreakRow(ui.ActionRow):
    @ui.button(label="Clock Out", style=discord.ButtonStyle.danger, emoji=_emoji(E.CLOCK_OUT))
    async def clock_out(self, interaction: discord.Interaction, button: ui.Button):
        await self.view.cog.do_clock_out(interaction, self.view)

    @ui.button(label="Resume", style=discord.ButtonStyle.success, emoji=_emoji(E.RESUME))
    async def resume(self, interaction: discord.Interaction, button: ui.Button):
        await self.view.cog.do_resume(interaction, self.view)

class _TypeSelectRow(ui.ActionRow):
    @ui.select(
        placeholder="Select a shift type to clock in...",
        options=[
            discord.SelectOption(label=t, value=t) for t in ec.SHIFTS["types"]
        ],
    )
    async def pick(self, interaction: discord.Interaction, select: ui.Select):
        await self.view.cog.do_clock_in(interaction, self.view, select.values[0])

class ShiftManageView(ui.LayoutView):
    def __init__(self, cog: "Shifts", target: discord.Member, invoker_id: int,
                 bypass_gamelock: bool, state: str, shift_doc: dict | None,
                 show_select: bool = False, this_wave: int = 0, all_time: int = 0,
                 shift_count: int = 0):
        super().__init__(timeout=300)
        self.cog = cog
        self.target = target
        self.invoker_id = invoker_id
        self.bypass = bypass_gamelock
        self.state = state
        self.shift_doc = shift_doc

        now = int(time.time())
        lines = [
            f"{E.MEMBER} **Staff:** {target.mention}",
            f"{E.ACTIVE} **Status:** {STATE_LABEL[state]}",
        ]
        if state in ("on", "break") and shift_doc:
            elapsed = cog.elapsed_seconds(shift_doc)
            lines.append(f"{E.SHIFT} **Type:** {shift_doc.get('shift_type', 'Unknown')}")
            lines.append(f"{E.CLOCK_IN} **Started:** <t:{int(shift_doc['start_time'])}:R>")
            lines.append(f"{E.STATS} **Elapsed:** {ec.fmt_duration(elapsed)}")
            brk = int(shift_doc.get("break_seconds", 0))
            if state == "break" and shift_doc.get("break_start"):
                brk += now - int(shift_doc["break_start"])
                lines.append(f"{E.PAUSE} **On break since:** <t:{int(shift_doc['break_start'])}:R>")
            if brk:
                lines.append(f"{E.PAUSE} **Break Time:** {ec.fmt_duration(brk)}")
        lines.append(f"{E.CALENDAR} **This Wave:** {ec.fmt_hours(this_wave)}")
        lines.append(f"{E.STATS} **All Time:** {ec.fmt_hours(all_time)}  •  {shift_count} shifts")

        body = "Select the type of shift you want to start below." if show_select else "\n".join(lines)

        container = ui.Container(
            ui.Section(
                ui.TextDisplay(f"{E.SHIFT} **Shift Management**"),
                accessory=ui.Thumbnail(target.display_avatar.url),
            ),
            ui.Separator(),
            ui.TextDisplay(body if not show_select else "\n".join(lines) + "\n\n" + body),
            ui.Separator(spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(ec.footer()),
            accent_colour=STATE_COLOR[state],
        )
        self.add_item(container)

        if show_select:
            self.add_item(_TypeSelectRow())
        elif state == "off":
            self.add_item(_OffDutyRow())
        elif state == "on":
            self.add_item(_OnDutyRow())
        elif state == "break":
            self.add_item(_BreakRow())

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.invoker_id:
            await interaction.response.send_message(
                view=ec.error_view("This shift panel doesn't belong to you."), ephemeral=True
            )
            return False
        return True

class _HistoryNav(ui.ActionRow):
    @ui.button(label="Previous", style=discord.ButtonStyle.secondary)
    async def prev(self, interaction: discord.Interaction, button: ui.Button):
        self.view.page = max(0, self.view.page - 1)
        await interaction.response.edit_message(view=self.view.rebuild())

    @ui.button(label="Next", style=discord.ButtonStyle.secondary)
    async def nxt(self, interaction: discord.Interaction, button: ui.Button):
        self.view.page = min(self.view.max_page, self.view.page + 1)
        await interaction.response.edit_message(view=self.view.rebuild())

class HistoryView(ui.LayoutView):
    PER_PAGE = 5

    def __init__(self, invoker_id: int, target: discord.Member, shifts: list[dict]):
        super().__init__(timeout=300)
        self.invoker_id = invoker_id
        self.target = target
        self.shifts = shifts
        self.page = 0
        self.max_page = max(0, (len(shifts) - 1) // self.PER_PAGE)
        self._render()

    def rebuild(self) -> "HistoryView":
        for item in list(self.children):
            self.remove_item(item)
        self._render()
        return self

    def _render(self):
        start = self.page * self.PER_PAGE
        chunk = self.shifts[start:start + self.PER_PAGE]
        if not chunk:
            body = f"{E.HISTORY} No shifts on record."
        else:
            blocks = []
            for s in chunk:
                dur = ec.fmt_duration(s.get("total_seconds"))
                start_ts = int(s.get("start_time", 0))
                end_ts = s.get("end_time")
                ended = f"<t:{int(end_ts)}:f>" if end_ts else "*ongoing*"
                auto = " · auto clock-out" if s.get("auto_clocked_out") else ""
                blocks.append(
                    f"{E.SHIFT} **{s.get('shift_type', 'Shift')}** — {dur}{auto}\n"
                    f"-# Started <t:{start_ts}:f> • Ended {ended}"
                )
            body = "\n\n".join(blocks)

        container = ui.Container(
            ui.Section(
                ui.TextDisplay(f"{E.HISTORY} **Shift History — {self.target.display_name}**"),
                accessory=ui.Thumbnail(self.target.display_avatar.url),
            ),
            ui.Separator(),
            ui.TextDisplay(body),
            ui.Separator(spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(ec.footer(f"Page {self.page + 1}/{self.max_page + 1}")),
            accent_colour=ec.COLOR_INFO,
        )
        self.add_item(container)
        if self.max_page > 0:
            self.add_item(_HistoryNav())

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.invoker_id:
            await interaction.response.send_message(
                view=ec.error_view("This isn't your history view."), ephemeral=True
            )
            return False
        return True

class _WaveNav(ui.ActionRow):
    @ui.button(label="Previous", style=discord.ButtonStyle.secondary)
    async def prev(self, interaction: discord.Interaction, button: ui.Button):
        self.view.page = max(0, self.view.page - 1)
        await interaction.response.edit_message(view=self.view.rebuild())

    @ui.button(label="Next", style=discord.ButtonStyle.secondary)
    async def nxt(self, interaction: discord.Interaction, button: ui.Button):
        self.view.page = min(self.view.max_page, self.view.page + 1)
        await interaction.response.edit_message(view=self.view.rebuild())

class WaveView(ui.LayoutView):
    PER_PAGE = 8

    def __init__(self, invoker_id: int, waves: list[dict], stats: dict):
        super().__init__(timeout=300)
        self.invoker_id = invoker_id
        self.waves = waves
        self.stats = stats
        self.total = len(waves)
        self.page = 0
        self.max_page = max(0, (len(waves) - 1) // self.PER_PAGE)
        self._render()

    def rebuild(self) -> "WaveView":
        for item in list(self.children):
            self.remove_item(item)
        self.max_page = max(0, (len(self.waves) - 1) // self.PER_PAGE)
        self.page = min(self.page, self.max_page)
        self._render()
        return self

    def _render(self):
        start = self.page * self.PER_PAGE
        chunk = self.waves[start:start + self.PER_PAGE]
        if not chunk:
            body = f"{E.CALENDAR} No waves recorded yet."
        else:
            lines = []
            for idx, w in enumerate(chunk):
                number = self.total - (start + idx)
                total_sec, staff = self.stats.get(w["_id"], (0, 0))
                active = w.get("active")
                status = f"{E.ACTIVE} **Active**" if active else "**Closed**"
                start_ts = int(w["start_time"])
                end_ts = w.get("end_time")
                period = f"<t:{start_ts}:d> → " + (f"<t:{int(end_ts)}:d>" if end_ts else "now")
                icon = E.LEADERBOARD if active else E.HISTORY
                lines.append(
                    f"{icon} **Wave #{number}** — {status}\n"
                    f"-# {period} • {ec.fmt_hours(total_sec)} • {staff} staff"
                )
            body = "\n\n".join(lines)

        container = ui.Container(
            ui.TextDisplay(f"{E.CALENDAR} **Shift Waves** ({self.total})"),
            ui.Separator(),
            ui.TextDisplay(body),
            ui.Separator(spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(ec.footer(f"Page {self.page + 1}/{self.max_page + 1}")),
            accent_colour=ec.COLOR_INFO,
        )
        self.add_item(container)
        if self.max_page > 0:
            self.add_item(_WaveNav())

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.invoker_id:
            await interaction.response.send_message(
                view=ec.error_view("This isn't your view."), ephemeral=True)
            return False
        return True

class Shifts(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    shift_group = app_commands.Group(name="shift", description="ERLC shift management")
    wave_group = app_commands.Group(
        name="wave", description="Shift wave information", parent=shift_group
    )

    @commands.Cog.listener()
    async def on_ready(self):
        if not self.auto_clockout_loop.is_running():
            self.auto_clockout_loop.start()
        log.info("[Shifts] cog ready")

    def cog_unload(self):
        self.auto_clockout_loop.cancel()

    @staticmethod
    def _state_of(shift_doc: dict | None) -> str:
        if not shift_doc or not shift_doc.get("active"):
            return "off"
        return "break" if shift_doc.get("break_start") else "on"

    @staticmethod
    def elapsed_seconds(shift_doc: dict) -> int:
        now = int(time.time())
        elapsed = now - int(shift_doc["start_time"]) - int(shift_doc.get("break_seconds", 0))
        if shift_doc.get("break_start"):
            elapsed -= (now - int(shift_doc["break_start"]))
        return max(0, elapsed)

    async def _active_shift(self, discord_id: int) -> dict | None:
        return await db.shifts.find_one({"discord_id": str(discord_id), "active": True})

    async def _set_duty_roles(self, member: discord.Member, *, on_duty: bool, on_break: bool):
        """Sync the On-Duty / Break Discord roles to the member's shift state."""
        if not isinstance(member, discord.Member):
            return
        guild = member.guild
        on_role = guild.get_role(ec.ON_DUTY_ROLE_ID)
        brk_role = guild.get_role(ec.BREAK_ROLE_ID)
        try:
            if on_duty and not on_break:
                if on_role and on_role not in member.roles:
                    await member.add_roles(on_role, reason="Clocked in")
                if brk_role and brk_role in member.roles:
                    await member.remove_roles(brk_role, reason="Resumed shift")
            elif on_break:
                if brk_role and brk_role not in member.roles:
                    await member.add_roles(brk_role, reason="On break")
                if on_role and on_role in member.roles:
                    await member.remove_roles(on_role, reason="On break")
            else:
                to_remove = [r for r in (on_role, brk_role) if r and r in member.roles]
                if to_remove:
                    await member.remove_roles(*to_remove, reason="Clocked out")
        except discord.Forbidden:
            log.warning("[Shifts] missing permissions to manage duty roles for %s", member.id)
        except Exception as exc:
            log.warning("[Shifts] role sync error for %s: %s", member.id, exc)

    async def build_manage_view(self, target: discord.Member, invoker_id: int,
                                bypass: bool, show_select: bool = False) -> ShiftManageView:
        shift_doc = await self._active_shift(target.id)
        state = self._state_of(shift_doc)
        wave = await db.get_active_wave()
        completed = await db.shifts.find(
            {"discord_id": str(target.id), "active": False, "total_seconds": {"$ne": None}}
        ).to_list(length=2000)
        all_time = sum(int(s.get("total_seconds") or 0) for s in completed)
        this_wave = sum(int(s.get("total_seconds") or 0)
                        for s in completed if s.get("wave_id") == wave["_id"])
        return ShiftManageView(self, target, invoker_id, bypass, state, shift_doc,
                               show_select, this_wave, all_time, len(completed))

    async def show_type_select(self, interaction: discord.Interaction, view: ShiftManageView):
        new_view = await self.build_manage_view(view.target, view.invoker_id, view.bypass, show_select=True)
        await interaction.response.edit_message(view=new_view)

    async def clock_in_member(self, member: discord.Member, shift_type: str = "Normal Shift",
                              bypass_gamelock: bool = False) -> tuple[bool, str]:
        """
        Clock a member in. Returns (ok, reason). Shared by the /shift panel and
        the in-game ``:log shift start`` command.
        """
        if await self._active_shift(member.id):
            return False, "Already clocked in."
        if shift_type == "50/50 Shift" and not any(r.id == ec.FIFTY_FIFTY_ROLE_ID for r in member.roles):
            return False, "You need the **50/50** role to start a 50/50 Shift."

        roblox_name = ec.roblox_name_of(member)
        if ec.SHIFTS["gamelock"] and not bypass_gamelock:
            usernames = [u.lower() for u in await ec.get_player_usernames()]
            if not usernames:
                return False, "Couldn't reach the in-game server to verify GameLock. Try again shortly."
            if roblox_name.lower() not in usernames:
                return False, f"**GameLock Active** — you must be in-game (as `{roblox_name}`) to clock in."

        now = int(time.time())
        wave = await db.get_active_wave()
        await db.shifts.insert_one({
            "discord_id": str(member.id),
            "roblox_username": roblox_name,
            "shift_type": shift_type,
            "start_time": now,
            "end_time": None,
            "break_seconds": 0,
            "break_start": None,
            "total_seconds": None,
            "wave_id": wave["_id"],
            "auto_clocked_out": False,
            "active": True,
        })
        await self._set_duty_roles(member, on_duty=True, on_break=False)

        wave_no = await db.wave_number(wave)
        on_duty_now = await db.shifts.count_documents({"active": True})
        await ec.send_channel(self.bot, ec.CHANNELS["shift_logs"], ec.panel(
            title=f"{E.CLOCK_IN} **Shift Started**",
            body=(
                f"{E.MEMBER} **Staff:** {member.mention} (`{roblox_name}`)\n"
                f"{E.SHIFT} **Type:** {shift_type}\n"
                f"{E.CALENDAR} **Wave:** #{wave_no}\n"
                f"{E.CLOCK_IN} **Started:** <t:{now}:T> (<t:{now}:R>)\n"
                f"{E.ACTIVE} **On Duty Now:** {on_duty_now}"
            ),
            foot=ec.footer(),
            accent=ec.COLOR_CLOCK_IN,
            thumbnail=member.display_avatar.url,
        ))
        await ec.dm(member, ec.panel(
            title=f"{E.CLOCK_IN} **Shift Started**",
            body=f"{E.SHIFT} **Shift Type:** {shift_type}\n{E.CLOCK_IN} **Started At:** <t:{now}:T>",
            foot="-# Good luck on duty!",
            accent=ec.COLOR_CLOCK_IN,
            thumbnail=member.display_avatar.url,
        ))
        await ec.pm_player(roblox_name, "You have started your shift. Good luck on duty!")
        return True, ""

    async def do_clock_in(self, interaction: discord.Interaction, view: ShiftManageView, shift_type: str):
        await interaction.response.defer()
        ok, reason = await self.clock_in_member(view.target, shift_type, bypass_gamelock=view.bypass)
        refreshed = await self.build_manage_view(view.target, view.invoker_id, view.bypass)
        await interaction.edit_original_response(view=refreshed)
        if not ok:
            await interaction.followup.send(view=ec.error_view(reason), ephemeral=True)

    async def clock_out_member(self, member: discord.Member) -> tuple[bool, int | None]:
        """
        Clock a member out. Returns (ok, total_seconds). Shared by the /shift
        panel and the in-game ``:log shift end`` command.
        """
        shift_doc = await self._active_shift(member.id)
        if not shift_doc:
            return False, None

        now = int(time.time())
        break_seconds = int(shift_doc.get("break_seconds", 0))
        if shift_doc.get("break_start"):
            break_seconds += now - int(shift_doc["break_start"])
        total = max(0, now - int(shift_doc["start_time"]) - break_seconds)

        await db.shifts.update_one(
            {"_id": shift_doc["_id"]},
            {"$set": {"end_time": now, "total_seconds": total, "break_seconds": break_seconds,
                      "break_start": None, "active": False}},
        )
        await self._set_duty_roles(member, on_duty=False, on_break=False)

        roblox_name = shift_doc.get("roblox_username", ec.roblox_name_of(member))

        wave_doc = await db.waves.find_one({"_id": shift_doc.get("wave_id")})
        wave_no = await db.wave_number(wave_doc) if wave_doc else 0
        wave_shifts = await db.shifts.find({
            "discord_id": str(member.id), "active": False, "total_seconds": {"$ne": None},
            "wave_id": shift_doc.get("wave_id"),
        }).to_list(length=2000)
        wave_total = sum(int(s.get("total_seconds") or 0) for s in wave_shifts)

        log_lines = [
            f"{E.MEMBER} **Staff:** {member.mention} (`{roblox_name}`)",
            f"{E.SHIFT} **Type:** {shift_doc.get('shift_type')}",
            f"{E.STATS} **Duration:** {ec.fmt_duration(total)}",
        ]
        if break_seconds:
            log_lines.append(f"{E.PAUSE} **Break Time:** {ec.fmt_duration(break_seconds)}")
        log_lines.extend([
            f"{E.CLOCK_IN} **Started:** <t:{int(shift_doc['start_time'])}:f>",
            f"{E.CLOCK_OUT} **Ended:** <t:{now}:f>",
            f"{E.CALENDAR} **Wave #{wave_no} Total:** {ec.fmt_hours(wave_total)}",
        ])

        await ec.send_channel(self.bot, ec.CHANNELS["shift_logs"], ec.panel(
            title=f"{E.CLOCK_OUT} **Shift Ended**",
            body="\n".join(log_lines),
            foot=ec.footer(),
            accent=ec.COLOR_CLOCK_OUT,
            thumbnail=member.display_avatar.url,
        ))

        dm_lines = [
            f"{E.SHIFT} **Shift Type:** {shift_doc.get('shift_type')}",
            f"{E.STATS} **Duration:** {ec.fmt_duration(total)}",
        ]
        if break_seconds:
            dm_lines.append(f"{E.PAUSE} **Break Time:** {ec.fmt_duration(break_seconds)}")
        dm_lines.extend([
            f"{E.CLOCK_IN} **Started At:** <t:{int(shift_doc['start_time'])}:f>",
            f"{E.CLOCK_OUT} **Ended At:** <t:{now}:f>",
            f"{E.CALENDAR} **This Wave:** {ec.fmt_hours(wave_total)}",
        ])

        await ec.dm(member, ec.panel(
            title=f"{E.CLOCK_OUT} **Shift Ended**",
            body="\n".join(dm_lines),
            foot="-# Great work!",
            accent=ec.COLOR_CLOCK_OUT,
            thumbnail=member.display_avatar.url,
        ))
        return True, total

    async def do_clock_out(self, interaction: discord.Interaction, view: ShiftManageView):
        await interaction.response.defer()
        await self.clock_out_member(view.target)
        refreshed = await self.build_manage_view(view.target, view.invoker_id, view.bypass)
        await interaction.edit_original_response(view=refreshed)

    async def do_break(self, interaction: discord.Interaction, view: ShiftManageView):
        await interaction.response.defer()
        target = view.target
        shift_doc = await self._active_shift(target.id)
        if shift_doc and not shift_doc.get("break_start"):
            await db.shifts.update_one(
                {"_id": shift_doc["_id"]}, {"$set": {"break_start": int(time.time())}}
            )
            await self._set_duty_roles(target, on_duty=False, on_break=True)
        refreshed = await self.build_manage_view(target, view.invoker_id, view.bypass)
        await interaction.edit_original_response(view=refreshed)

    async def do_resume(self, interaction: discord.Interaction, view: ShiftManageView):
        await interaction.response.defer()
        target = view.target
        shift_doc = await self._active_shift(target.id)
        if shift_doc and shift_doc.get("break_start"):
            added = int(time.time()) - int(shift_doc["break_start"])
            await db.shifts.update_one(
                {"_id": shift_doc["_id"]},
                {"$inc": {"break_seconds": max(0, added)}, "$set": {"break_start": None}},
            )
            await self._set_duty_roles(target, on_duty=True, on_break=False)
        refreshed = await self.build_manage_view(target, view.invoker_id, view.bypass)
        await interaction.edit_original_response(view=refreshed)

    @shift_group.command(name="manage", description="Open your shift management panel.")
    async def shift_manage(self, interaction: discord.Interaction):
        if not await ec.check_tier(interaction, "erlc_staff"):
            return
        member = interaction.guild.get_member(interaction.user.id)
        view = await self.build_manage_view(member, interaction.user.id, bypass=False)
        await interaction.response.send_message(view=view, ephemeral=True)

    @shift_group.command(name="admin", description="Manage another member's shift (Manager only).")
    @app_commands.describe(member="The staff member whose shift you want to manage")
    async def shift_admin(self, interaction: discord.Interaction, member: discord.Member):
        if not await ec.check_tier(interaction, "erlc_manager"):
            return
        view = await self.build_manage_view(member, interaction.user.id, bypass=True)
        await interaction.response.send_message(view=view, ephemeral=True)

    @shift_group.command(name="active", description="List all on-duty staff.")
    async def shift_active(self, interaction: discord.Interaction):
        if not await ec.check_tier(interaction, "erlc_staff"):
            return
        await interaction.response.defer(ephemeral=True)

        cursor = db.shifts.find({"active": True})
        actives = await cursor.to_list(length=200)
        guild = interaction.guild

        rows = []
        for s in actives:
            member = guild.get_member(int(s["discord_id"]))
            name = (member.display_name if member else s.get("roblox_username", "Unknown"))
            elapsed = self.elapsed_seconds(s)
            on_break = " *(on break)*" if s.get("break_start") else ""
            rows.append((elapsed, f"{E.ACTIVE} **{name}** — {s.get('shift_type')} — {ec.fmt_hours(elapsed)}{on_break}"))

        rows.sort(key=lambda x: x[0], reverse=True)
        body = "\n".join(r[1] for r in rows[:25]) if rows else f"{E.ERROR} No staff are currently on duty."
        if len(rows) > 25:
            body += f"\n-# …and {len(rows) - 25} more"

        await interaction.followup.send(view=ec.panel(
            title=f"{E.ACTIVE} **On-Duty Staff** ({len(rows)})",
            body=body,
            foot=ec.footer(),
            accent=ec.COLOR_CLOCK_IN,
        ), ephemeral=True)

    @shift_group.command(name="time", description="View shift time totals for a member.")
    @app_commands.describe(member="Defaults to yourself")
    async def shift_time(self, interaction: discord.Interaction, member: discord.Member | None = None):
        if not await ec.check_tier(interaction, "erlc_staff"):
            return
        await interaction.response.defer(ephemeral=True)
        target = member or interaction.guild.get_member(interaction.user.id)

        wave = await db.get_active_wave()
        discord_id = str(target.id)

        all_shifts = await db.shifts.find(
            {"discord_id": discord_id, "active": False}
        ).sort("end_time", -1).to_list(length=1000)

        all_time = sum(int(s.get("total_seconds") or 0) for s in all_shifts)
        this_wave = sum(int(s.get("total_seconds") or 0) for s in all_shifts if s.get("wave_id") == wave["_id"])

        last5 = all_shifts[:5]
        if last5:
            lines = []
            for s in last5:
                lines.append(
                    f"{E.SHIFT} **{s.get('shift_type')}** — {ec.fmt_duration(s.get('total_seconds'))} "
                    f"-# (<t:{int(s.get('end_time', 0))}:d>)"
                )
            last_block = "\n".join(lines)
        else:
            last_block = "-# No completed shifts yet."

        active = await self._active_shift(target.id)
        ongoing = ""
        if active:
            ongoing = f"\n{E.ACTIVE} **Currently on duty:** {ec.fmt_duration(self.elapsed_seconds(active))}"

        await interaction.followup.send(view=ec.panel(
            title=f"{E.STATS} **Shift Time — {target.display_name}**",
            body=(
                f"{E.CALENDAR} **This Wave:** {ec.fmt_hours(this_wave)}\n"
                f"{E.STATS} **All Time:** {ec.fmt_hours(all_time)}{ongoing}"
            ),
            foot=ec.footer(),
            accent=ec.COLOR_INFO,
            thumbnail=target.display_avatar.url,
            extra_text=[f"{E.HISTORY} **Last 5 Shifts**\n{last_block}"],
        ), ephemeral=True)

    @shift_group.command(name="history", description="View a member's shift history.")
    @app_commands.describe(member="Defaults to yourself")
    async def shift_history(self, interaction: discord.Interaction, member: discord.Member | None = None):
        if not await ec.check_tier(interaction, "erlc_staff"):
            return
        await interaction.response.defer(ephemeral=True)
        target = member or interaction.guild.get_member(interaction.user.id)

        shifts = await db.shifts.find(
            {"discord_id": str(target.id), "active": False}
        ).sort("end_time", -1).to_list(length=500)

        view = HistoryView(interaction.user.id, target, shifts)
        await interaction.followup.send(view=view, ephemeral=True)

    @shift_group.command(name="leaderboard", description="Top 10 on-duty staff this wave.")
    async def shift_leaderboard(self, interaction: discord.Interaction):
        if not await ec.check_tier(interaction, "erlc_staff"):
            return
        await interaction.response.defer(ephemeral=True)

        wave = await db.get_active_wave()
        pipeline = [
            {"$match": {"wave_id": wave["_id"], "active": False, "total_seconds": {"$ne": None}}},
            {"$group": {"_id": "$discord_id", "total": {"$sum": "$total_seconds"}}},
            {"$sort": {"total": -1}},
            {"$limit": 10},
        ]
        results = await db.shifts.aggregate(pipeline).to_list(length=10)
        guild = interaction.guild

        if not results:
            body = f"{E.ERROR} No shift time logged this wave yet."
        else:
            lines = []
            for i, r in enumerate(results, start=1):
                member = guild.get_member(int(r["_id"]))
                name = member.display_name if member else r["_id"]
                medal = E.LEADERBOARD if i <= 3 else f"`#{i}`"
                lines.append(f"{medal} **#{i} {name}** — {ec.fmt_hours(r['total'])}")
            body = "\n".join(lines)

        wave_start = int(wave["start_time"])
        await interaction.followup.send(view=ec.panel(
            title=f"{E.LEADERBOARD} **Shift Leaderboard**",
            body=body,
            foot=ec.footer(f"Wave started <t:{wave_start}:d>"),
            accent=ec.COLOR_WARN,
        ), ephemeral=True)

    @wave_group.command(name="view", description="List all shift waves.")
    async def wave_view(self, interaction: discord.Interaction):
        if not await ec.check_tier(interaction, "erlc_staff"):
            return
        await interaction.response.defer(ephemeral=True)

        waves = await db.waves.find({}).sort("start_time", -1).to_list(length=500)
        agg = await db.shifts.aggregate([
            {"$match": {"active": False, "total_seconds": {"$ne": None}}},
            {"$group": {"_id": "$wave_id", "total": {"$sum": "$total_seconds"},
                        "staff": {"$addToSet": "$discord_id"}}},
        ]).to_list(length=2000)
        stats = {a["_id"]: (int(a["total"]), len(a["staff"])) for a in agg}

        view = WaveView(interaction.user.id, waves, stats)
        await interaction.followup.send(view=view, ephemeral=True)

    @tasks.loop(seconds=60)
    async def auto_clockout_loop(self):
        try:
            await db.rotate_wave_if_needed()
        except Exception as exc:
            log.warning("[Shifts] wave rotation error: %s", exc)

        try:
            actives = await db.shifts.find({"active": True}).to_list(length=500)
        except Exception as exc:
            log.warning("[Shifts] could not load active shifts: %s", exc)
            return
        if not actives:
            return

        usernames = [u.lower() for u in await ec.get_player_usernames()]
        if not usernames:
            return

        guild = self.bot.get_guild(ec.MAIN_GUILD_ID)
        now = int(time.time())

        for s in actives:
            member = guild.get_member(int(s["discord_id"])) if guild else None
            roblox_name = (ec.roblox_name_of(member) if member else s.get("roblox_username", "")) or ""
            if roblox_name.lower() in usernames:
                continue

            break_seconds = int(s.get("break_seconds", 0))
            if s.get("break_start"):
                break_seconds += now - int(s["break_start"])
            total = max(0, now - int(s["start_time"]) - break_seconds)

            await db.shifts.update_one(
                {"_id": s["_id"]},
                {"$set": {"end_time": now, "total_seconds": total, "break_seconds": break_seconds,
                          "break_start": None, "active": False, "auto_clocked_out": True}},
            )
            if member:
                await self._set_duty_roles(member, on_duty=False, on_break=False)

            mention = member.mention if member else f"`{roblox_name}`"

            log_lines = [
                f"{E.MEMBER} **Staff:** {mention} (`{roblox_name}`)",
                f"{E.SHIFT} **Type:** {s.get('shift_type')}",
                f"{E.STATS} **Duration:** {ec.fmt_duration(total)}",
            ]
            if break_seconds:
                log_lines.append(f"{E.PAUSE} **Break Time:** {ec.fmt_duration(break_seconds)}")
            log_lines.extend([
                f"{E.CLOCK_IN} **Started:** <t:{int(s['start_time'])}:f>",
                f"{E.CLOCK_OUT} **Ended:** <t:{now}:f>",
                "-# Left the in-game server.",
            ])

            await ec.send_channel(self.bot, ec.CHANNELS["shift_logs"], ec.panel(
                title=f"{E.AUTO_OUT} **Auto Clocked Out**",
                body="\n".join(log_lines),
                foot=ec.footer(),
                accent=ec.COLOR_AUTO_OUT,
                thumbnail=member.display_avatar.url if member else None,
            ))
            if member:
                dm_lines = [
                    "You left the in-game server and were automatically clocked out.",
                    "",
                    f"{E.STATS} **Duration:** {ec.fmt_duration(total)}",
                ]
                if break_seconds:
                    dm_lines.append(f"{E.PAUSE} **Break Time:** {ec.fmt_duration(break_seconds)}")
                dm_lines.extend([
                    f"{E.SHIFT} **Shift Type:** {s.get('shift_type')}",
                    f"{E.CLOCK_OUT} **Ended At:** <t:{now}:f>",
                ])
                await ec.dm(member, ec.panel(
                    title=f"{E.AUTO_OUT} **Auto Clocked Out**",
                    body="\n".join(dm_lines),
                    foot="-# Rejoin and clock back in when ready.",
                    accent=ec.COLOR_AUTO_OUT,
                    thumbnail=member.display_avatar.url,
                ))

    @auto_clockout_loop.before_loop
    async def _before_auto(self):
        await self.bot.wait_until_ready()

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Shifts(bot))
