from __future__ import annotations

import asyncio
import logging
import aiohttp
import os
import json
import re
from pathlib import Path
from datetime import datetime, timezone
from typing import Any
import time

import discord
from discord.ext import commands, tasks

log = logging.getLogger("florida-apps")

PENDING_APPS_FILE = Path("pending_applications.json")

def _load_pending(cog: "Applications"):
    if PENDING_APPS_FILE.exists():
        try:
            data = json.loads(PENDING_APPS_FILE.read_text())
            cog._pending = {int(k): v for k, v in data.items()}
        except Exception as e:
            log.error("[APPS] Failed to load pending applications: %s", e)

def _save_pending(cog: "Applications"):
    try:
        serialized = {str(k): v for k, v in cog._pending.items()}
        PENDING_APPS_FILE.write_text(json.dumps(serialized, indent=4))
    except Exception as e:
        log.error("[APPS] Failed to save pending applications: %s", e)

ACTIVE_APPS_FILE = Path("active_applications.json")

def _load_active(cog: "Applications"):
    if ACTIVE_APPS_FILE.exists():
        try:
            data = json.loads(ACTIVE_APPS_FILE.read_text())
            cog._active_apps = {int(k): v for k, v in data.items()}
        except Exception as e:
            log.error("[APPS] Failed to load active applications: %s", e)

def _save_active(cog: "Applications"):
    try:
        serialized = {str(k): v for k, v in cog._active_apps.items()}
        ACTIVE_APPS_FILE.write_text(json.dumps(serialized, indent=4))
    except Exception as e:
        log.error("[APPS] Failed to save active applications: %s", e)

BANNER_URL = "https://media.discordapp.net/attachments/1507742053143023817/1507742134906650644/Copy_of_Copy_of_MARKETPLACE_9.png?ex=6a1301c9&is=6a11b049&hm=cc704750eac17ceae93dd3b2576139bd2ac9a50e24d57bac4e10459d5f32a9eb&=&format=webp&quality=lossless&width=928&height=310"
FOOTER_URL = "https://media.discordapp.net/attachments/1507742053143023817/1507743157385826334/Copy_of_Copy_of_MARKETPLACE_14.png?ex=6a1302bd&is=6a11b13d&hm=6e75e217683255760fe18cabbf401738a3f017f92451b9e5cd95d1823b9dfe34&=&format=webp&quality=lossless&width=1032&height=71"
RESULT_FOOTER = "https://media.discordapp.net/attachments/1507742053143023817/1507742134600728647/Copy_of_Copy_of_MARKETPLACE_10.png?ex=6a1301c9&is=6a11b049&hm=188035930c92e01fc40db53f04982dc322516ffe9c6bca16fea162cc1c3354ed&=&format=webp&quality=lossless&width=928&height=310"

STAFF_APP_CHANNEL_ID  = 1507417274548617400
BAN_APPEAL_CHANNEL_ID = 1507417286468960368
RESULTS_CHANNEL_ID    = 1507417192918945915
STAFF_GUIDE_CHANNEL_ID = 1507417206898819144
HR_ROLE_ID            = 1507418641099001911

STAFF_ROLES = [
    1507418670648000602,
    1507418682597572718,
    1507418672577384460,
]

QUESTION_TIMEOUT = 15 * 60
CONFIRM_TIMEOUT  = 2  * 60

EMBED_COLOR   = 0x5865F2
ACCEPT_COLOR  = 0x00FF3F
DENY_COLOR    = 0xFF0000
SECTION_COLOR = 0x5865F2

EMO_CHECK  = {"id": "1507419575371956295", "name": "check_mark"}
EMO_XMARK  = {"id": "1507419580283486258", "name": "X_"}
EMO_WON    = {"id": "1507419575371956295", "name": "check_mark"}
EMO_FAIL   = {"id": "1507419580283486258", "name": "X_"}
EMO_HAMMER = {"id": "1508172010088304782", "name": "punishment"}
EMO_STAR   = {"id": "1507419569420238868", "name": "star_full"}

E_CHECK = "<:check_mark:1507419575371956295>"
E_XMARK = "<:X_:1507419580283486258>"
E_ERROR = "<:warning:1507419751075283005>"
E_WON   = "<:check_mark:1507419575371956295>"
E_FAIL  = "<:X_:1507419580283486258>"
E_LOGO  = "<:lancrp:1507495868482191411>"

STAFF_QUESTIONS: list[tuple[str, bool]] = [
    ("What is your Roblox username?",                                                              False),
    ("How old are you?",                                                                           False),
    ("What timezone are you in?",                                                                  False),
    ("Are you mentally sane? (yes/no)",                                                            False),
    ("Are you going to be a pain in the ass to work with? (yes/no)",                              False),
    ("**Part 2 — Personal Experience.** Type `continue` when ready.",                             True ),
    ("Any past experience? If so, list them!",                                                     False),
    ("Why do you want to work here? (4+ sentences)",                                               False),
    ("What are 3 weaknesses and 3 strengths in your personality? (3+ sentences)",                  False),
    ("**Part 3 — General Knowledge.** Type `continue` when ready.",                               True ),
    ("What would you do if you saw a player RDMing 3 people at once? (3+ sentences)",             False),
    ("Two users are reporting each other for RDM, but no one has valid evidence or a witness. What will you do? (3+ sentences)", False),
    ("How should a staff member act while on-duty? (3+ sentences)",                               False),
    ("A user is using a whitelisted vehicle and refuses to change it. What will you do? (3+ sentences)", False),
    ("**Part 4 — Agreements.** Type `continue` when ready.",                                      True ),
    ("Do you acknowledge you are held to a higher standard than community members? (yes/no)",      False),
    ("Do you acknowledge that you will have to abide by community AND staff guidelines? (yes/no)", False),
    ("Will you listen to your superiors? (yes/no)",                                                False),
    ("Do you agree not to ask the status of your application? (yes/no)",                           False),
]

