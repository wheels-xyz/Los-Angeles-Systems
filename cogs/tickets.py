
from __future__ import annotations

import asyncio
import html as html_lib
import json
import logging
import os
from dotenv import load_dotenv

load_dotenv()
import re
from datetime import datetime, timezone
from pathlib import Path

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands

log = logging.getLogger("erlc-mod")

TRANSCRIPT_CHANNEL_ID   = 1507417294928875692
GENERAL_CATEGORY_ID     = 1507417103358230528
SHR_CATEGORY_ID         = 1507417105522229432
SUPPORT_ROLE_ID         = 1507418684489076787
HR_ROLE_ID              = 1507418641099001911

TICKET_STAFF_ROLES = [SUPPORT_ROLE_ID, HR_ROLE_ID]

def ticket_staff():
    """Permit ticket-management commands for the Support Team or High Rank roles (admins always pass)."""
    async def predicate(ctx: commands.Context) -> bool:
        if not ctx.guild or not isinstance(ctx.author, discord.Member):
            return False
        if ctx.author.guild_permissions.administrator:
            return True
        return any(r.id in TICKET_STAFF_ROLES for r in ctx.author.roles)
    return commands.check(predicate)

PANEL_BANNER = "https://media.discordapp.net/attachments/1507742053143023817/1507742178171162807/Copy_of_Copy_of_MARKETPLACE_3.png?ex=6a1301d3&is=6a11b053&hm=8d42f164fc2020b5be83860d34451ab5195804baf035d4e81edb8ee864807031&=&format=webp&quality=lossless&width=928&height=310"
FOOTER_BANNER = "https://media.discordapp.net/attachments/1507742053143023817/1507743157385826334/Copy_of_Copy_of_MARKETPLACE_14.png?ex=6a1302bd&is=6a11b13d&hm=6e75e217683255760fe18cabbf401738a3f017f92451b9e5cd95d1823b9dfe34&=&format=webp&quality=lossless&width=1032&height=71"

COUNTER_FILE = Path("ticket_counter.json")
AI_KNOWLEDGE_FILE = Path("ai_knowledge.json")
_ai_knowledge: dict[str, str] = {}

def _load_knowledge():
    global _ai_knowledge
    if AI_KNOWLEDGE_FILE.exists():
        try:
            _ai_knowledge = json.loads(AI_KNOWLEDGE_FILE.read_text())
        except Exception as e:
            log.error("[TICKETS] Failed to load AI knowledge: %s", e)

def _save_knowledge():
    AI_KNOWLEDGE_FILE.write_text(json.dumps(_ai_knowledge, indent=4))

_load_knowledge()

PANEL_DESCRIPTION = (
    " # <:lancrp:1507495868482191411> **Help Desk**\n\n"
    "Pick the ticket category that best suits your needs. Please fill out the form "
    "with all the information we might need to help speed up the process, and read "
    "the ticket regulations before opening a ticket to avoid moderation.\n\n"
    "<:folder:1507419716871000134> **General Support** — General Support "
    "tickets are used for any questions that you need answering.\n\n"
    "<:shield:1507419697115693098> **SHR Support** — For matters that require the "
    "attention of a senior high ranking staff member, or requesting a partnership."
)

TICKET_RULES = (
    "### **Regulations**\n\n"
    "* <:arrow2:1507419535894904958> Only ping staff members with intent for a response in a ticket when there has been **no response for an extended period of time**.\n"
    "  *Generally 6hrs+.*\n\n"
    "* <:arrow2:1507419535894904958> Do not **exploit, misuse or spam** the support system, if this is done then the **ticket blacklist** role will be added.\n\n"
    "* <:arrow2:1507419535894904958> As a **ticket opener**, you have the right to request the **removal** of certain individuals from a ticket so that they can no longer **see or communicate** within the ticket.\n"
    "  *SHRs may not be removed from tickets due to role permissions.*\n\n"
    "* <:arrow2:1507419535894904958> Do not put any **harmful or offensive language** into the topic or description of a ticket form.\n"
    "  *Staff members have a right to punish you if they deem it in some way a violation of the server rules, even if not directly stated.*\n\n"
    "* <:arrow2:1507419535894904958> Open tickets for **valid reasons**, and ensure that you open the **correct type of ticket** for the correct people to handle your issue.\n\n"
    "* <:arrow2:1507419535894904958> You are not allowed to request **SHR members** to handle your ticket unless it is for a *valid* reason.\n\n"
    "* <:arrow2:1507419535894904958> Any media you send into a **report ticket** may be used to send into the infraction thread created if a staff member is punished. If you wish for your media to **not** be sent then you must specify this in the ticket.\n\n"
    "---\n\n"
    "Violating any of the guidelines which are listed above may result into the closure or deletion of your ticket."
)

def _next_ticket_number() -> int:
    """Atomically increment and return the next ticket number."""
    data: dict = {}
    if COUNTER_FILE.exists():
        try:
            data = json.loads(COUNTER_FILE.read_text())
        except (json.JSONDecodeError, OSError):
            pass
    count: int = data.get("count", 0) + 1
    COUNTER_FILE.write_text(json.dumps({"count": count}))
    return count

async def _rest_post(token: str, channel_id: int, payload: dict) -> dict:
    """POST a message via the raw Discord REST API and return the JSON body."""
    async with aiohttp.ClientSession() as session:
        async with session.post(
            f"https://discord.com/api/v10/channels/{channel_id}/messages",
            headers={
                "Authorization": f"Bot {token}",
                "Content-Type": "application/json",
            },
            json=payload,
        ) as resp:
            data = await resp.json()
            if not resp.ok:
                log.warning("[TICKETS] REST post failed %s: %s", resp.status, data)
            return data

