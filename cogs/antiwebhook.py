import discord
from discord.ext import commands
import logging

log = logging.getLogger("antiwebhook")

class AntiWebhook(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.owner_id = 597419454665588746

    @commands.Cog.listener()
    async def on_webhooks_update(self, channel):
        guild = channel.guild
        try:
            async for entry in guild.audit_logs(limit=5, action=discord.AuditLogAction.webhook_create):
                if (discord.utils.utcnow() - entry.created_at).total_seconds() < 15:
                    webhook_id = entry.target.id if entry.target else None
                    if not webhook_id:
                        continue
                        
                    webhooks = await channel.webhooks()
                    for webhook in webhooks:
                        if webhook.id == webhook_id:
                            await webhook.delete(reason="Anti-Webhook Protection: Unauthorized webhook creation")
                            log.info(f"Deleted webhook '{webhook.name}' created by {entry.user} in #{channel.name}")
                            
                            owner = self.bot.get_user(self.owner_id)
                            if not owner:
                                owner = await self.bot.fetch_user(self.owner_id)
                                
                            if owner:
                                embed = discord.Embed(
                                    title="⚠️ Unauthorized Webhook Deleted",
                                    description=f"A webhook was created in **{guild.name}** and has been automatically deleted.",
                                    color=discord.Color.red()
                                )
                                embed.add_field(name="Channel", value=channel.mention, inline=False)
                                embed.add_field(name="Created By", value=f"{entry.user.mention} (`{entry.user.id}`)", inline=False)
                                embed.add_field(name="Webhook Name", value=webhook.name, inline=False)
                                
                                try:
                                    await owner.send(embed=embed)
                                except Exception as e:
                                    log.error(f"Could not DM owner regarding webhook creation: {e}")
                            break
        except discord.Forbidden:
            log.warning(f"Missing permissions to view audit logs or manage webhooks in {guild.name}.")
        except Exception as e:
            log.error(f"Error in AntiWebhook cog: {e}")

async def setup(bot: commands.Bot):
    await bot.add_cog(AntiWebhook(bot))
