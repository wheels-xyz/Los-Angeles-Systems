import discord
from discord.ext import commands
import logging

log = logging.getLogger("dmtrainee")

class DMTrainee(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="dmtrainne", aliases=["dmtrainee"])
    @commands.has_permissions(administrator=True)
    async def dm_trainee(self, ctx: commands.Context):
        await ctx.send(f"{ctx.author.mention} Starting process to graduate and DM all trainees... This might take a moment.")
        
        trainee_role_id = 1507418677333725244
        staff_role_ids = [
            1507418670648000602,
            1507418672577384460,
            1507418682597572718
        ]
        
        guild = ctx.guild
        if not guild:
            return
            
        trainee_role = guild.get_role(trainee_role_id)
        if not trainee_role:
            await ctx.send(f"Could not find the trainee role with ID `{trainee_role_id}`. Please check if the ID is correct.")
            return
            
        staff_roles = []
        for rid in staff_role_ids:
            r = guild.get_role(rid)
            if r:
                staff_roles.append(r)
                
        if not staff_roles:
            await ctx.send("Could not find any of the new staff roles to assign.")
            return

        success_count = 0
        fail_dm_count = 0
        
        embed = discord.Embed(
            title="🎉 Welcome to the Team!",
            description=(
                "**Great news!** We no longer do training, so you are officially a full member of the staff team!\n\n"
                "Your trainee role has been removed and you have been given your new staff roles automatically.\n\n"
                "**Your Next Steps:**\n"
                "> 1. Please read the staff guide carefully in <#1507417206898819144>.\n"
                "> 2. Join our Melonly system via the link or button found in <#1507417206898819144>.\n\n"
                "Congratulations and welcome aboard!"
            ),
            color=0x00FF3F
        )
        embed.set_footer(text="Los Angeles Roleplay Staff Team")
        
        members = list(trainee_role.members)
        if not members:
            await ctx.send("There are currently no members with the Trainee role.")
            return

        for member in members:
            try:
                await member.send(embed=embed)
            except discord.Forbidden:
                fail_dm_count += 1
                log.warning(f"Could not DM {member.name} ({member.id}) - DMs are closed.")
            except Exception as e:
                fail_dm_count += 1
                log.error(f"Error DMing {member.name}: {e}")
                
            try:
                await member.add_roles(*staff_roles, reason="Automatic trainee graduation")
                await member.remove_roles(trainee_role, reason="Automatic trainee graduation")
                success_count += 1
            except Exception as e:
                log.error(f"Error updating roles for {member.name}: {e}")
                
        await ctx.send(
            f"**Finished!**\n"
            f"✅ Successfully updated roles for **{success_count}** trainees.\n"
            f"⚠️ Could not DM **{fail_dm_count}** trainees (their DMs are likely turned off)."
        )

async def setup(bot: commands.Bot):
    await bot.add_cog(DMTrainee(bot))