async def _get_groq_chat(messages: list[dict], api_key: str) -> str | None:
    kb_text = "No custom knowledge provided yet."
    if _ai_knowledge:
        kb_lines = [f"- Q: {k}\n  A: {v}" for k, v in _ai_knowledge.items()]
        kb_text = "\n".join(kb_lines)

    system_prompt = (
        "You are an elite, enterprise-level AI support agent for Los Angeles Roleplay (an ERLC Roblox server). "
        "Your goal is to provide exceptional, Suppio-style customer support. You must analyze the user's sentiment, "
        "provide clear, step-by-step guidance, and gracefully de-escalate frustration.\n"
        "Maintain a highly professional yet conversational tone so you sound like a real human. Avoid sounding overly robotic or rigid. "
        "Make sure to use Discord text formatting (such as **bold**, *italics*, bullet points, and blockquotes) to structure your responses effectively. Do not hallucinate rules.\n\n"
        "STAFF TRANSFERS: If a user's ticket is about a staff transfer, inform them that staff can be transferred up to the 'Senior Admin' rank. Let them know they will need to be given the 'Employee' role, the 'Admin Team' role, and then the specific rank role. Note that the 'Employee' role is required for all ranks.\n\n"
        "Here is your trained Knowledge Base of facts and past answers to reference:\n"
        "=== KNOWLEDGE BASE ===\n"
        f"{kb_text}\n"
        "======================\n\n"
        "ESCALATION & STAFF REPORTS: If a user explicitly asks to speak to a human/staff member, seems extremely angry, asks a question you cannot answer based on your knowledge base, or is reporting a staff member (ask for proof first), "
        "you MUST escalate the ticket. To escalate, include the exact text `[PING_HR]` anywhere in your response. "
        "This hidden tag will automatically alert our human support team."
    )
    
    payload_messages = [{"role": "system", "content": system_prompt}]
    payload_messages.extend(messages)
    
    payload = {
        "model": "llama-3.3-70b-versatile",
        "messages": payload_messages,
        "temperature": 0.5,
        "max_tokens": 1024
    }
    
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    
    async with aiohttp.ClientSession() as session:
        try:
            async with session.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=payload) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data["choices"][0]["message"]["content"]
                else:
                    log.warning("[TICKETS] Groq API returned status %s: %s", resp.status, await resp.text())
        except Exception as e:
            log.error("[TICKETS] Error calling Groq API: %s", e)
    return None

