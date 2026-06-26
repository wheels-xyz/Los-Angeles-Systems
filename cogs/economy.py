import time
import random
import discord
from discord.ext import commands
from discord import app_commands
import motor.motor_asyncio
import os
from dotenv import load_dotenv

load_dotenv()
MONGO_URL = os.getenv("MONGO_URL", "")

E_SUCCESS   = "<:success:1507419575371956295>"
E_XMARK     = "<:X_:1507419580283486258>"
E_WARNING   = "<:warning:1507419751075283005>"
E_CHECK     = "<:check_mark:1507419575371956295>"

ECONOMY_CHANNEL_ID = 1508152533573701894
ADMIN_ROLE_ID = 1507418611759841311

def in_economy_channel():
    def predicate(ctx: commands.Context):
        if not ctx.guild:
            return False
        return ctx.channel.id == ECONOMY_CHANNEL_ID
    return commands.check(predicate)

def is_economy_admin():
    def predicate(ctx: commands.Context):
        if not ctx.guild:
            return False
        if any(role.id == ADMIN_ROLE_ID for role in ctx.author.roles):
            return True
        return False
    return commands.check(predicate)

class EconomyDB:
    def __init__(self):
        try:
            import certifi
            ca_file = certifi.where()
            self.client = motor.motor_asyncio.AsyncIOMotorClient(MONGO_URL, tlsCAFile=ca_file)
        except ImportError:
            self.client = motor.motor_asyncio.AsyncIOMotorClient(MONGO_URL, tls=True, tlsAllowInvalidCertificates=True)
            
        self.db = self.client["florida_bot"]
        self.bank = self.db["economy_bank"]

    async def open_acc(self, user_id: int):
        doc = await self.bank.find_one({"_id": user_id})
        if not doc:
            await self.bank.insert_one({"_id": user_id, "wallet": 5000, "bank": 0})
            
    async def get_acc(self, user_id: int):
        doc = await self.bank.find_one({"_id": user_id})
        if not doc:
            await self.open_acc(user_id)
            return {"_id": user_id, "wallet": 5000, "bank": 0}
        return doc

    async def update_acc(self, user_id: int, amount: int, mode: str = "wallet"):
        await self.open_acc(user_id)
        await self.bank.update_one({"_id": user_id}, {"$inc": {mode: amount}})
        
    async def get_networth_lb(self):
        cursor = self.bank.aggregate([
            {"$addFields": {"sum": {"$add": ["$wallet", "$bank"]}}},
            {"$sort": {"sum": -1}},
            {"$limit": 10}
        ])
        return await cursor.to_list(length=10)