BAN_QUESTIONS: list[tuple[str, bool]] = [
    ("What is your Roblox username?", False),
    ("Why should you be unbanned?",   False),
]

def _container(*comps: dict, accent: int | None = None) -> dict:
    d: dict[str, Any] = {"type": 17, "components": list(comps)}
    if accent is not None:
        d["accent_color"] = accent
    return d

def _text(content: str) -> dict:
    return {"type": 10, "content": content}

def _sep(spacing: int = 1, divider: bool = True) -> dict:
    return {"type": 14, "spacing": spacing, "divider": divider}

def _media(*urls: str) -> dict:
    return {"type": 12, "items": [{"media": {"url": u}} for u in urls]}

def _row(*items: dict) -> dict:
    return {"type": 1, "components": list(items)}

def _btn(label: str, cid: str, style: int, emoji: dict, *, disabled: bool = False) -> dict:
    return {
        "type": 2, "label": label, "custom_id": cid,
        "style": style, "emoji": emoji, "disabled": disabled,
    }

def _select(custom_id: str, placeholder: str, options: list[dict]) -> dict:
    return {
        "type": 3, "custom_id": custom_id,
        "placeholder": placeholder, "min_values": 1, "max_values": 1,
        "options": options,
    }

def _v2(*comps: dict) -> dict:
    """Standard Components v2 payload."""
    return {"flags": 32768, "components": list(comps)}

def _v2e(*comps: dict) -> dict:
    """Ephemeral Components v2 payload (only use for interaction responses)."""
    return {"flags": 32768 | 64, "components": list(comps)}

class DenyModal(discord.ui.Modal, title="Deny Application"):
    reason = discord.ui.TextInput(
        label="Reason for Denial",
        style=discord.TextStyle.paragraph,
        placeholder="Enter the reason for denying this application...",
        max_length=500,
        required=True,
    )

    def __init__(
        self,
        cog: "Applications",
        applicant_id: int,
        app_type: str,
        sub_channel_id: int,
        sub_message_id: int,
    ) -> None:
        super().__init__()
        self.cog            = cog
        self.applicant_id   = applicant_id
        self.app_type       = app_type
        self.sub_channel_id = sub_channel_id
        self.sub_message_id = sub_message_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True, thinking=False)
        await self.cog._finalize_deny(
            interaction,
            self.applicant_id,
            self.app_type,
            self.sub_channel_id,
            self.sub_message_id,
            self.reason.value.strip(),
        )

