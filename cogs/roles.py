import discord
from discord.ext import commands
from discord import app_commands

E_SUCCESS   = "<:success:1507419575371956295>"
E_XMARK     = "<:X_:1507419580283486258>"
E_WARNING   = "<:warning:1507419751075283005>"

HIGH_RANK_ROLES = [
    1507418641099001911,
    1508125208798691378,
    1508125211168608338,
    1508125219381051453
]

def is_high_rank():
    def predicate(ctx: commands.Context):
        if not ctx.guild:
            return False
        if ctx.author.guild_permissions.manage_roles:
            return True
        if any(role.id in HIGH_RANK_ROLES for role in ctx.author.roles):
            return True
        return False
    return commands.check(predicate)

class Roles(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_command_error(self, ctx: commands.Context, error: Exception):
        if isinstance(error, commands.CheckFailure):
            if ctx.interaction:
                await ctx.send(f"{E_XMARK} You do not have permission to use this command.", ephemeral=True)
            else:
                msg = await ctx.send(f"{E_XMARK} You do not have permission to use this command.")
                await msg.delete(delay=5)
        elif isinstance(error, commands.MissingRequiredArgument):
            await ctx.send(f"{E_WARNING} Missing required argument: `{error.param.name}`")
        elif isinstance(error, commands.BadArgument):
            await ctx.send(f"{E_WARNING} Bad argument provided: {error}")
        elif isinstance(error, commands.RoleNotFound):
            await ctx.send(f"{E_XMARK} Role not found. Please provide a valid role.")
        elif isinstance(error, commands.MemberNotFound):
            await ctx.send(f"{E_XMARK} Member not found. Please provide a valid member.")
        else:
            await ctx.send(f"{E_XMARK} An error occurred: {error}")

    @commands.hybrid_group(name="role", fallback="add", invoke_without_command=True, description="Add a role to a user.")
    @app_commands.describe(role="The role to add", member="The member to add the role to")
    @is_high_rank()
    async def role(self, ctx: commands.Context, role: discord.Role, *, member: discord.Member):
        """Add a role to a user."""
        if ctx.author.id != ctx.guild.owner_id:
            if role.position >= ctx.author.top_role.position:
                return await ctx.send(f"{E_WARNING} You cannot manage a role higher or equal to your top role.", ephemeral=True)
            if member.id != ctx.author.id and member.top_role.position >= ctx.author.top_role.position:
                return await ctx.send(f"{E_WARNING} You cannot manage roles for a user with a role equal to or higher than your top role.", ephemeral=True)

        if role.position >= ctx.guild.me.top_role.position:
            return await ctx.send(f"{E_WARNING} I cannot manage this role because it is higher or equal to my top role.", ephemeral=True)
            
        await ctx.defer(ephemeral=False)
        try:
            await member.add_roles(role, reason=f"Role added by {ctx.author}")
            await ctx.send(f"{E_SUCCESS} Successfully added the role {role.mention} to {member.mention}.")
        except discord.Forbidden:
            await ctx.send(f"{E_XMARK} I do not have permission to add roles.")
        except Exception as e:
            await ctx.send(f"{E_XMARK} Failed to add role: {e}")

    @role.command(name="remove", description="Remove a role from a user.")
    @app_commands.describe(role="The role to remove", member="The member to remove the role from")
    @is_high_rank()
    async def role_remove(self, ctx: commands.Context, role: discord.Role, *, member: discord.Member):
        """Remove a role from a user."""
        if ctx.author.id != ctx.guild.owner_id:
            if role.position >= ctx.author.top_role.position:
                return await ctx.send(f"{E_WARNING} You cannot manage a role higher or equal to your top role.", ephemeral=True)
            if member.id != ctx.author.id and member.top_role.position >= ctx.author.top_role.position:
                return await ctx.send(f"{E_WARNING} You cannot manage roles for a user with a role equal to or higher than your top role.", ephemeral=True)

        if role.position >= ctx.guild.me.top_role.position:
            return await ctx.send(f"{E_WARNING} I cannot manage this role because it is higher or equal to my top role.", ephemeral=True)
            
        await ctx.defer(ephemeral=False)
        try:
            await member.remove_roles(role, reason=f"Role removed by {ctx.author}")
            await ctx.send(f"{E_SUCCESS} Successfully removed the role {role.mention} from {member.mention}.")
        except discord.Forbidden:
            await ctx.send(f"{E_XMARK} I do not have permission to remove roles.")
        except Exception as e:
            await ctx.send(f"{E_XMARK} Failed to remove role: {e}")

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Roles(bot))