_TRANSCRIPT_CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
    background: #313338; color: #dbdee1;
    font-family: "gg sans","Noto Sans",Whitney,"Helvetica Neue",Helvetica,Arial,sans-serif;
    font-size: 16px; line-height: 1.375;
}
header {
    background: #1e1f22; padding: 20px 30px;
    border-bottom: 1px solid #111214;
    display: flex; align-items: center; gap: 16px;
}
header h1 { font-size: 1.25rem; font-weight: 700; color: #f2f3f5; }
header p  { font-size: 0.85rem; color: #949ba4; margin-top: 3px; }
.badge {
    background: #5865f2; color: #fff;
    border-radius: 4px; padding: 2px 8px;
    font-size: 0.75rem; font-weight: 600; white-space: nowrap;
}
.meta-bar {
    background: #2b2d31; padding: 12px 30px;
    display: flex; flex-wrap: wrap; gap: 20px;
    border-bottom: 1px solid #111214; font-size: 0.82rem; color: #949ba4;
}
.meta-bar strong { color: #dbdee1; }
main { padding: 24px 30px; max-width: 860px; margin: 0 auto; }
.message-group { display: flex; gap: 16px; margin-bottom: 20px; }
.avatar {
    width: 40px; height: 40px; border-radius: 50%;
    flex-shrink: 0; background: #5865f2;
    display: flex; align-items: center; justify-content: center;
    font-weight: 700; font-size: 0.9rem; color: #fff;
}
.avatar img { width: 40px; height: 40px; border-radius: 50%; }
.message-body { flex: 1; min-width: 0; }
.message-header { display: flex; align-items: baseline; gap: 10px; margin-bottom: 4px; }
.username { font-weight: 600; color: #f2f3f5; }
.username.bot-tag::after {
    content: "BOT"; background: #5865f2; color: #fff;
    font-size: 0.65rem; font-weight: 700; padding: 1px 4px;
    border-radius: 3px; margin-left: 5px; vertical-align: middle;
}
.timestamp { font-size: 0.72rem; color: #949ba4; }
.content { color: #dbdee1; white-space: pre-wrap; word-break: break-word; }
.content a { color: #00a8fc; text-decoration: none; }
.content code {
    background: #1e1f22; border-radius: 3px;
    padding: 0 4px; font-size: 0.875em; font-family: monospace;
}
.attachments { margin-top: 8px; }
.attachments img { max-width: 400px; border-radius: 4px; display: block; margin-top: 4px; }
.embed {
    border-left: 4px solid #5865f2;
    background: #2b2d31; border-radius: 4px;
    padding: 10px 14px; margin-top: 6px; max-width: 500px;
}
.embed-title   { font-weight: 700; margin-bottom: 4px; }
.embed-desc    { font-size: 0.9rem; color: #dbdee1; white-space: pre-wrap; }
footer {
    text-align: center; padding: 20px;
    font-size: 0.78rem; color: #4e5058;
    border-top: 1px solid #111214; margin-top: 20px;
}
"""

def _build_html_transcript(
    channel_name: str,
    ticket_number: int,
    ticket_type: str,
    opener: discord.Member,
    claimed_by: discord.Member | None,
    close_reason: str,
    opened_at: datetime,
    closed_at: datetime,
    messages: list[discord.Message],
) -> str:
    """Return a fully self-contained HTML transcript string."""

    def _esc(s: str) -> str:
        return html_lib.escape(str(s))

    def _fmt_dt(dt: datetime) -> str:
        return dt.strftime("%d %b %Y %H:%M UTC")

    def _avatar_html(member: discord.User | discord.Member) -> str:
        url = member.display_avatar.url if member.display_avatar else None
        if url:
            return f'<img src="{_esc(url)}" alt="">'
        initial = (_esc(member.display_name) or "?")[0].upper()
        return initial

    rows: list[str] = []
    for msg in messages:
        author    = msg.author
        is_bot    = author.bot
        bot_cls   = " bot-tag" if is_bot else ""
        ts        = msg.created_at.astimezone(timezone.utc)
        ts_str    = ts.strftime("%d/%m/%Y %H:%M")
        content   = _esc(msg.clean_content)

        attach_html = ""
        for att in msg.attachments:
            if att.content_type and att.content_type.startswith("image/"):
                attach_html += f'<img src="{_esc(att.url)}" alt="{_esc(att.filename)}">'
            else:
                attach_html += f'<a href="{_esc(att.url)}">{_esc(att.filename)}</a>'
        if attach_html:
            attach_html = f'<div class="attachments">{attach_html}</div>'

        embed_html = ""
        for emb in msg.embeds:
            title = _esc(emb.title or "")
            desc  = _esc(emb.description or "")
            colour = f"#{emb.colour.value:06x}" if emb.colour else "#5865f2"
            embed_html += (
                f'<div class="embed" style="border-left-color:{colour}">'
                f'{"<div class=\"embed-title\">" + title + "</div>" if title else ""}'
                f'{"<div class=\"embed-desc\">" + desc + "</div>" if desc else ""}'
                f"</div>"
            )

        rows.append(
            f"""<div class="message-group">
  <div class="avatar">{_avatar_html(author)}</div>
  <div class="message-body">
    <div class="message-header">
      <span class="username{bot_cls}">{_esc(author.display_name)}</span>
      <span class="timestamp">{ts_str}</span>
    </div>
    {"<div class=\"content\">" + content + "</div>" if content else ""}
    {attach_html}
    {embed_html}
  </div>
</div>"""
        )

    claimed_str = _esc(claimed_by.display_name) if claimed_by else "Unclaimed"
    msg_count   = len(messages)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Transcript — #{_esc(channel_name)}</title>
<style>{_TRANSCRIPT_CSS}</style>
</head>
<body>
<header>
  <div>
    <h1>#{_esc(channel_name)}</h1>
    <p>Los Angeles Roleplay — Ticket Transcript</p>
  </div>
  <span class="badge">#{ticket_number:04d}</span>
</header>
<div class="meta-bar">
  <span><strong>Type:</strong> {_esc(ticket_type)}</span>
  <span><strong>Opened by:</strong> {_esc(opener.display_name)} ({_esc(str(opener.id))})</span>
  <span><strong>Claimed by:</strong> {claimed_str}</span>
  <span><strong>Close reason:</strong> {_esc(close_reason)}</span>
  <span><strong>Opened:</strong> {_fmt_dt(opened_at)}</span>
  <span><strong>Closed:</strong> {_fmt_dt(closed_at)}</span>
  <span><strong>Messages:</strong> {msg_count}</span>
</div>
<main>
{"".join(rows) if rows else "<p style='color:#949ba4'>No messages captured.</p>"}
</main>
<footer>Generated by Los Angeles Roleplay Bot &middot; {_fmt_dt(closed_at)}</footer>
</body>
</html>"""

TICKET_META_FILE = Path("ticket_metadata.json")
_ticket_meta: dict[int, dict] = {}

def _load_ticket_meta():
    global _ticket_meta
    if TICKET_META_FILE.exists():
        try:
            data = json.loads(TICKET_META_FILE.read_text())
            loaded = {}
            for k, v in data.items():
                try:
                    ch_id = int(k)
                    if "opened_at" in v and isinstance(v["opened_at"], str):
                        v["opened_at"] = datetime.fromisoformat(v["opened_at"])
                    loaded[ch_id] = v
                except Exception as e:
                    log.error("[TICKETS] Error parsing ticket metadata item %s: %s", k, e)
            _ticket_meta = loaded
        except Exception as e:
            log.error("[TICKETS] Failed to load ticket metadata: %s", e)

def _save_ticket_meta():
    try:
        serialized = {}
        for k, v in _ticket_meta.items():
            item_copy = v.copy()
            if isinstance(item_copy.get("opened_at"), datetime):
                item_copy["opened_at"] = item_copy["opened_at"].isoformat()
            serialized[str(k)] = item_copy
        TICKET_META_FILE.write_text(json.dumps(serialized, indent=4))
    except Exception as e:
        log.error("[TICKETS] Failed to save ticket metadata: %s", e)

_load_ticket_meta()

class CloseReasonModal(discord.ui.Modal, title="Close Ticket"):
    reason = discord.ui.TextInput(
        label="Reason for closing",
        style=discord.TextStyle.paragraph,
        placeholder="Briefly describe why this ticket is being closed…",
        required=True,
        max_length=300,
    )

    def __init__(self, bot: commands.Bot):
        super().__init__(timeout=120)
        self.bot = bot

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer()
        await _close_ticket(interaction, self.bot, self.reason.value.strip())

    async def on_error(self, interaction: discord.Interaction, error: Exception):
        log.error("[TICKETS] CloseReasonModal error: %s", error, exc_info=True)
        try:
            await interaction.followup.send(
                "<:X_:1507419580283486258> Something went wrong while closing the ticket.",
                ephemeral=True,
            )
        except discord.HTTPException:
            pass

async def _close_ticket(
    interaction: discord.Interaction,
    bot: commands.Bot,
    reason: str,
) -> None:
    """Generate transcript, post it to the log channel, then delete the ticket channel."""
    channel = interaction.channel
    meta    = _ticket_meta.get(channel.id, {})
    guild   = interaction.guild

    opener     = guild.get_member(meta.get("opener_id", 0))
    claimed_id = meta.get("claimed_by_id")
    claimed_by = guild.get_member(claimed_id) if claimed_id else None
    ticket_num = meta.get("ticket_number", 0)
    ticket_type = meta.get("ticket_type", "Unknown")
    opened_at  = meta.get("opened_at", interaction.created_at)
    closed_at  = datetime.now(tz=timezone.utc)

    try:
        messages: list[discord.Message] = [
            m async for m in channel.history(limit=None, oldest_first=True)
        ]
    except discord.HTTPException:
        messages = []

    html_bytes = _build_html_transcript(
        channel_name=channel.name,
        ticket_number=ticket_num,
        ticket_type=ticket_type,
        opener=opener or interaction.user,
        claimed_by=claimed_by,
        close_reason=reason,
        opened_at=opened_at,
        closed_at=closed_at,
        messages=messages,
    ).encode("utf-8")

    file = discord.File(
        fp=__import__("io").BytesIO(html_bytes),
        filename=f"transcript-{channel.name}.html",
    )

    transcript_channel = guild.get_channel(TRANSCRIPT_CHANNEL_ID)
    transcript_msg_id: int | None = None
    if transcript_channel:
        embed = discord.Embed(
            title=f"Ticket Closed — #{ticket_num:04d}",
            colour=discord.Colour.blurple(),
            timestamp=closed_at,
        )
        embed.add_field(name="Channel",     value=channel.name,                          inline=True)
        embed.add_field(name="Type",        value=ticket_type,                           inline=True)
        embed.add_field(name="Opened by",   value=f"{opener.mention if opener else 'Unknown'}",   inline=True)
        embed.add_field(name="Claimed by",  value=f"{claimed_by.mention if claimed_by else 'Unclaimed'}", inline=True)
        embed.add_field(name="Closed by",   value=interaction.user.mention,              inline=True)
        embed.add_field(name="Messages",    value=str(len(messages)),                    inline=True)
        embed.add_field(name="Close reason", value=reason,                               inline=False)
        embed.set_footer(text="Open the attached HTML file to view the full transcript")
        try:
            transcript_msg = await transcript_channel.send(embed=embed, file=file)
            transcript_msg_id = transcript_msg.id
        except discord.HTTPException as e:
            log.warning("[TICKETS] Failed to send transcript: %s", e)
    else:
        log.warning("[TICKETS] Transcript channel %s not found", TRANSCRIPT_CHANNEL_ID)

    if opener:
        closer_name = interaction.user.display_name
        opener_name = opener.display_name
        close_date  = closed_at.strftime("%A, %B %d, %Y %I:%M %p")
        safe_reason = reason.replace("```", "'''")

        dm_components: list[dict] = [
            
            {"type": 14, "divider": True, "spacing": 1},
            {
                "type": 10,
                "content": (
                    f"**Opened**  —  <@{opener.id}>\n"
                    f"**Closed**  —  <@{interaction.user.id}>\n"
                    f"**Date**  —  {close_date}"
                ),
            },
        ]

        if transcript_channel and transcript_msg_id:
            dm_components.append({
                "type": 1,
                "components": [
                    {
                        "type": 2,
                        "style": 5,
                        "label": "View Full Transcript",
                        "url": f"https://discord.com/channels/{guild.id}/{TRANSCRIPT_CHANNEL_ID}/{transcript_msg_id}",
                    },
                ],
            })

        dm_components.extend([
            {"type": 14, "divider": True, "spacing": 1},
            {
                "type": 10,
                "content": f"**Reason**\n> {safe_reason}",
            },
            {"type": 14, "divider": True, "spacing": 1},
            
        ])

        dm_payload = {
            "flags": 32768,
            "components": [
                {
                    "type": 17,
                    "accent_color": 0x5865F2,
                    "components": dm_components,
                }
            ],
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    "https://discord.com/api/v10/users/@me/channels",
                    headers={
                        "Authorization": f"Bot {bot.http.token}",
                        "Content-Type": "application/json",
                    },
                    json={"recipient_id": opener.id},
                ) as resp:
                    dm_data = await resp.json()
                    dm_channel_id = int(dm_data.get("id", 0))

                if dm_channel_id:
                    await _rest_post(bot.http.token, dm_channel_id, dm_payload)
                    log.info("[TICKETS] Close DM sent to %s for ticket #%04d", opener, ticket_num)
        except Exception as e:
            log.warning("[TICKETS] Could not DM opener %s: %s", opener, e)

    try:
        await channel.send(
            f"<:X_:1507419580283486258> Ticket closed by {interaction.user.mention} "
            f"— **{reason}**\nThis channel will be deleted in **5 seconds**."
        )
    except discord.HTTPException:
        pass

    log.info("[TICKETS] #%s closed by %s — %s", channel.name, interaction.user, reason)
    await asyncio.sleep(5)
    try:
        await channel.delete(reason=f"Ticket closed by {interaction.user} ({interaction.user.id}) — {reason}")
    except discord.HTTPException as e:
        log.warning("[TICKETS] Failed to delete #%s: %s", channel.name, e)
    finally:
        _ticket_meta.pop(channel.id, None)
        _save_ticket_meta()

async def _send_ticket_message(
    token: str,
    channel: discord.TextChannel,
    opener: discord.Member,
    ping_role_id: int,
    type_label: str,
    ticket_number: int,
    inquiry: str,
) -> None:
    safe_inquiry = inquiry.replace("```", "'''")
    payload = {
        "flags": 32768,
        "components": [
            {
                "type": 17,
                "components": [
                    {"type": 12, "items": [{"media": {"url": PANEL_BANNER}}]},
                    {"type": 14, "divider": True, "spacing": 1},
                    {
                        "type": 10,
                        "content": (
                            f"<a:catwave:1508160806250876968> **Hello, <@{opener.id}>!**\n"
                            f"-# <@&{ping_role_id}>\n"
                            f"> Thank you for creating a ticket with <:lancrp:1507495868482191411> **Los Angeles Roleplay**, one of our **{type_label}** members will be with you shortly. Please do not ping any staff members unless the ticket has had no response for more than **12 Hours**.\n"
                            f"## <:CC_Link:1507419657223667802> **Information**\n"
                            f"> **User:** <@{opener.id}>\n"
                            f"> **Inquiry:**\n"
                            f"> ```{safe_inquiry}```"
                        )
                    },
                    {
                        "type": 9,
                        "components": [{"type": 10, "content": "-# Use the buttons to claim or close this ticket."}],
                        "accessory": {"type": 2, "style": 2, "label": "Claim", "custom_id": "ticket_claim"}
                    },
                    {
                        "type": 9,
                        "components": [{"type": 10, "content": "-# Close this ticket when resolved."}],
                        "accessory": {"type": 2, "style": 4, "label": "Close", "custom_id": "ticket_close"}
                    },
                    {"type": 14, "divider": True, "spacing": 1},
                    {"type": 12, "items": [{"media": {"url": FOOTER_BANNER}}]}
                ],
            }
        ],
    }
    await _rest_post(token, channel.id, payload)

async def _send_report_ticket_message(
    token: str,
    channel: discord.TextChannel,
    opener: discord.Member,
    ping_role_id: int,
    reported_user: discord.Member | discord.User,
    inquiry: str,
) -> None:
    safe_inquiry = inquiry.replace("```", "'''")
    payload = {
        "flags": 32768,
        "content": f"<@&{ping_role_id}> | {opener.mention}",
        "components": [
            {
                "type": 17,
                "components": [
                    {"type": 12, "items": [{"media": {"url": PANEL_BANNER}}]},
                    {"type": 14, "divider": True, "spacing": 1},
                    {
                        "type": 10,
                        "content": (
                            f"## <:lancrp:1507495868482191411> **High Rank Report**\n\n"
                            f"**Reporter:** {opener.mention}\n"
                            f"**Reported Member:** {reported_user.mention}\n\n"
                            f"**Reason for Report:**\n> {safe_inquiry}\n\n"
                            f"⚠️ **ACTION REQUIRED:** Please upload your clip/video evidence into this channel immediately. A Senior High Rank will review your report shortly."
                        )
                    },
                    {"type": 14, "divider": True, "spacing": 1},
                    {"type": 12, "items": [{"media": {"url": FOOTER_BANNER}}]}
                ]
            },
            {
                "type": 1,
                "components": [
                    {
                        "type": 2,
                        "style": 4,
                        "label": "Close Ticket",
                        "custom_id": "close_ticket",
                        "emoji": {"id": "1507419580283486258", "name": "X_"}
                    }
                ]
            }
        ]
    }
    await _rest_post(token, channel.id, payload)

class ReportHRModal(discord.ui.Modal, title="Report High Rank"):
    inquiry = discord.ui.TextInput(
        label="Reason for report",
        style=discord.TextStyle.paragraph,
        placeholder="Why are you reporting this member?",
        required=True,
    )
    rules_confirmed = discord.ui.TextInput(
        label="Do you have clip evidence ready?",
        placeholder="Yes",
        required=True,
        max_length=10,
    )

    def __init__(self, reported_user: discord.Member | discord.User, bot: commands.Bot):
        super().__init__(timeout=None)
        self.reported_user = reported_user
        self.bot = bot

    async def on_submit(self, interaction: discord.Interaction):
        if self.rules_confirmed.value.strip().lower() not in ("yes", "y", "yeah", "yep", "true"):
            return await interaction.response.send_message(
                "<:X_:1507419580283486258> You must have clip evidence to report a high rank. Please answer **Yes**.",
                ephemeral=True
            )
        
        await interaction.response.defer(ephemeral=True)

        guild        = interaction.guild
        opener       = interaction.user
        category_id  = SHR_CATEGORY_ID
        ping_role_id = HR_ROLE_ID
        type_label   = "HR Report"

        category = guild.get_channel(category_id)
        if category:
            for ch in category.text_channels:
                meta = _ticket_meta.get(ch.id)
                if meta and meta.get("opener_id") == opener.id:
                    await interaction.followup.send(
                        f"<:X_:1507419580283486258> You already have an open ticket: {ch.mention}\n"
                        "Please use that ticket or ask staff to close it first.",
                        ephemeral=True,
                    )
                    return

        ticket_number = _next_ticket_number()
        ping_role = guild.get_role(ping_role_id)
        safe_name = (
            __import__('re').sub(r"[^a-z0-9]", "-", opener.display_name.lower())[:16].strip("-") or "user"
        )
        channel_name = f"ticket-{ticket_number:04d}-{safe_name}"

        overwrites: dict = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            guild.me: discord.PermissionOverwrite(
                view_channel=True, send_messages=True,
                read_message_history=True, manage_channels=True, manage_messages=True,
            ),
            opener: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True,
            ),
        }
        if ping_role:
            overwrites[ping_role] = discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True,
            )

        channel = await guild.create_text_channel(
            name=channel_name,
            category=category,
            overwrites=overwrites,
            topic=f"Ticket #{ticket_number:04d} | {type_label} | {opener} ({opener.id})",
            reason=f"Ticket #{ticket_number:04d} opened by {opener} ({opener.id})",
        )

        _ticket_meta[channel.id] = {
            "opener_id":     opener.id,
            "ticket_type":   type_label,
            "ticket_number": ticket_number,
            "claimed_by_id": None,
            "opened_at":     datetime.now(tz=timezone.utc),
            "ai_active":     False,
            "inquiry":       self.inquiry.value,
        }
        _save_ticket_meta()

        await _send_report_ticket_message(
            self.bot.http.token, channel, opener, ping_role_id,
            self.reported_user, self.inquiry.value
        )

        await interaction.followup.send(
            f"<:check_mark:1507419575371956295> Your report ticket has been opened: {channel.mention}",
            ephemeral=True,
        )
        log.info("[TICKETS] %s opened HR Report ticket #%04d → #%s", opener, ticket_number, channel.name)

class ReportHRUserSelectView(discord.ui.View):
    def __init__(self, bot: commands.Bot):
        super().__init__(timeout=120)
        self.bot = bot

    @discord.ui.select(
        cls=discord.ui.UserSelect,
        placeholder="Select the high rank you are reporting...",
        min_values=1,
        max_values=1,
        row=0
    )
    async def select_user(self, interaction: discord.Interaction, select: discord.ui.UserSelect):
        selected_user = select.values[0]
        await interaction.response.send_modal(ReportHRModal(selected_user, self.bot))

    @discord.ui.button(label="Skip & Open Ticket", style=discord.ButtonStyle.secondary, row=1)
    async def skip_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(TicketModal("shr", self.bot))

class TicketModal(discord.ui.Modal):
    inquiry = discord.ui.TextInput(
        label="What is your inquiry? (briefly)",
        style=discord.TextStyle.paragraph,
        placeholder="Type your inquiry here…",
        required=True,
        max_length=500,
    )
    rules_confirmed = discord.ui.TextInput(
        label="Have you read our ticket regulations?",
        style=discord.TextStyle.short,
        placeholder="Yes / No",
        required=True,
        max_length=10,
    )

    def __init__(self, ticket_type: str, bot: commands.Bot):
        title = "General Support" if ticket_type == "general" else "SHR Support"
        super().__init__(title=title, timeout=None)
        self.ticket_type = ticket_type
        self.bot = bot

    async def on_submit(self, interaction: discord.Interaction):
        if self.rules_confirmed.value.strip().lower() not in ("yes", "y", "yeah", "yep", "true"):
            return await interaction.response.send_message(
                "<:X_:1507419580283486258> You must read and agree to the ticket regulations to open a ticket. Please answer **Yes**.",
                ephemeral=True
            )
        
        await interaction.response.defer(ephemeral=True)

        guild        = interaction.guild
        opener       = interaction.user
        is_general   = self.ticket_type == "general"
        category_id  = GENERAL_CATEGORY_ID if is_general else SHR_CATEGORY_ID
        ping_role_id = SUPPORT_ROLE_ID     if is_general else HR_ROLE_ID
        type_label   = "General Support"  if is_general else "SHR Support"

        category = guild.get_channel(category_id)
        if category:
            for ch in category.text_channels:
                meta = _ticket_meta.get(ch.id)
                if meta and meta.get("opener_id") == opener.id:
                    await interaction.followup.send(
                        f"<:X_:1507419580283486258> You already have an open ticket: {ch.mention}\n"
                        "Please use that ticket or ask staff to close it first.",
                        ephemeral=True,
                    )
                    return

        ticket_number = _next_ticket_number()

        ping_role = guild.get_role(ping_role_id)
        safe_name = (
            re.sub(r"[^a-z0-9]", "-", opener.display_name.lower())[:16].strip("-") or "user"
        )
        channel_name = f"ticket-{ticket_number:04d}-{safe_name}"

        overwrites: dict = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            guild.me: discord.PermissionOverwrite(
                view_channel=True, send_messages=True,
                read_message_history=True, manage_channels=True, manage_messages=True,
            ),
            opener: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True,
            ),
        }
        if ping_role:
            overwrites[ping_role] = discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True,
            )

        channel = await guild.create_text_channel(
            name=channel_name,
            category=category,
            overwrites=overwrites,
            topic=f"Ticket #{ticket_number:04d} | {type_label} | {opener} ({opener.id})",
            reason=f"Ticket #{ticket_number:04d} opened by {opener} ({opener.id})",
        )

        _ticket_meta[channel.id] = {
            "opener_id":     opener.id,
            "ticket_type":   type_label,
            "ticket_number": ticket_number,
            "claimed_by_id": None,
            "opened_at":     datetime.now(tz=timezone.utc),
            "ai_active":     True,
            "inquiry":       self.inquiry.value,
        }
        _save_ticket_meta()

        await _send_ticket_message(
            self.bot.http.token, channel, opener, ping_role_id,
            type_label, ticket_number, self.inquiry.value,
        )

        await interaction.followup.send(
            f"<:check_mark:1507419575371956295> Your ticket has been opened: {channel.mention}",
            ephemeral=True,
        )
        log.info("[TICKETS] %s opened %s ticket #%04d → #%s", opener, type_label, ticket_number, channel.name)

        async def send_groq_response():
            groq_key = os.environ.get("GROQ")
            if not groq_key:
                return
            
            async with channel.typing():
                messages = [{"role": "user", "content": self.inquiry.value}]
                answer = await _get_groq_chat(messages, groq_key)
                if answer:
                    is_hr_ping = "[PING_HR]" in answer
                    if is_hr_ping:
                        answer = answer.replace("[PING_HR]", "").strip()
                        _ticket_meta[channel.id]["ai_active"] = False
                        _save_ticket_meta()
                    
                    try:
                        await channel.send(content=answer)
                        if is_hr_ping:
                            role_id = HR_ROLE_ID if type_label == "SHR Support" else SUPPORT_ROLE_ID
                            await channel.send(f"<@&{role_id}> The AI has escalated this ticket and requires human attention!")
                    except discord.HTTPException:
                        pass
        
        self.bot.loop.create_task(send_groq_response())

    async def on_error(self, interaction: discord.Interaction, error: Exception):
        log.error("[TICKETS] TicketModal error: %s", error, exc_info=True)
        try:
            await interaction.followup.send(
                "<:X_:1507419580283486258> Something went wrong while opening your ticket. Please try again.",
                ephemeral=True,
            )
        except discord.HTTPException:
            pass

class TicketPanelView(discord.ui.View):
    """Interactive components on the public ticket panel."""

    def __init__(self, bot: commands.Bot):
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.button(
        label="Ticket Regulations",
        style=discord.ButtonStyle.grey,
        custom_id="ticket_rules_btn",
        emoji=discord.PartialEmoji(id=1507419716871000134, name="folder"),
    )
    async def btn_rules(self, interaction: discord.Interaction, _: discord.ui.Button):
        payload = {
            "flags": 32768 | 64,
            "components": [
                {
                    "type": 17,
                    "components": [
                        {"type": 12, "items": [{"media": {"url": PANEL_BANNER}}]},
                        {"type": 14, "divider": True, "spacing": 2},
                        {"type": 10, "content": "# <:lancrp:1507495868482191411> **Ticket Regulations**\n\n" + TICKET_RULES},
                        {"type": 14, "divider": True, "spacing": 2},
                        {"type": 12, "items": [{"media": {"url": FOOTER_BANNER}}]}

                    ]
                }
            ]
        }
        token = self.bot.http.token
        async with aiohttp.ClientSession() as session:
            await session.post(
                f"https://discord.com/api/v10/interactions/{interaction.id}/{interaction.token}/callback",
                headers={"Authorization": f"Bot {token}", "Content-Type": "application/json"},
                json={"type": 4, "data": payload}
            )
        try:
            interaction.response._response_type = 4
        except AttributeError:
            pass
        
        try:
            interaction.response._responded = True
        except AttributeError:
            pass

    @discord.ui.select(
        custom_id="ticket_type_select",
        placeholder="Select a ticket type to open…",
        min_values=1,
        max_values=1,
        options=[
            discord.SelectOption(
                label="General Support",
                value="general",
                description="Questions and general inquiries",
                emoji=discord.PartialEmoji(id=1507419716871000134, name="folder"),
            ),
            discord.SelectOption(
                label="SHR Support",
                value="shr",
                description="Matters requiring senior high rank attention",
                emoji=discord.PartialEmoji(id=1507419697115693098, name="shield"),
            ),
        ],
    )
    async def select_type(self, interaction: discord.Interaction, select: discord.ui.Select):
        val = select.values[0]
        if val == "shr":
            await interaction.response.send_message(
                "Are you reporting a High Rank? Select them from the dropdown below.\nIf this is a general SHR inquiry, click 'Skip & Open Ticket'.",
                view=ReportHRUserSelectView(self.bot),
                ephemeral=True
            )
        else:
            await interaction.response.send_modal(TicketModal(val, self.bot))

class TicketControlView(discord.ui.View):
    """Claim / Close buttons inside each ticket channel. Survives bot restarts."""

    def __init__(self, bot: commands.Bot):
        super().__init__(timeout=None)
        self.bot = bot

    @discord.ui.button(
        label="Claim",
        style=discord.ButtonStyle.green,
        custom_id="ticket_claim",
        emoji=discord.PartialEmoji(id=1507419575371956295, name="check_mark"),
    )
    async def btn_claim(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not any(r.id in [1507418641099001911, 1507418684489076787] for r in interaction.user.roles):
            return await interaction.response.send_message("<:X_:1507419580283486258> You do not have permission to claim tickets.", ephemeral=True)

        channel = interaction.channel
        meta    = _ticket_meta.get(channel.id)

        already_claimed_id = meta.get("claimed_by_id") if meta else None

        if already_claimed_id == interaction.user.id:
            if meta:
                meta["claimed_by_id"] = None
                _save_ticket_meta()
            await interaction.response.send_message(
                f"<:X_:1507419580283486258> {interaction.user.mention} has **unclaimed** this ticket.",
            )
            log.info("[TICKETS] #%s unclaimed by %s", channel.name, interaction.user)
            return

        if already_claimed_id:
            claimer = interaction.guild.get_member(already_claimed_id)
            name    = claimer.display_name if claimer else f"<@{already_claimed_id}>"
            await interaction.response.send_message(
                f"<:X_:1507419580283486258> This ticket is already claimed by **{name}**.",
                ephemeral=True,
            )
            return

        if meta:
            meta["claimed_by_id"] = interaction.user.id
            _save_ticket_meta()
        await interaction.response.send_message(
            f"<:check_mark:1507419575371956295> {interaction.user.mention} has **claimed** this ticket. "
            "Click **Claim** again to unclaim.",
        )
        log.info("[TICKETS] #%s claimed by %s", channel.name, interaction.user)

    @discord.ui.button(
        label="Close",
        style=discord.ButtonStyle.red,
        custom_id="ticket_close",
        emoji=discord.PartialEmoji(id=1507419580283486258, name="X_"),
    )
    async def btn_close(self, interaction: discord.Interaction, _: discord.ui.Button):
        await interaction.response.send_modal(CloseReasonModal(self.bot))

class Tickets(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        bot.add_view(TicketPanelView(bot))
        bot.add_view(TicketControlView(bot))
        
        self.ctx_menu = app_commands.ContextMenu(
            name="Train AI",
            callback=self.train_ai_context_menu,
        )
        self.bot.tree.add_command(self.ctx_menu)

    async def cog_load(self):
        self.bot.loop.create_task(self.restore_active_tickets())

    async def restore_active_tickets(self):
        await self.bot.wait_until_ready()
        
        categories = [GENERAL_CATEGORY_ID, SHR_CATEGORY_ID]
        restored_count = 0
        topic_pattern = re.compile(r"Ticket #(\d+) \| ([^|]+) \| (.*) \((\d+)\)")
        
        for category_id in categories:
            category = self.bot.get_channel(category_id)
            if not category and category_id:
                try:
                    category = await self.bot.fetch_channel(category_id)
                except discord.HTTPException:
                    continue
            
            if not isinstance(category, discord.CategoryChannel):
                continue
                
            for channel in category.text_channels:
                if channel.id in _ticket_meta:
                    continue
                
                topic = channel.topic
                if not topic:
                    continue
                    
                match = topic_pattern.search(topic)
                if match:
                    try:
                        ticket_num = int(match.group(1))
                        ticket_type = match.group(2).strip()
                        opener_id = int(match.group(4))
                        
                        _ticket_meta[channel.id] = {
                            "opener_id":     opener_id,
                            "ticket_type":   ticket_type,
                            "ticket_number": ticket_num,
                            "claimed_by_id": None,
                            "opened_at":     channel.created_at,
                            "ai_active":     False,
                            "inquiry":       "Restored from active channel topic",
                        }
                        restored_count += 1
                    except Exception as e:
                        log.error("[TICKETS] Failed to reconstruct ticket metadata for channel %s: %s", channel.name, e)
                        
        if restored_count > 0:
            log.info("[TICKETS] Reconstructed metadata for %d active ticket channels", restored_count)
            _save_ticket_meta()

    async def cog_unload(self) -> None:
        self.bot.tree.remove_command(self.ctx_menu.name, type=self.ctx_menu.type)

    @app_commands.default_permissions(manage_messages=True)
    async def train_ai_context_menu(self, interaction: discord.Interaction, message: discord.Message):
        if not message.content:
            return await interaction.response.send_message("<:X_:1507419580283486258> This message has no text to learn from.", ephemeral=True)
            
        topic = message.content[:50] + "..." if len(message.content) > 50 else message.content
        _ai_knowledge[topic] = message.content
        _save_knowledge()
        await interaction.response.send_message(f"<:check_mark:1507419575371956295> The AI has learned this response:\n> {topic}", ephemeral=True)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot:
            return
        
        meta = _ticket_meta.get(message.channel.id)
        if not meta or not meta.get("ai_active", False):
            return
            
        if meta.get("claimed_by_id") or message.author.id != meta["opener_id"]:
            meta["ai_active"] = False
            _save_ticket_meta()
            return
            
        groq_key = os.environ.get("GROQ")
        if not groq_key:
            return
            
        messages_payload = [{"role": "user", "content": meta.get("inquiry", "")}]
        
        try:
            channel_msgs = [m async for m in message.channel.history(limit=15, oldest_first=False)]
        except discord.HTTPException as e:
            log.warning("[TICKETS] Failed to fetch channel history: %s", e)
            return
            
        channel_msgs.reverse()
        
        for msg in channel_msgs:
            if msg.author.id == self.bot.user.id:
                if msg.content and not msg.embeds and not msg.content.startswith("<"):
                    messages_payload.append({"role": "assistant", "content": msg.clean_content.replace("*Would you like to continue with AI support or wait for a human?*", "")})
            elif msg.author.id == meta["opener_id"]:
                if msg.content:
                    messages_payload.append({"role": "user", "content": msg.clean_content})
                    
        async with message.channel.typing():
            answer = await _get_groq_chat(messages_payload, groq_key)
            if answer:
                is_hr_ping = "[PING_HR]" in answer
                if is_hr_ping:
                    answer = answer.replace("[PING_HR]", "").strip()
                    meta["ai_active"] = False
                    _save_ticket_meta()
                    
                await message.channel.send(answer)
                
                if is_hr_ping:
                    role_id = HR_ROLE_ID if meta.get("ticket_type") == "SHR Support" else SUPPORT_ROLE_ID
                    await message.channel.send(f"<@&{role_id}> The AI has escalated this ticket and requires human attention!")

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        channels_to_close = []
        for channel_id, meta in list(_ticket_meta.items()):
            if meta.get("opener_id") == member.id:
                channel = member.guild.get_channel(channel_id)
                if channel:
                    channels_to_close.append(channel)
                else:
                    _ticket_meta.pop(channel_id, None)
                    _save_ticket_meta()
                    
        for ch in channels_to_close:
            class _FakeInteraction:
                guild = member.guild
                channel = ch
                user = member.guild.me
                created_at = discord.utils.utcnow()
                
            try:
                await _close_ticket(_FakeInteraction(), self.bot, "Ticket opener left the server")
            except Exception as e:
                log.error("[TICKETS] Failed to auto-close ticket %s for %s: %s", ch.name, member, e)

    ticket_group = app_commands.Group(name="ticket", description="Ticket commands")

    @ticket_group.command(name="learn", description="Teach the AI a new rule or answer (Staff Only)")
    @app_commands.describe(topic="The topic or question", answer="The correct answer or rule")
    @app_commands.default_permissions(manage_messages=True)
    async def ticket_learn(self, interaction: discord.Interaction, topic: str, answer: str):
        _ai_knowledge[topic] = answer
        _save_knowledge()
        await interaction.response.send_message(f"<:check_mark:1507419575371956295> The AI has learned:\n**Topic:** {topic}\n**Answer:** {answer}", ephemeral=True)

    @ticket_group.command(name="add", description="Add a member to this ticket")
    @app_commands.describe(member="The member to add")
    async def ticket_add(self, interaction: discord.Interaction, member: discord.Member):
        meta = _ticket_meta.get(interaction.channel_id)
        if not meta:
            return await interaction.response.send_message("<:X_:1507419580283486258> This is not a valid ticket channel.", ephemeral=True)
        
        await interaction.channel.set_permissions(member, read_messages=True, send_messages=True)
        await interaction.response.send_message(f"<:check_mark:1507419575371956295> Successfully added {member.mention} to the ticket.")

    @ticket_group.command(name="close", description="Close this ticket")
    async def ticket_close(self, interaction: discord.Interaction):
        meta = _ticket_meta.get(interaction.channel_id)
        if not meta:
            return await interaction.response.send_message("<:X_:1507419580283486258> This is not a valid ticket channel.", ephemeral=True)
        
        await interaction.response.send_modal(CloseReasonModal(self.bot))

    @commands.command(name="ticketpanel", aliases=["tp"])
    @commands.has_permissions(manage_messages=True)
    async def cmd_ticketpanel(self, ctx: commands.Context):
        """Post the ticket panel using Discord Components v2."""
        payload = {
            "flags": 32768,
            "components": [
                {
                    "type": 17,
                    "components": [
                        
                        {"type": 12, "items": [{"media": {"url": PANEL_BANNER}}]},
                        {"type": 14, "divider": True, "spacing": 1},
                        {"type": 10, "content": PANEL_DESCRIPTION},
                        {"type": 14, "divider": True, "spacing": 1},
                        {
                            "type": 1,
                            "components": [
                                {
                                    "type": 2,
                                    "style": 2,
                                    "label": "Ticket Rules",
                                    "custom_id": "ticket_rules_btn",
                                    "emoji": {"id": "1507419716871000134", "name": "folder"},
                                }
                            ],
                        },
                        {
                            "type": 1,
                            "components": [
                                {
                                    "type": 3,
                                    "custom_id": "ticket_type_select",
                                    "placeholder": "Select a ticket type to open…",
                                    "min_values": 1,
                                    "max_values": 1,
                                    "options": [
                                        {
                                            "label": "General Support",
                                            "value": "general",
                                            "description": "Questions and general inquiries",
                                            "emoji": {"id": "1507419716871000134", "name": "folder"},
                                        },
                                        {
                                            "label": "SHR Support",
                                            "value": "shr",
                                            "description": "Matters requiring senior high rank attention",
                                            "emoji": {"id": "1507419697115693098", "name": "shield"},
                                        },
                                    ],
                                }
                            ],
                        },
                        {"type": 14, "divider": True, "spacing": 1},
                        
                    ],
                }
            ],
        }

        async with aiohttp.ClientSession() as session:
            resp = await session.post(
                f"https://discord.com/api/v10/channels/{ctx.channel.id}/messages",
                headers={
                    "Authorization": f"Bot {ctx.bot.http.token}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            if not resp.ok:
                log.warning("[TICKETS] Panel post failed %s: %s", resp.status, await resp.text())
            else:
                log.info("[TICKETS] Panel posted by %s", ctx.author)

        try:
            await ctx.message.delete()
        except discord.Forbidden:
            pass

    @commands.command(name="close", aliases=["ct", "closeticket"])
    async def cmd_close(self, ctx: commands.Context, *, reason: str = "Closed by user"):
        """Force-close the current ticket channel and save a transcript."""
        meta = _ticket_meta.get(ctx.channel.id)
        if not meta:
            await ctx.reply(
                "<:X_:1507419580283486258> This channel is not a tracked ticket.",
                ephemeral=True,
            )
            return

        is_opener = meta.get("opener_id") == ctx.author.id
        is_staff = ctx.author.guild_permissions.administrator or any(
            r.id in TICKET_STAFF_ROLES for r in getattr(ctx.author, "roles", [])
        )

        if not (is_opener or is_staff):
            await ctx.reply("<:X_:1507419580283486258> You do not have permission to close this ticket.", ephemeral=True)
            return

        class _FakeInteraction:
            guild   = ctx.guild
            channel = ctx.channel
            user    = ctx.author
            created_at = discord.utils.utcnow()

        await _close_ticket(_FakeInteraction(), self.bot, reason)  # type: ignore[arg-type]

    @commands.command(name="rename")
    @ticket_staff()
    async def cmd_rename(self, ctx: commands.Context, *, new_name: str):
        """Change the name of the ticket channel."""
        if ctx.channel.id not in _ticket_meta:
            return await ctx.send("<:X_:1507419580283486258> This channel is not a tracked ticket.")
        
        safe_name = new_name.replace(" ", "-").lower()
        await ctx.channel.edit(name=safe_name)
        await ctx.send(f"<:check_mark:1507419575371956295> Ticket channel renamed to **{safe_name}**.")

    @commands.command(name="add")
    @ticket_staff()
    async def cmd_add(self, ctx: commands.Context, target: discord.Role | discord.Member):
        """Add a role or user to the ticket."""
        if ctx.channel.id not in _ticket_meta:
            return await ctx.send("<:X_:1507419580283486258> This channel is not a tracked ticket.")
            
        await ctx.channel.set_permissions(target, view_channel=True, read_message_history=True, send_messages=True)
        await ctx.send(f"<:check_mark:1507419575371956295> Successfully added {target.mention} to the ticket.")

    @commands.command(name="remove")
    @ticket_staff()
    async def cmd_remove(self, ctx: commands.Context, target: discord.Role | discord.Member):
        """Remove a role or user from the ticket."""
        if ctx.channel.id not in _ticket_meta:
            return await ctx.send("<:X_:1507419580283486258> This channel is not a tracked ticket.")
            
        await ctx.channel.set_permissions(target, overwrite=None)
        await ctx.send(f"<:check_mark:1507419575371956295> Successfully removed {target.mention} from the ticket.")

async def setup(bot: commands.Bot):
    await bot.add_cog(Tickets(bot))