class Applications(commands.Cog):
    """Los Angeles Roleplay — Staff Applications & Ban Appeals."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot     = bot
        self._active_apps: dict[int, dict[str, Any]] = {}
        self._pending: dict[int, dict[str, Any]] = {}
        _load_pending(self)
        _load_active(self)
        self.app_timeout_loop.start()

    def cog_unload(self):
        self.app_timeout_loop.cancel()

    async def _get_ai_grade(self, answers: dict[str, str]) -> str:
        groq_key = os.getenv("GROQ")
        if not groq_key:
            return "AI Grading Unavailable (No API Key)\nVERDICT: FAIL"

        qa_text = ""
        for q, a in answers.items():
            qa_text += f"Q: {q}\nA: {a}\n\n"

        prompt = (
            "You are a helpful AI recruiting assistant for Los Angeles Roleplay. Grade the following staff application Q&A.\n"
            "Please grade how the user did on their application. Be encouraging and go easy on them.\n"
            "Provide a summary of how they did, a recommended verdict (Pass/Recommend), and constructive, encouraging feedback.\n"
            "Format your response nicely in markdown using bold labels. Keep the entire response brief (max 200 words).\n\n"
            "At the very end of your response, on a new line, you MUST write exactly either 'VERDICT: PASS' or 'VERDICT: FAIL'.\n\n"
            "Format example:\n"
            "**AI Grade:** B+\n"
            "**AI Feedback:** [Encouraging feedback here]\n"
            "VERDICT: PASS"
        )

        payload = {
            "model": "llama-3.3-70b-versatile",
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": qa_text}
            ],
            "temperature": 0.5,
            "max_tokens": 512
        }

        headers = {
            "Authorization": f"Bearer {groq_key}",
            "Content-Type": "application/json"
        }

        async with aiohttp.ClientSession() as session:
            try:
                async with session.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=payload) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return data["choices"][0]["message"]["content"]
                    else:
                        log.warning("[APPS] Groq API returned status %s: %s", resp.status, await resp.text())
            except Exception as e:
                log.error("[APPS] Error calling Groq API for grading: %s", e)
        return "AI Grading Failed"

    async def _rest(self, method: str, path: str, *, json: dict | None = None) -> dict:
        async with aiohttp.ClientSession() as s:
            r = await s.request(
                method,
                f"https://discord.com/api/v10{path}",
                headers={
                    "Authorization": f"Bot {self.bot.http.token}",
                    "Content-Type":  "application/json",
                },
                json=json,
            )
            if r.status == 204:
                return {}
            try:
                data = await r.json(content_type=None)
            except Exception:
                return {}
            if not r.ok:
                log.warning("[APPS] REST %s %s → %s | %s", method, path, r.status, data)
            return data if isinstance(data, dict) else {}

    async def _post_v2(self, channel_id: int, payload: dict) -> dict:
        return await self._rest("POST", f"/channels/{channel_id}/messages", json=payload)

    async def _patch_v2(self, channel_id: int, message_id: int, payload: dict) -> dict:
        return await self._rest("PATCH", f"/channels/{channel_id}/messages/{message_id}", json=payload)

    async def _dm_v2(self, user: discord.User | discord.Member, payload: dict) -> dict:
        """Send a Components v2 message to a user's DMs."""
        dm_data = await self._rest("POST", "/users/@me/channels", json={"recipient_id": user.id})
        dm_channel_id = int(dm_data.get("id", 0))
        if not dm_channel_id:
            log.warning("[APPS] Could not open DM channel for %s: %s", user, dm_data)
            raise discord.Forbidden(None, "Cannot open DM channel")
        return await self._post_v2(dm_channel_id, payload)

    async def _respond(self, interaction: discord.Interaction, payload: dict) -> None:
        """Respond to an interaction with a new v2 message (type 4)."""
        await self._rest(
            "POST",
            f"/interactions/{interaction.id}/{interaction.token}/callback",
            json={"type": 4, "data": payload},
        )

    async def _update(self, interaction: discord.Interaction, payload: dict) -> None:
        """Update the message that triggered the interaction (type 7)."""
        await self._rest(
            "POST",
            f"/interactions/{interaction.id}/{interaction.token}/callback",
            json={"type": 7, "data": payload},
        )

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        if interaction.type != discord.InteractionType.component:
            return

        cid: str = interaction.data.get("custom_id", "")

        if cid == "florida_app_select":
            values = interaction.data.get("values") or []
            if values:
                await self._on_select(interaction, values[0])

        elif cid.startswith("florida_ready_yes:"):
            _, uid, atype = cid.split(":", 2)
            await self._on_ready_yes(interaction, int(uid), atype)

        elif cid.startswith("florida_ready_no:"):
            _, uid, _ = cid.split(":", 2)
            if interaction.user.id != int(uid):
                return
            await self._update(interaction, _v2e(
                _container(
                    _text(f"{E_XMARK}  Cancelled. You can open a new application from the panel at any time."),
                    accent=DENY_COLOR,
                )
            ))

        elif cid.startswith("florida_accept:"):
            _, uid, atype = cid.split(":", 2)
            await self._on_accept(interaction, int(uid), atype)

        elif cid.startswith("florida_deny:"):
            _, uid, atype = cid.split(":", 2)
            await interaction.response.send_modal(
                DenyModal(
                    cog=self,
                    applicant_id=int(uid),
                    app_type=atype,
                    sub_channel_id=interaction.channel_id,
                    sub_message_id=interaction.message.id,
                )
            )

    @commands.command(name="applicationpanel", aliases=["apppanel", "apanel"])
    @commands.has_permissions(administrator=True)
    async def cmd_panel(self, ctx: commands.Context) -> None:
        """Post the Staff Applications & Ban Appeals panel."""

        payload = _v2(
            _container(
                _media(BANNER_URL),
                _sep(),
                _text(
                    f"# {E_LOGO} Staff Applications & Ban Appeals\n\n"
                    "> Interested in joining the <:lancrp:1507495868482191411> **Los Angeles Roleplay** "
                    "staff team? You can get started by completing the application below. Please ensure "
                    "all information you provide is accurate and detailed, as applications are carefully "
                    "reviewed to select individuals who will contribute positively to the community and "
                    "uphold standards. To begin, choose an option from the dropdown. You may select "
                    "either a Ban Appeal or a Staff Application. After making your selection, you will "
                    "receive a direct message with the next steps.\n\n"
                    "> **Ban Appeals:**\n"
                    "> Be prepared to provide your Roblox username and a clear explanation regarding your ban.\n\n"
                    "> **Staff Applications:**\n"
                    "> Applicants must be 13 years or older. You should have your Roblox username, "
                    "timezone, and any other relevant details ready before applying.\n\n"
                    "-# All applications are reviewed by the high-ranking team. You will be notified of "
                    "the outcome via DM — please be patient. Trolling or submitting false information "
                    "will result in a permanent blacklist."
                ),
                _sep(),
                _row(
                    _select(
                        "florida_app_select",
                        "Choose an application type...",
                        [
                            {
                                "label":       "Ban Appeal",
                                "value":       "ban_appeal",
                                "description": "Appeal a ban",
                                "emoji":       EMO_HAMMER,
                            },
                            {
                                "label":       "Staff Application",
                                "value":       "staff_app",
                                "description": "Apply for staff",
                                "emoji":       EMO_STAR,
                            },
                        ],
                    )
                ),
                _sep(),
                _media(FOOTER_URL),
                accent=EMBED_COLOR,
            )
        )

        await self._post_v2(ctx.channel.id, payload)
        try:
            await ctx.message.delete()
        except discord.Forbidden:
            pass

    async def _on_select(self, interaction: discord.Interaction, app_type: str) -> None:
        user      = interaction.user
        type_name = "Staff Application" if app_type == "staff_app" else "Ban Appeal"
        uid       = user.id

        if uid in self._active_apps:
            await self._respond(interaction, _v2e(
                _container(
                    _text(
                        f"{E_XMARK}  You already have an active application in your DMs.\n"
                        "Type **cancel** there to stop it before starting a new one."
                    ),
                    accent=DENY_COLOR,
                )
            ))
            return

        await self._respond(interaction, _v2e(
            _container(
                _text(
                    f"## {E_LOGO} {type_name}\n\n"
                    f"You're about to begin a **{type_name}**.\n\n"
                    "> Type **cancel** at any time during the questions to quit.\n"
                    "> You will have **15 minutes** to answer each question.\n\n"
                    "**Are you ready to proceed?**"
                ),
                _sep(),
                _row(
                    _btn("I'm Ready", f"florida_ready_yes:{uid}:{app_type}", 3, EMO_CHECK),
                    _btn("No Thanks", f"florida_ready_no:{uid}:{app_type}", 4, EMO_XMARK),
                ),
                accent=EMBED_COLOR,
            )
        ))

    async def _on_ready_yes(
        self,
        interaction: discord.Interaction,
        user_id: int,
        app_type: str,
    ) -> None:
        if interaction.user.id != user_id:
            await self._respond(interaction, _v2e(
                _container(_text(f"{E_XMARK}  This session belongs to another user."), accent=DENY_COLOR)
            ))
            return

        if user_id in self._active_apps:
            await self._update(interaction, _v2e(
                _container(_text(f"{E_XMARK}  You already have an active session — check your DMs."), accent=DENY_COLOR)
            ))
            return

        type_name = "Staff Application" if app_type == "staff_app" else "Ban Appeal"

        await self._update(interaction, _v2e(
            _container(
                _text(f"{E_CHECK}  Your **{type_name}** has started! Please check your DMs."),
                accent=ACCEPT_COLOR,
            )
        ))

        await self._start_application(
            user=interaction.user,
            app_type=app_type,
            type_name=type_name,
            guild=interaction.guild,
        )

    async def _start_application(
        self,
        user:      discord.User | discord.Member,
        app_type:  str,
        type_name: str,
        guild:     discord.Guild | None,
    ) -> None:
        questions  = STAFF_QUESTIONS if app_type == "staff_app" else BAN_QUESTIONS
        total_real = sum(1 for _, d in questions if not d)

        try:
            await self._dm_v2(user, _v2(
                _container(
                    _text(
                        f"## {E_LOGO} {type_name}\n\n"
                        f"Welcome! You have **{total_real} questions** to complete.\n\n"
                        "> Type **cancel** at any time to quit.\n"
                        "> You have **15 minutes** to answer each question."
                    ),
                    accent=EMBED_COLOR,
                )
            ))
        except (discord.Forbidden, Exception) as exc:
            log.warning("[APPS] Cannot DM %s — %s", user, exc)
            return

        self._active_apps[user.id] = {
            "app_type": app_type,
            "type_name": type_name,
            "q_idx": 0,
            "answers": {},
            "stage": "answering",
            "last_activity": int(time.time()),
            "guild_id": guild.id if guild else None
        }
        _save_active(self)
        
        await self._send_next_prompt(user, self._active_apps[user.id])

    async def _send_next_prompt(self, user: discord.User | discord.Member, state: dict) -> None:
        questions  = STAFF_QUESTIONS if state["app_type"] == "staff_app" else BAN_QUESTIONS
        q_idx = state["q_idx"]
        
        if q_idx >= len(questions):
            state["stage"] = "confirming"
            state["last_activity"] = int(time.time())
            _save_active(self)
            
            await self._dm_v2(user, _v2(
                _container(
                    _text(
                        f"{E_CHECK} **All questions answered!**\n\n"
                        f"Type **yes** to submit your **{state['type_name']}**, or **no** to discard it."
                    ),
                    accent=ACCEPT_COLOR,
                )
            ))
            return

        question_text, is_divider = questions[q_idx]
        total_real = sum(1 for _, d in questions if not d)
        
        real_idx = 1
        for i in range(q_idx):
            if not questions[i][1]:
                real_idx += 1

        if is_divider:
            await self._dm_v2(user, _v2(
                _container(
                    _text(f"{question_text}\n\n-# Type `continue` to proceed to the next section."),
                    accent=SECTION_COLOR,
                )
            ))
        else:
            await self._dm_v2(user, _v2(
                _container(
                    _text(
                        f"**[{real_idx} / {total_real}]** {question_text}\n\n"
                        "-# You have 15 minutes to answer."
                    ),
                    accent=EMBED_COLOR,
                )
            ))

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or not isinstance(message.channel, discord.DMChannel):
            return

        uid = message.author.id
        if uid not in self._active_apps:
            return

        state = self._active_apps[uid]
        content = message.content.strip()
        
        if content.lower() == "cancel":
            self._active_apps.pop(uid, None)
            _save_active(self)
            await self._dm_v2(message.author, _v2(
                _container(
                    _text(
                        f"{E_XMARK} **Cancelled**\n"
                        "Your application has been cancelled. "
                        "You can start a new one from the panel at any time."
                    ),
                    accent=DENY_COLOR,
                )
            ))
            return
            
        state["last_activity"] = int(time.time())
        
        if state["stage"] == "answering":
            questions  = STAFF_QUESTIONS if state["app_type"] == "staff_app" else BAN_QUESTIONS
            q_idx = state["q_idx"]
            
            if q_idx >= len(questions):
                return

            question_text, is_divider = questions[q_idx]
            
            if not is_divider:
                state["answers"][question_text] = content
            
            state["q_idx"] += 1
            _save_active(self)
            
            await self._send_next_prompt(message.author, state)
            
        elif state["stage"] == "confirming":
            if content.lower() in ("no", "cancel"):
                self._active_apps.pop(uid, None)
                _save_active(self)
                await self._dm_v2(message.author, _v2(
                    _container(
                        _text(f"{E_XMARK} Application discarded. You can start a new one at any time."),
                        accent=DENY_COLOR,
                    )
                ))
                return
            elif content.lower() == "yes":
                answers = state["answers"]
                app_type = state["app_type"]
                type_name = state["type_name"]
                guild_id = state.get("guild_id")
                guild = self.bot.get_guild(guild_id) if guild_id else None
                
                self._active_apps.pop(uid, None)
                _save_active(self)
                
                await self._post_submission(message.author, app_type, type_name, answers, guild)
                
                await self._dm_v2(message.author, _v2(
                    _container(
                        _text(
                            f"## {E_CHECK} Application Submitted!\n\n"
                            f"Your **{type_name}** has been successfully submitted.\n\n"
                            "> You will be notified of the outcome via DM.\n"
                            "> Please be patient — **do not** ask staff about the status of your application."
                        ),
                        accent=ACCEPT_COLOR,
                    )
                ))

    @tasks.loop(minutes=1)
    async def app_timeout_loop(self):
        now = int(time.time())
        to_remove = []
        for uid, state in list(self._active_apps.items()):
            timeout = CONFIRM_TIMEOUT if state["stage"] == "confirming" else QUESTION_TIMEOUT
            if now - state["last_activity"] > timeout:
                to_remove.append(uid)
                
        for uid in to_remove:
            self._active_apps.pop(uid, None)
            _save_active(self)
            try:
                user = self.bot.get_user(uid) or await self.bot.fetch_user(uid)
                await self._dm_v2(user, _v2(
                    _container(
                        _text(
                            f"{E_XMARK} **Timed Out**\n"
                            "Your application has been cancelled due to inactivity. "
                            "You can restart from the panel at any time."
                        ),
                        accent=DENY_COLOR,
                    )
                ))
            except Exception as e:
                log.warning("[APPS] Could not send timeout DM to %s: %s", uid, e)

    async def _post_submission(
        self,
        user:      discord.User | discord.Member,
        app_type:  str,
        type_name: str,
        answers:   dict[str, str],
        guild:     discord.Guild | None,
    ) -> None:
        channel_id = STAFF_APP_CHANNEL_ID if app_type == "staff_app" else BAN_APPEAL_CHANNEL_ID
        ts         = int(datetime.now(tz=timezone.utc).timestamp())
        uid        = user.id

        if app_type == "staff_app":
            verdict = None
            clean_grade = ""
            
            age_ans = answers.get("How old are you?", "")
            age_match = re.search(r'\b(\d+)\b', age_ans)
            if age_match and 0 < int(age_match.group(1)) < 13:
                verdict = "TOS_BAN"
                clean_grade = f"Applicant stated their age is {age_match.group(1)}. Automatic denial and ban."
            else:
                ai_grade = await self._get_ai_grade(answers)
                if ai_grade == "AI Grading Failed" or "AI Grading Unavailable" in ai_grade or ("VERDICT: PASS" not in ai_grade.upper() and "VERDICT: FAIL" not in ai_grade.upper()):
                    verdict = "ERROR"
                    clean_grade = "AI Grading Failed (Rate limited or API Error). Requires manual review."
                elif "VERDICT: PASS" in ai_grade.upper():
                    verdict = "PASS"
                    clean_grade = re.sub(r"(?i)\bVERDICT:\s*(PASS|FAIL)\b", "", ai_grade).strip()
                else:
                    verdict = "FAIL"
                    clean_grade = re.sub(r"(?i)\bVERDICT:\s*(PASS|FAIL)\b", "", ai_grade).strip()

            qa_comps: list[dict] = []
            total_len = 0
            max_len = 2500

            for q, a in answers.items():
                if len(a) > 1000:
                    a = a[:997] + "…"
                block_text = f"**{q}**\n>>> {a}"
                if total_len + len(block_text) > max_len:
                    remaining = max_len - total_len
                    if remaining > 20:
                        truncated = block_text[:remaining - 3] + "…"
                        qa_comps.append(_text(truncated))
                    break
                qa_comps.append(_text(block_text))
                total_len += len(block_text)

            qa_comps.append(_sep())
            qa_comps.append(_text(f"### 🤖 AI Grading (Graded by AI)\n{clean_grade}"))
            
            header = _text(
                f"## {E_LOGO} New {type_name}\n"
                f"**Applicant:** <@{uid}> — `{user.name}`\n"
                f"**User ID:** `{uid}`\n"
                f"-# Automatically Graded by AI"
            )

            class FakeAIRecruiter:
                mention = "🤖 AI Recruiter"
                display_name = "AI Recruiter"

            if verdict == "PASS":
                if guild:
                    try:
                        member = guild.get_member(uid) or await guild.fetch_member(uid)
                        for rid in STAFF_ROLES:
                            role = guild.get_role(rid)
                            if role:
                                await member.add_roles(role, reason="Staff application automatically accepted by AI")
                        log.info("[APPS] Roles automatically assigned to %s by AI", uid)
                    except Exception as e:
                        log.warning("[APPS] Auto-role assignment failed for %s: %s", uid, e)
                
                try:
                    body = (
                        f"## {E_WON} {type_name} — Accepted (Graded by AI)\n\n"
                        f"Congratulations! Your **{type_name}** has been **accepted**.\n\n"
                        f"### 🤖 AI Grading\n{clean_grade}\n\n"
                        "**Next Steps:**\n"
                        f"> 1. Read the staff guide in <#{STAFF_GUIDE_CHANNEL_ID}>\n"
                        f"> 2. Join our Melonly system via the Melonly button/link in <#{STAFF_GUIDE_CHANNEL_ID}>\n\n"
                        "Welcome to the Los Angeles Roleplay Staff Team!"
                    )
                    await self._dm_v2(user, _v2(_container(_text(body), accent=ACCEPT_COLOR)))
                except Exception as e:
                    log.warning("[APPS] Could not DM auto-accepted applicant %s: %s", uid, e)

                await self._send_result(uid, app_type, type_name, True, FakeAIRecruiter(), "Automatically graded and accepted by AI.", clean_grade)

                payload = _v2(
                    _container(
                        header, _sep(), *qa_comps, _sep(),
                        _row(_btn("Accepted by AI", f"florida_accept_ai:{uid}", 3, EMO_CHECK, disabled=True)),
                        accent=ACCEPT_COLOR,
                    )
                )
                await self._post_v2(channel_id, payload)
                log.info("[APPS] Automatically accepted %s (%s) via AI decision", user, uid)

            elif verdict in ("FAIL", "TOS_BAN"):
                try:
                    body = (
                        f"## {E_FAIL} {type_name} — Denied (Graded by AI)\n\n"
                        f"Unfortunately, your **{type_name}** has been **denied**.\n\n"
                        f"### 🤖 AI Grading\n{clean_grade}\n\n"
                        "You're welcome to reapply in the future. Thank you for your interest!"
                    )
                    if verdict == "TOS_BAN":
                        body += "\n\n**Notice:** You are also being banned from the server for violating Discord's 13+ Terms of Service."
                    await self._dm_v2(user, _v2(_container(_text(body), accent=DENY_COLOR)))
                except Exception as e:
                    log.warning("[APPS] Could not DM auto-denied applicant %s: %s", uid, e)

                if verdict == "TOS_BAN" and guild:
                    try:
                        await guild.ban(user, reason="Under 13 - Stated in staff app")
                        log.info("[APPS] Banned %s (%s) for ToS violation (Under 13)", user, uid)
                    except Exception as e:
                        log.warning("[APPS] Failed to ban %s (%s) for ToS violation: %s", user, uid, e)

                reason_txt = "Automatically graded and denied by AI." if verdict == "FAIL" else "Automatically denied by ToS Check."
                await self._send_result(uid, app_type, type_name, False, FakeAIRecruiter(), reason_txt, clean_grade)

                btn_txt = "Denied by AI" if verdict == "FAIL" else "Denied by ToS Check"
                payload = _v2(
                    _container(
                        header, _sep(), *qa_comps, _sep(),
                        _row(_btn(btn_txt, f"florida_deny_ai:{uid}", 4, EMO_XMARK, disabled=True)),
                        accent=DENY_COLOR,
                    )
                )
                await self._post_v2(channel_id, payload)
                log.info("[APPS] Automatically denied %s (%s)", user, uid)

            elif verdict == "ERROR":
                header = _text(
                    f"## {E_LOGO} New {type_name}\n"
                    f"**Applicant:** <@{uid}> — `{user.name}`\n"
                    f"**User ID:** `{uid}`\n"
                    f"-# Submitted <t:{ts}:R>"
                )
                payload = _v2(
                    _container(
                        header, _sep(), *qa_comps, _sep(),
                        _row(
                            _btn("Accept", f"florida_accept:{uid}:{app_type}", 3, EMO_CHECK),
                            _btn("Deny",   f"florida_deny:{uid}:{app_type}",   4, EMO_XMARK),
                        ),
                        accent=EMBED_COLOR,
                    )
                )
                payload["content"] = f"<@&{HR_ROLE_ID}> AI Grading failed due to rate limits or an API error. Please manually review this application."

                result = await self._post_v2(channel_id, payload)
                msg_id = int(result.get("id", 0))

                if msg_id:
                    self._pending[msg_id] = {
                        "channel_id": channel_id,
                        "user_id":    uid,
                        "app_type":   app_type,
                        "type_name":  type_name,
                        "header":     header,
                        "qa_comps":   qa_comps,
                        "ai_grade":   clean_grade,
                    }
                    _save_pending(self)
                    log.info("[APPS] %s posted manually for %s (%s) → msg %s", type_name, user, uid, msg_id)
                else:
                    log.error("[APPS] Failed to post manual %s for %s (%s) — %s", type_name, user, uid, result)

        else:
            qa_comps: list[dict] = []
            total_len = 0
            max_len = 3500

            for q, a in answers.items():
                if len(a) > 1000:
                    a = a[:997] + "…"
                block_text = f"**{q}**\n>>> {a}"
                if total_len + len(block_text) > max_len:
                    remaining = max_len - total_len
                    if remaining > 20:
                        truncated = block_text[:remaining - 3] + "…"
                        qa_comps.append(_text(truncated))
                    break
                qa_comps.append(_text(block_text))
                total_len += len(block_text)

            header = _text(
                f"## {E_LOGO} New {type_name}\n"
                f"**Applicant:** <@{uid}> — `{user.name}`\n"
                f"**User ID:** `{uid}`\n"
                f"-# Submitted <t:{ts}:R>"
            )

            payload = _v2(
                _container(
                    header, _sep(), *qa_comps, _sep(),
                    _row(
                        _btn("Accept", f"florida_accept:{uid}:{app_type}", 3, EMO_CHECK),
                        _btn("Deny",   f"florida_deny:{uid}:{app_type}",   4, EMO_XMARK),
                    ),
                    accent=EMBED_COLOR,
                )
            )

            result = await self._post_v2(channel_id, payload)
            msg_id = int(result.get("id", 0))

            if msg_id:
                self._pending[msg_id] = {
                    "channel_id": channel_id,
                    "user_id":    uid,
                    "app_type":   app_type,
                    "type_name":  type_name,
                    "header":     header,
                    "qa_comps":   qa_comps,
                }
                _save_pending(self)
                log.info("[APPS] %s posted by %s (%s) → msg %s in #%s", type_name, user, uid, msg_id, channel_id)
            else:
                log.error("[APPS] Failed to post %s for %s (%s) to channel %s — response: %s", type_name, user, uid, channel_id, result)

    async def _on_accept(
        self,
        interaction: discord.Interaction,
        applicant_id: int,
        app_type: str,
    ) -> None:
        await interaction.response.defer(ephemeral=True, thinking=False)

        reviewer  = interaction.user
        type_name = "Staff Application" if app_type == "staff_app" else "Ban Appeal"

        pending = self._pending.get(interaction.message.id) or {}
        ai_grade = pending.get("ai_grade")

        await self._rebuild_submission(
            msg_id=interaction.message.id,
            channel_id=interaction.channel_id,
            accepted=True,
            reviewer=reviewer,
        )

        if app_type == "staff_app" and interaction.guild:
            try:
                member = (
                    interaction.guild.get_member(applicant_id)
                    or await interaction.guild.fetch_member(applicant_id)
                )
                for rid in STAFF_ROLES:
                    role = interaction.guild.get_role(rid)
                    if role:
                        await member.add_roles(role, reason=f"Staff application accepted by {reviewer}")
                log.info("[APPS] Roles assigned to %s by %s", applicant_id, reviewer)
            except Exception as e:
                log.warning("[APPS] Role assignment failed for %s: %s", applicant_id, e)

        await self._send_result(
            applicant_id=applicant_id,
            app_type=app_type,
            type_name=type_name,
            accepted=True,
            reviewer=reviewer,
            reason=None,
            ai_grade=ai_grade,
        )

        try:
            applicant = self.bot.get_user(applicant_id) or await self.bot.fetch_user(applicant_id)
            body = (
                f"## {E_WON} {type_name} — Accepted\n\n"
                f"Congratulations! Your **{type_name}** has been **accepted**.\n\n"
            )
            if app_type == "staff_app":
                body += (
                    f"### 🤖 Graded by AI\n"
                )
                if ai_grade:
                    body += f"{ai_grade}\n\n"
                else:
                    body += "> Recommended for acceptance.\n\n"
                body += (
                    "**Next Steps:**\n"
                    f"> 1. Read the staff guide in <#{STAFF_GUIDE_CHANNEL_ID}>\n"
                    f"> 2. Join our Melonly system via the Melonly button/link in <#{STAFF_GUIDE_CHANNEL_ID}>\n\n"
                    "Welcome to the Los Angeles Roleplay Staff Team!"
                )
            else:
                body += "> Your ban has been lifted. Welcome back to Los Angeles Roleplay!"

            await self._dm_v2(applicant, _v2(
                _container(
                    _text(body),
                    accent=ACCEPT_COLOR,
                )
            ))
        except Exception as e:
            log.warning("[APPS] Could not DM applicant %s: %s", applicant_id, e)

        await interaction.followup.send(
            f"{E_CHECK} **{type_name}** accepted successfully.", ephemeral=True
        )

    async def _finalize_deny(
        self,
        interaction:    discord.Interaction,
        applicant_id:   int,
        app_type:       str,
        sub_channel_id: int,
        sub_message_id: int,
        reason:         str,
    ) -> None:
        reviewer  = interaction.user
        type_name = "Staff Application" if app_type == "staff_app" else "Ban Appeal"

        pending = self._pending.get(sub_message_id) or {}
        ai_grade = pending.get("ai_grade")

        await self._rebuild_submission(
            msg_id=sub_message_id,
            channel_id=sub_channel_id,
            accepted=False,
            reviewer=reviewer,
        )

        await self._send_result(
            applicant_id=applicant_id,
            app_type=app_type,
            type_name=type_name,
            accepted=False,
            reviewer=reviewer,
            reason=reason,
            ai_grade=ai_grade,
        )

        try:
            applicant = self.bot.get_user(applicant_id) or await self.bot.fetch_user(applicant_id)
            body = (
                f"## {E_FAIL} {type_name} — Denied\n\n"
                f"Unfortunately, your **{type_name}** has been **denied**.\n\n"
                f"> **Reason:** {reason}\n\n"
            )
            if app_type == "staff_app":
                body += f"### 🤖 Graded by AI\n"
                if ai_grade:
                    body += f"{ai_grade}\n\n"
                else:
                    body += "> Recommended for denial.\n\n"
            body += "You're welcome to reapply in the future. Thank you for your interest!"

            await self._dm_v2(applicant, _v2(
                _container(
                    _text(body),
                    accent=DENY_COLOR,
                )
            ))
        except Exception as e:
            log.warning("[APPS] Could not DM applicant %s: %s", applicant_id, e)

        await interaction.followup.send(
            f"{E_XMARK} **{type_name}** denied.", ephemeral=True
        )

    async def _rebuild_submission(
        self,
        msg_id:     int,
        channel_id: int,
        accepted:   bool,
        reviewer:   discord.User | discord.Member,
    ) -> None:
        pending = self._pending.pop(msg_id, None)
        _save_pending(self)
        verdict = f"{E_WON} Accepted" if accepted else f"{E_FAIL} Denied"
        accent  = ACCEPT_COLOR if accepted else DENY_COLOR
        now_ts  = int(datetime.now(tz=timezone.utc).timestamp())

        if pending:
            uid    = pending["user_id"]
            atype  = pending["app_type"]
            new_payload = _v2(
                _container(
                    pending["header"],
                    _sep(),
                    *pending["qa_comps"],
                    _text(
                        f"-# {verdict} by **{reviewer.display_name}** — <t:{now_ts}:R>"
                    ),
                    _sep(),
                    _row(
                        _btn("Accept", f"florida_accept:{uid}:{atype}", 3, EMO_CHECK, disabled=True),
                        _btn("Deny",   f"florida_deny:{uid}:{atype}",   4, EMO_XMARK, disabled=True),
                    ),
                    accent=accent,
                )
            )
        else:
            new_payload = _v2(
                _container(
                    _text(f"## {verdict}\n**Reviewed by** {reviewer.mention} — <t:{now_ts}:R>"),
                    accent=accent,
                )
            )

        await self._patch_v2(channel_id, msg_id, new_payload)

    async def _send_result(
        self,
        applicant_id: int,
        app_type:     str,
        type_name:    str,
        accepted:     bool,
        reviewer:     discord.User | discord.Member,
        reason:       str | None,
        ai_grade:     str | None = None,
    ) -> None:
        channel = self.bot.get_channel(RESULTS_CHANNEL_ID)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(RESULTS_CHANNEL_ID)
            except Exception:
                log.warning("[APPS] Results channel %s not found and could not be fetched", RESULTS_CHANNEL_ID)
                return

        now    = datetime.now(tz=timezone.utc)
        now_ts = int(now.timestamp())

        if accepted:
            emoji  = E_WON
            status = "Accepted"
            color  = ACCEPT_COLOR
            detail = ""
            if app_type == "staff_app":
                detail = (
                    f"\n> Welcome to the team! Please check the staff guide in <#{STAFF_GUIDE_CHANNEL_ID}>."
                )
                if ai_grade:
                    detail += f"\n\n### 🤖 AI Grading (Graded by AI)\n{ai_grade}"
            else:
                detail = "\n> Your ban has been lifted. Welcome back to Los Angeles Roleplay!"
        else:
            emoji  = E_FAIL
            status = "Denied"
            color  = DENY_COLOR
            detail = ""
            if reason:
                detail = f"\n> **Reason:** {reason}"
            if app_type == "staff_app" and ai_grade:
                detail += f"\n\n### 🤖 AI Grading (Graded by AI)\n{ai_grade}"
            detail += "\n\nYou're welcome to reapply in the future. Thank you for your interest!"

        result_payload = _v2(
            _container(
                _text(
                    f"## {emoji} {type_name} — {status}\n\n"
                    f"**Applicant:** <@{applicant_id}>\n"
                    f"**Reviewed by:** {reviewer.mention}\n"
                    f"**Decision:** {emoji} **{status}**\n"
                    f"-# <t:{now_ts}:F>"
                    f"{detail}"
                ),
                _sep(),
                _media(RESULT_FOOTER),
                accent=color,
            )
        )

        post_result = await self._post_v2(RESULTS_CHANNEL_ID, result_payload)
        if post_result.get("id"):
            log.info("[APPS] Result posted — %s %s for %s", status.lower(), type_name, applicant_id)
        else:
            log.error("[APPS] Failed to post result to %s — %s", RESULTS_CHANNEL_ID, post_result)

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Applications(bot))