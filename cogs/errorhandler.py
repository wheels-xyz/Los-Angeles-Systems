import difflib
import logging
import traceback
import sys
from typing import Any

import aiohttp
import discord
from discord.ext import commands

log = logging.getLogger("florida-errorhandler")

E_WARNING    = "<:warning:1507419751075283005>"
E_XMARK      = "<:X_:1507419580283486258>"
E_QUESTION   = "<:question:1507419731097813002>"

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
                log.warning("[ERROR_HANDLER] POST failed %s: %s", resp.status, data)
            return data

class ErrorHandler(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_command_error(self, ctx: commands.Context, error: commands.CommandError):
        if hasattr(ctx.command, 'on_error'):
            return

        cog = ctx.cog
        if cog:
            if cog._get_overridden_method(cog.cog_command_error) is not None:
                return

        ignored = (commands.CommandNotFound, )
        
        error = getattr(error, 'original', error)

        if isinstance(error, commands.CommandNotFound):
            cmd_name = ctx.invoked_with
            if not cmd_name:
                return
                
            all_commands = []
            for c in self.bot.commands:
                all_commands.append(c.name)
                all_commands.extend(c.aliases)
                
            matches = difflib.get_close_matches(cmd_name, all_commands, n=1, cutoff=0.5)
            if matches:
                suggestion = matches[0]
                payload = _v2(
                    _container(
                        _text(f"## {E_QUESTION} Command Not Found"),
                        _sep(),
                        _text(f"Command `{cmd_name}` does not exist. Did you mean **`{ctx.prefix}{suggestion}`**?")
                    )
                )
                await _rest_post(self.bot.http.token, ctx.channel.id, payload)
            return

        elif isinstance(error, commands.DisabledCommand):
            payload = _v2(
                _container(
                    _text(f"## {E_WARNING} Command Disabled"),
                    _sep(),
                    _text(f"{ctx.command} has been disabled.")
                )
            )
            await _rest_post(self.bot.http.token, ctx.channel.id, payload)

        elif isinstance(error, commands.NoPrivateMessage):
            try:
                await ctx.author.send(f"{E_XMARK} {ctx.command} can not be used in Private Messages.")
            except discord.HTTPException:
                pass

        elif isinstance(error, commands.MissingRequiredArgument):
            payload = _v2(
                _container(
                    _text(f"## {E_WARNING} Missing Argument"),
                    _sep(),
                    _text(f"You are missing the **`{error.param.name}`** argument.\nCorrect usage: `{ctx.prefix}{ctx.command.name} {ctx.command.signature}`")
                )
            )
            await _rest_post(self.bot.http.token, ctx.channel.id, payload)

        elif isinstance(error, commands.MissingPermissions):
            perms = ", ".join(error.missing_permissions)
            payload = _v2(
                _container(
                    _text(f"## {E_XMARK} Missing Permissions"),
                    _sep(),
                    _text(f"You don't have the required permissions to run this command: **{perms}**")
                )
            )
            await _rest_post(self.bot.http.token, ctx.channel.id, payload)
            
        elif isinstance(error, commands.BotMissingPermissions):
            perms = ", ".join(error.missing_permissions)
            payload = _v2(
                _container(
                    _text(f"## {E_XMARK} Bot Missing Permissions"),
                    _sep(),
                    _text(f"I don't have the required permissions to run this command: **{perms}**")
                )
            )
            await _rest_post(self.bot.http.token, ctx.channel.id, payload)

        elif isinstance(error, commands.CommandOnCooldown):
            payload = _v2(
                _container(
                    _text(f"## {E_WARNING} Command on Cooldown"),
                    _sep(),
                    _text(f"Please wait **{error.retry_after:.2f}s** before using this command again.")
                )
            )
            await _rest_post(self.bot.http.token, ctx.channel.id, payload)

        else:
            print('Ignoring exception in command {}:'.format(ctx.command), file=sys.stderr)
            traceback.print_exception(type(error), error, error.__traceback__, file=sys.stderr)

async def setup(bot: commands.Bot):
    await bot.add_cog(ErrorHandler(bot))