class Economy(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.db = EconomyDB()
        
    async def cog_command_error(self, ctx: commands.Context, error: Exception):
        if isinstance(error, commands.CheckFailure):
            if "is_economy_admin" in str(error):
                msg_content = f"{E_XMARK} You cannot use this command here or lack permission. Economy commands are only allowed in <#{ECONOMY_CHANNEL_ID}> for normal users, and admin commands require the SHR role."
            else:
                msg_content = f"{E_XMARK} You cannot use this command here or lack permission. Economy commands are only allowed in <#{ECONOMY_CHANNEL_ID}>."

            if ctx.interaction:
                await ctx.send(msg_content, ephemeral=True)
            else:
                msg = await ctx.send(msg_content)
                await msg.delete(delay=5)
        elif isinstance(error, commands.CommandOnCooldown):
            msg_content = f"{E_WARNING} This command is on cooldown. Try again in {error.retry_after:.2f}s."
            if ctx.interaction:
                await ctx.send(msg_content, ephemeral=True)
            else:
                msg = await ctx.send(msg_content)
                await msg.delete(delay=5)
        elif isinstance(error, commands.MissingRequiredArgument):
            await ctx.send(f"{E_WARNING} Missing required argument: `{error.param.name}`")
        elif isinstance(error, commands.BadArgument):
            await ctx.send(f"{E_WARNING} Bad argument provided: {error}")
        else:
            await ctx.send(f"{E_XMARK} An error occurred: {error}")

    @commands.hybrid_command(name="bal", aliases=["balance"], description="Check your or someone else's Tacos balance.")
    @app_commands.describe(member="The member to check the balance of")
    @in_economy_channel()
    async def balance(self, ctx: commands.Context, member: discord.Member = None):
        user = member or ctx.author
        if user.bot:
            return await ctx.send(f"{E_WARNING} Bots don't have accounts.")
            
        await ctx.defer(ephemeral=False)
        data = await self.db.get_acc(user.id)
        
        wallet_amt = data.get("wallet", 0)
        bank_amt = data.get("bank", 0)
        net_amt = wallet_amt + bank_amt
        
        em = discord.Embed(
            description=f"**Wallet:** {wallet_amt:,} Tacos\n**Bank:** {bank_amt:,} Tacos\n\n**Net Worth:** {net_amt:,} Tacos",
            color=0x254DA2
        )
        em.set_author(name=f"{user.name}'s Balance", icon_url=user.display_avatar.url)
        await ctx.send(embed=em)

    @commands.hybrid_command(name="dep", aliases=["deposit"], description="Deposit Tacos into your bank.")
    @app_commands.describe(amount="The amount to deposit (type 'all' for everything)")
    @in_economy_channel()
    async def deposit(self, ctx: commands.Context, amount: str):
        user = ctx.author
        await ctx.defer(ephemeral=False)
        data = await self.db.get_acc(user.id)
        wallet_amt = data.get("wallet", 0)
        
        if amount.lower() in ["all", "max"]:
            if wallet_amt <= 0:
                return await ctx.send(f"{E_WARNING} You don't have any Tacos to deposit!")
            await self.db.update_acc(user.id, -wallet_amt, "wallet")
            await self.db.update_acc(user.id, +wallet_amt, "bank")
            return await ctx.send(f"{E_SUCCESS} You deposited **{wallet_amt:,}** Tacos into your bank.")
            
        try:
            amt = int(amount)
        except ValueError:
            return await ctx.send(f"{E_WARNING} Enter a valid amount!")
            
        if amt > wallet_amt:
            return await ctx.send(f"{E_WARNING} You don't have enough Tacos!")
        if amt <= 0:
            return await ctx.send(f"{E_WARNING} Enter an amount greater than 0.")
            
        await self.db.update_acc(user.id, -amt, "wallet")
        await self.db.update_acc(user.id, +amt, "bank")
        await ctx.send(f"{E_SUCCESS} You deposited **{amt:,}** Tacos into your bank.")

    @commands.hybrid_command(name="with", aliases=["withdraw"], description="Withdraw Tacos from your bank.")
    @app_commands.describe(amount="The amount to withdraw (type 'all' for everything)")
    @in_economy_channel()
    async def withdraw(self, ctx: commands.Context, amount: str):
        user = ctx.author
        await ctx.defer(ephemeral=False)
        data = await self.db.get_acc(user.id)
        bank_amt = data.get("bank", 0)
        
        if amount.lower() in ["all", "max"]:
            if bank_amt <= 0:
                return await ctx.send(f"{E_WARNING} You don't have any Tacos to withdraw!")
            await self.db.update_acc(user.id, +bank_amt, "wallet")
            await self.db.update_acc(user.id, -bank_amt, "bank")
            return await ctx.send(f"{E_SUCCESS} You withdrew **{bank_amt:,}** Tacos into your wallet.")
            
        try:
            amt = int(amount)
        except ValueError:
            return await ctx.send(f"{E_WARNING} Enter a valid amount!")
            
        if amt > bank_amt:
            return await ctx.send(f"{E_WARNING} You don't have enough Tacos in your bank!")
        if amt <= 0:
            return await ctx.send(f"{E_WARNING} Enter an amount greater than 0.")
            
        await self.db.update_acc(user.id, +amt, "wallet")
        await self.db.update_acc(user.id, -amt, "bank")
        await ctx.send(f"{E_SUCCESS} You withdrew **{amt:,}** Tacos from your bank.")

    @commands.hybrid_command(name="pay", aliases=["send"], description="Send Tacos to another user.")
    @app_commands.describe(member="The member to send Tacos to", amount="The amount of Tacos to send")
    @in_economy_channel()
    async def pay(self, ctx: commands.Context, member: discord.Member, amount: int):
        if member.bot:
            return await ctx.send(f"{E_WARNING} Bots don't have accounts.")
        if member == ctx.author:
            return await ctx.send(f"{E_WARNING} You can't send Tacos to yourself!")
            
        await ctx.defer(ephemeral=False)
        data = await self.db.get_acc(ctx.author.id)
        wallet_amt = data.get("wallet", 0)
        
        if amount <= 0:
            return await ctx.send(f"{E_WARNING} Enter a valid amount greater than 0.")
        if amount > wallet_amt:
            return await ctx.send(f"{E_WARNING} You don't have enough Tacos in your wallet.")
            
        await self.db.update_acc(ctx.author.id, -amount, "wallet")
        await self.db.update_acc(member.id, +amount, "wallet")
        await ctx.send(f"{E_SUCCESS} You sent **{amount:,}** Tacos to {member.mention}.")

    @commands.hybrid_command(name="lb", aliases=["leaderboard"], description="View the richest users.")
    @in_economy_channel()
    async def leaderboard(self, ctx: commands.Context):
        await ctx.defer(ephemeral=False)
        users = await self.db.get_networth_lb()
        
        if not users:
            e_info = str(discord.utils.get(self.bot.emojis, name="info")) or "ℹ️"
            return await ctx.send(f"{e_info} No one is on the leaderboard yet!")
            
        data = []
        for index, member in enumerate(users, start=1):
            user_obj = self.bot.get_user(member["_id"])
            name = user_obj.name if user_obj else f"Unknown ({member['_id']})"
            net = member.get("sum", 0)
            
            if index == 1:
                data.append(f"🥇 **`{name}` -- {net:,} Tacos**")
            elif index == 2:
                data.append(f"🥈 **`{name}` -- {net:,} Tacos**")
            elif index == 3:
                data.append(f"🥉 **`{name}` -- {net:,} Tacos**")
            else:
                data.append(f"**{index}. `{name}` -- {net:,} Tacos**")
                
        em = discord.Embed(
            title=f"Top {len(data)} Richest Users",
            description=f"Based on Net Worth (Wallet + Bank)\n\n" + "\n".join(data),
            color=0x254DA2
        )
        await ctx.send(embed=em)

    @commands.hybrid_command(name="daily", description="Claim your daily Tacos.")
    @commands.cooldown(1, 24 * 60 * 60, commands.BucketType.user)
    @in_economy_channel()
    async def daily(self, ctx: commands.Context):
        await ctx.defer(ephemeral=False)
        rand_amt = random.randint(3000, 5000)
        await self.db.update_acc(ctx.author.id, +rand_amt, "wallet")
        await ctx.send(f"{E_SUCCESS} You claimed your daily **{rand_amt:,}** Tacos!")

    @commands.hybrid_command(name="weekly", description="Claim your weekly Tacos.")
    @commands.cooldown(1, 7 * 24 * 60 * 60, commands.BucketType.user)
    @in_economy_channel()
    async def weekly(self, ctx: commands.Context):
        await ctx.defer(ephemeral=False)
        rand_amt = random.randint(7000, 10000)
        await self.db.update_acc(ctx.author.id, +rand_amt, "wallet")
        await ctx.send(f"{E_SUCCESS} You claimed your weekly **{rand_amt:,}** Tacos!")

    @commands.hybrid_command(name="monthly", description="Claim your monthly Tacos.")
    @commands.cooldown(1, 30 * 24 * 60 * 60, commands.BucketType.user)
    @in_economy_channel()
    async def monthly(self, ctx: commands.Context):
        await ctx.defer(ephemeral=False)
        rand_amt = random.randint(30000, 50000)
        await self.db.update_acc(ctx.author.id, +rand_amt, "wallet")
        await ctx.send(f"{E_SUCCESS} You claimed your monthly **{rand_amt:,}** Tacos!")

    @commands.hybrid_command(name="work", description="Work to earn some Tacos.")
    @commands.cooldown(1, 60 * 60, commands.BucketType.user)
    @in_economy_channel()
    async def work(self, ctx: commands.Context):
        await ctx.defer(ephemeral=False)
        earnings = random.randint(500, 1500)
        await self.db.update_acc(ctx.author.id, +earnings, "wallet")
        
        jobs = ["You worked as a chef and cooked up some mean tacos", "You swept the floor at the taco stand", "You helped manage the cash register", "You delivered tacos on a bike"]
        msg = f"{E_SUCCESS} {random.choice(jobs)}. You earned **{earnings:,}** Tacos!"
        await ctx.send(msg)

    @commands.hybrid_command(name="beg", description="Beg for some Tacos.")
    @commands.cooldown(1, 30 * 60, commands.BucketType.user)
    @in_economy_channel()
    async def beg(self, ctx: commands.Context):
        await ctx.defer(ephemeral=False)
        success = random.choice([True, False, False])
        if success:
            earnings = random.randint(100, 500)
            await self.db.update_acc(ctx.author.id, +earnings, "wallet")
            await ctx.send(f"{E_SUCCESS} Someone felt bad for you and gave you **{earnings:,}** Tacos.")
        else:
            await ctx.send(f"{E_XMARK} Everyone ignored you. You got nothing.")

    @commands.hybrid_command(name="rob", description="Attempt to rob a user's wallet.")
    @app_commands.describe(member="The member to rob")
    @commands.cooldown(1, 2 * 60 * 60, commands.BucketType.user)
    @in_economy_channel()
    async def rob(self, ctx: commands.Context, member: discord.Member):
        if member.bot:
            return await ctx.send(f"{E_WARNING} You can't rob bots!")
        if member == ctx.author:
            return await ctx.send(f"{E_WARNING} You can't rob yourself.")
            
        await ctx.defer(ephemeral=False)
        
        target_data = await self.db.get_acc(member.id)
        author_data = await self.db.get_acc(ctx.author.id)
        
        target_wallet = target_data.get("wallet", 0)
        author_wallet = author_data.get("wallet", 0)
        
        if target_wallet < 500:
            return await ctx.send(f"{E_WARNING} It's not worth it, they don't even have 500 Tacos.")
        if author_wallet < 500:
            return await ctx.send(f"{E_WARNING} You need at least 500 Tacos in your wallet to rob someone (in case you get caught and fined).")
            
        success = random.choice([True, False, False, False])
        
        if success:
            stolen = random.randint(int(target_wallet * 0.1), int(target_wallet * 0.5))
            await self.db.update_acc(member.id, -stolen, "wallet")
            await self.db.update_acc(ctx.author.id, +stolen, "wallet")
            await ctx.send(f"{E_SUCCESS} **Heist successful!** You stole **{stolen:,}** Tacos from {member.mention}.")
        else:
            fine = random.randint(250, 1000)
            if fine > author_wallet:
                fine = author_wallet
            await self.db.update_acc(ctx.author.id, -fine, "wallet")
            await ctx.send(f"{E_XMARK} **You got caught!** You paid a fine of **{fine:,}** Tacos.")

    @commands.hybrid_command(name="coinflip", aliases=["cf"], description="Bet Tacos on a coin flip.")
    @app_commands.describe(bet_on="Heads (H) or Tails (T)", amount="The amount of Tacos to bet")
    @in_economy_channel()
    async def coinflip(self, ctx: commands.Context, bet_on: str, amount: int):
        user = ctx.author
        bet_choice = "heads" if bet_on.lower().startswith("h") else "tails"
        
        if not 500 <= amount <= 5000:
            return await ctx.send(f"{E_WARNING} You can only bet between 500 and 5,000 Tacos.")
            
        await ctx.defer(ephemeral=False)
        data = await self.db.get_acc(user.id)
        if data.get("wallet", 0) < amount:
            return await ctx.send(f"{E_WARNING} You don't have enough Tacos in your wallet.")
            
        reward = round(amount / 2)
        result = random.choice(["heads", "tails"])
        
        if result != bet_choice:
            await self.db.update_acc(user.id, -amount, "wallet")
            await ctx.send(f"{E_XMARK} The coin landed on **{result}**. You lost **{amount:,}** Tacos.")
        else:
            await self.db.update_acc(user.id, +reward, "wallet")
            await ctx.send(f"{E_SUCCESS} The coin landed on **{result}**. You won **{reward:,}** Tacos!")

    @commands.hybrid_command(name="slots", description="Bet Tacos on the slot machine.")
    @app_commands.describe(amount="The amount of Tacos to bet")
    @in_economy_channel()
    async def slots(self, ctx: commands.Context, amount: int):
        user = ctx.author
        if not 1000 <= amount <= 10000:
            return await ctx.send(f"{E_WARNING} You can only bet between 1,000 and 10,000 Tacos.")
            
        await ctx.defer(ephemeral=False)
        data = await self.db.get_acc(user.id)
        if data.get("wallet", 0) < amount:
            return await ctx.send(f"{E_WARNING} You don't have enough Tacos in your wallet.")
            
        items = ["💝", "🎉", "💎", "💵", "💰", "🚀", "🍿"]
        s1, s2, s3 = random.choice(items), random.choice(items), random.choice(items)
        
        em = discord.Embed(
            title="Slot Machine",
            description=f"```\n| {s1} | {s2} | {s3} |\n```",
            color=0x254DA2
        )
        
        if s1 == s2 == s3:
            reward = round(amount / 2)
            await self.db.update_acc(user.id, +reward, "wallet")
            msg = f"{E_SUCCESS} **Jackpot!** You won **{amount + reward:,}** Tacos!"
        elif s1 == s2 or s2 == s3 or s1 == s3:
            reward = round(amount / 4)
            await self.db.update_acc(user.id, +reward, "wallet")
            msg = f"{E_CHECK} **Good spin!** You won **{reward:,}** Tacos."
        else:
            await self.db.update_acc(user.id, -amount, "wallet")
            msg = f"{E_XMARK} **Oof!** You lost **{amount:,}** Tacos."
            
        await ctx.send(content=msg, embed=em)

    @commands.hybrid_command(name="dice", description="Bet Tacos on a dice roll.")
    @app_commands.describe(amount="The amount of Tacos to bet", bet_on="The number you bet on (1-6)")
    @in_economy_channel()
    async def dice(self, ctx: commands.Context, amount: int, bet_on: int = 6):
        user = ctx.author
        if bet_on not in range(1, 7):
            return await ctx.send(f"{E_WARNING} You must bet on a number between 1 and 6.")
        if not 1000 <= amount <= 5000:
            return await ctx.send(f"{E_WARNING} You can only bet between 1,000 and 5,000 Tacos.")
            
        await ctx.defer(ephemeral=False)
        data = await self.db.get_acc(user.id)
        if data.get("wallet", 0) < amount:
            return await ctx.send(f"{E_WARNING} You don't have enough Tacos in your wallet.")
            
        result = random.randint(1, 6)
        if result != bet_on:
            await self.db.update_acc(user.id, -amount, "wallet")
            await ctx.send(f"{E_XMARK} The dice rolled a **{result}**. You lost **{amount:,}** Tacos.")
        else:
            reward = round(amount / 2)
            await self.db.update_acc(user.id, +reward, "wallet")
            await ctx.send(f"{E_SUCCESS} The dice rolled a **{result}**. You won **{reward:,}** Tacos!")

    @commands.hybrid_command(name="addmoney", description="Add Tacos to a user's account.")
    @app_commands.describe(member="The member", amount="Amount to add", mode="wallet or bank")
    @in_economy_channel()
    @is_economy_admin()
    async def addmoney(self, ctx: commands.Context, member: discord.Member, amount: int, mode: str = "wallet"):
        if member.bot:
            return await ctx.send(f"{E_WARNING} You can't add Tacos to a bot.")
        mode = mode.lower()
        if mode not in ["wallet", "bank"]:
            return await ctx.send(f"{E_WARNING} Mode must be either 'wallet' or 'bank'.")
        if amount <= 0:
            return await ctx.send(f"{E_WARNING} Amount must be greater than 0.")
            
        await ctx.defer(ephemeral=False)
        await self.db.update_acc(member.id, +amount, mode)
        await ctx.send(f"{E_SUCCESS} Added **{amount:,}** Tacos to {member.mention}'s {mode}.")

    @commands.hybrid_command(name="removemoney", description="Remove Tacos from a user's account.")
    @app_commands.describe(member="The member", amount="Amount to remove", mode="wallet or bank")
    @in_economy_channel()
    @is_economy_admin()
    async def removemoney(self, ctx: commands.Context, member: discord.Member, amount: int, mode: str = "wallet"):
        if member.bot:
            return await ctx.send(f"{E_WARNING} You can't remove Tacos from a bot.")
        mode = mode.lower()
        if mode not in ["wallet", "bank"]:
            return await ctx.send(f"{E_WARNING} Mode must be either 'wallet' or 'bank'.")
        if amount <= 0:
            return await ctx.send(f"{E_WARNING} Amount must be greater than 0.")
            
        await ctx.defer(ephemeral=False)
        data = await self.db.get_acc(member.id)
        current = data.get(mode, 0)
        
        if current < amount:
            return await ctx.send(f"{E_WARNING} They only have **{current:,}** Tacos in their {mode}.")
            
        await self.db.update_acc(member.id, -amount, mode)
        await ctx.send(f"{E_SUCCESS} Removed **{amount:,}** Tacos from {member.mention}'s {mode}.")

    @commands.hybrid_command(name="resetuser", description="Reset a user's economy account.")
    @app_commands.describe(member="The member to reset")
    @in_economy_channel()
    @is_economy_admin()
    async def resetuser(self, ctx: commands.Context, member: discord.Member):
        if member.bot:
            return await ctx.send(f"{E_WARNING} Bots don't have accounts.")
            
        await ctx.defer(ephemeral=False)
        await self.db.bank.delete_one({"_id": member.id})
        await ctx.send(f"{E_SUCCESS} {member.mention}'s economy account has been reset.")

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Economy(bot))
