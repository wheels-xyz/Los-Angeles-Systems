
import logging
import aiohttp
import discord
from discord.ext import commands

log = logging.getLogger("erlc-mod")

MARKET_BANNER = "https://media.discordapp.net/attachments/1507742053143023817/1507742177881751692/Copy_of_Copy_of_MARKETPLACE_4.png?ex=6a1301d3&is=6a11b053&hm=24384f4a8c5dfd3322b917be9a24a69fadc74fbf4b4f773611af1301dcadd144&=&format=webp&quality=lossless&width=928&height=310"
FOOTER_BANNER = "https://media.discordapp.net/attachments/1507742053143023817/1507743157385826334/Copy_of_Copy_of_MARKETPLACE_14.png?ex=6a1302bd&is=6a11b13d&hm=6e75e217683255760fe18cabbf401738a3f017f92451b9e5cd95d1823b9dfe34&=&format=webp&quality=lossless&width=1032&height=71"

LINKS = {
    "paid_channel": "https://www.roblox.com/catalog/127967937554907/Paid-Channel",
    "paid_ad_all":  "https://www.roblox.com/catalog/102673957716176/paid-ad-everyone",
    "paid_ad_here": "https://www.roblox.com/catalog/116241367486103/Paid-Ad-here",
    "sponsored_gw": "https://www.roblox.com/catalog/96986948279634/Sponsored-Giveaway-everyone",
    "florida_elite":   "https://www.roblox.com/catalog/129535550080274/Alaska",
    "donation_1":   "https://www.roblox.com/catalog/112211871456183/Donation-1",
    "donation_2":   "https://www.roblox.com/catalog/77558709676973/Donation-2",
    "donation_3":   "https://www.roblox.com/catalog/73108856672110/Donation-3",
}

def _banner() -> dict: return {"type": 12, "items": [{"media": {"url": MARKET_BANNER}}]}
def _footer() -> dict: return {"type": 12, "items": [{"media": {"url": FOOTER_BANNER}}]}
def _divider() -> dict: return {"type": 14, "divider": True, "spacing": 1}
def _text(content: str) -> dict: return {"type": 10, "content": content}

def _link_button(label: str, url: str) -> dict:
    return {"type": 2, "style": 5, "label": label, "url": url}

def _action_row(buttons: list) -> dict:
    return {"type": 1, "components": buttons}

def _ads_components(bot: commands.Bot) -> list:
    megaphone = str(discord.utils.get(bot.emojis, name="cmegaphone")) or "📢"
    return [
        _banner(), _divider(),
        _text(
            f"# {megaphone} Sponsored Giveaway & Paid Advertisement\n"
            "Take your server to the next level with a managed sponsored promotion. "
            "This is designed for communities that want **real growth, increased visibility, "
            "and stronger engagement** without relying on **slow** or **inconsistent methods**. "
            "By purchasing, your server will be placed into our **advertising queue** and featured "
            "through a paid advertisement and/or hosted giveaway. This allows you to reach an active "
            "audience that is already interested in discovering new communities."
        ),
        _divider(),
        _action_row([
            _link_button("Paid Channel — Everyone Ping",       LINKS["paid_channel"]),
            _link_button("Paid Advertisement — Everyone Ping", LINKS["paid_ad_all"]),
        ]),
        _action_row([
            _link_button("Paid Advertisement — Here Ping",     LINKS["paid_ad_here"]),
            _link_button("Sponsored Giveaway — Everyone Ping", LINKS["sponsored_gw"]),
        ]),
        _divider(), _footer(),
    ]

def _elite_components(bot: commands.Bot) -> list:
    star = str(discord.utils.get(bot.emojis, name="star_full")) or "⭐"
    return [
        _banner(), _divider(),
        _text(
            f"# {star} Los Angeles Elite & Merch\n"
            "By choosing **Los Angeles Elite**, you unlock **exclusive benefits** designed to give you a more "
            "premium experience. **This may include** a special role, added Discord server perks, "
            "priority access to certain features, and recognition within the community. "
            "**Purchasing merch** is another great way to **support while representing the server**. "
            "It helps us continue development, host events, and maintain a high-quality environment for everyone."
        ),
        _divider(),
        _action_row([_link_button("Los Angeles Elite", LINKS["florida_elite"])]),
        _divider(), _footer(),
    ]

def _donations_components(bot: commands.Bot) -> list:
    cash = str(discord.utils.get(bot.emojis, name="Cash")) or "💸"
    return [
        _banner(), _divider(),
        _text(
            f"# {cash} Donations\n"
            "Support the server through donations! Your contributions help us **maintain and improve "
            "the server**, fund new features, host events, and **create a better experience for "
            "everyone**. Every donation, big or small, makes a **difference** and is **greatly appreciated** "
            "by the entire community. By donating, you play a direct role in helping us continue to grow and "
            "enhance the server for all members."
        ),
        _divider(),
        _action_row([
            _link_button("R$1,000 Donation", LINKS["donation_1"]),
            _link_button("R$2,500 Donation", LINKS["donation_2"]),
            _link_button("R$5,000 Donation", LINKS["donation_3"]),
        ]),
        _divider(), _footer(),
    ]

def _boosters_components(bot: commands.Bot) -> list:
    shield = str(discord.utils.get(bot.emojis, name="MP_Shield")) or "🛡️"
    return [
        _banner(), _divider(),
        _text(
            f"# {shield} Nitro Server Booster Perks\n"
            "Boost the server to unlock a **range of exclusive perks** designed to enhance your "
            "experience and reward your support. Server boosting **helps us grow**, improve "
            "performance, and continue delivering new features, events, and content for the entire "
            "community. **Your support also directly contributes to improving server quality**, "
            "including better resources, more frequent updates, and a more active, engaging environment "
            "for everyone. Each boost plays a part in helping the community expand and maintain a higher "
            "standard overall.\n\n"
            "**By boosting, you gain access to perks such as:**\n"
            "<:arrow:1507419535894904958> Use Media in the Discord server\n"
            "<:arrow:1507419535894904958> Use External Emoji in the Discord server\n"
            "<:arrow:1507419535894904958> Enter Booster-Exclusive Giveaways\n"
            "<:arrow:1507419535894904958> Exclusive Booster Role\n"
            "<:arrow:1507419535894904958> Use exotic and prestige items in-game\n"
            "<:arrow:1507419535894904958> Use banned items in-game"
        ),
        _divider(), _footer(),
    ]

async def _send_ephemeral_cv2(interaction: discord.Interaction, components: list):
    """
    Sends a Components v2 ephemeral response via the interaction followup webhook.
    flags = 64 (EPHEMERAL) | 32768 (IS_COMPONENTS_V2) = 32832
    """
    await interaction.response.defer(ephemeral=True, thinking=False)

    payload = {
        "flags": 32832,
        "components": [{"type": 17, "components": components}],
    }

    async with aiohttp.ClientSession() as session:
        resp = await session.post(
            f"https://discord.com/api/v10/webhooks/{interaction.application_id}/{interaction.token}",
            headers={"Content-Type": "application/json"},
            json=payload,
        )
        if not resp.ok:
            body = await resp.text()
            log.warning(f"[MARKET] Ephemeral CV2 failed {resp.status}: {body}")

class MarketplaceView(discord.ui.View):
    def __init__(self, bot: commands.Bot):
        super().__init__(timeout=None)
        shield = discord.utils.get(bot.emojis, name="MP_Shield")
        if shield:
            self.children[0].options[3].emoji = discord.PartialEmoji(name=shield.name, id=shield.id, animated=shield.animated)
            
        megaphone = discord.utils.get(bot.emojis, name="cmegaphone")
        if megaphone:
            self.children[0].options[0].emoji = discord.PartialEmoji(name=megaphone.name, id=megaphone.id, animated=megaphone.animated)
            
        star = discord.utils.get(bot.emojis, name="star_full")
        if star:
            self.children[0].options[1].emoji = discord.PartialEmoji(name=star.name, id=star.id, animated=star.animated)
            
        cash = discord.utils.get(bot.emojis, name="Cash")
        if cash:
            self.children[0].options[2].emoji = discord.PartialEmoji(name=cash.name, id=cash.id, animated=cash.animated)

    @discord.ui.select(
        custom_id="marketplace_select",
        placeholder="Make a selection",
        min_values=1,
        max_values=1,
        options=[
            discord.SelectOption(
                label="Advertisements",
                value="ads",
                description="Get your advertisement here!",
                emoji=discord.PartialEmoji(id=1489993589525188800, name="mingcutelightningfill"),
            ),
            discord.SelectOption(
                label="Los Angeles Elite & Merch",
                value="elite",
                description="Info about Los Angeles Elite and merch",
                emoji=discord.PartialEmoji(id=1489993586689970317, name="materialsymbolsstarrounded"),
            ),
            discord.SelectOption(
                label="Donations",
                value="donations",
                description="Info about donating to the server",
                emoji=discord.PartialEmoji(id=1489993414861787266, name="donation"),
            ),
            discord.SelectOption(
                label="Nitro Boosters",
                value="boosters",
                description="Info about server boosting perks",
                emoji=discord.PartialEmoji(id=1489993575289589914, name="fluentshield12filled"),
            ),
        ],
    )
    async def market_select(self, interaction: discord.Interaction, select: discord.ui.Select):
        choice = select.values[0]

        if choice == "ads":
            components = _ads_components(interaction.client)
        elif choice == "elite":
            components = _elite_components(interaction.client)
        elif choice == "donations":
            components = _donations_components(interaction.client)
        else:
            components = _boosters_components(interaction.client)

        await _send_ephemeral_cv2(interaction, components)
        log.info(f"[MARKET] {interaction.user} viewed {choice}")

class Marketplace(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        bot.add_view(MarketplaceView(bot))

    @commands.command(name="market", aliases=["marketplace", "mp"])
    @commands.has_permissions(manage_messages=True)
    async def cmd_market(self, ctx: commands.Context):
        """Post the Los Angeles Roleplay marketplace panel."""
        shield = discord.utils.get(ctx.bot.emojis, name="MP_Shield")
        shield_id = str(shield.id) if shield else "1489993575289589914"
        shield_name = shield.name if shield else "fluentshield12filled"
        
        megaphone = discord.utils.get(ctx.bot.emojis, name="cmegaphone")
        megaphone_id = str(megaphone.id) if megaphone else "1489993589525188800"
        megaphone_name = megaphone.name if megaphone else "mingcutelightningfill"

        star = discord.utils.get(ctx.bot.emojis, name="star_full")
        star_id = str(star.id) if star else "1489993586689970317"
        star_name = star.name if star else "materialsymbolsstarrounded"

        cash = discord.utils.get(ctx.bot.emojis, name="Cash")
        cash_id = str(cash.id) if cash else "1489993414861787266"
        cash_name = cash.name if cash else "donation"

        payload = {
            "flags": 32768,
            "components": [
                {
                    "type": 17,
                    "components": [
                        
                        {"type": 12, "items": [{"media": {"url": MARKET_BANNER}}]},
                        {"type": 14, "divider": True, "spacing": 1},
                        {
                            "type": 10,
                            "content": (
                                "# <:lancrp:1507495868482191411> I Server Marketplace\n"
                                "> Welcome to the <:lancrp:1507495868482191411> **Los Angeles Roleplay** "
                                "Marketplace! This is your central hub for **supporting the community** "
                                "while gaining access to a variety of **exclusive extras**. Here, you can "
                                "purchase **paid advertisements** to promote your own projects or servers, "
                                "**make donations** to help keep the server running smoothly, pick up **Los Angeles Elite** "
                                "to support and represent the community, and unlock special perks tied to select "
                                "roles within <:lancrp:1507495868482191411> **Los Angeles Roleplay**. You can also view "
                                "**server booster perks** to see the benefits available for those who choose to "
                                "support the server through boosting."
                            ),
                        },
                        {"type": 14, "divider": True, "spacing": 1},
                        
                        {"type": 14, "divider": True, "spacing": 1},
                        {"type": 12, "items": [{"media": {"url": FOOTER_BANNER}}]},

                        {
                            "type": 1,
                            "components": [
                                {
                                    "type": 3,
                                    "custom_id": "marketplace_select",
                                    "placeholder": "Make a selection",
                                    "min_values": 1,
                                    "max_values": 1,
                                    "options": [
                                        {
                                            "label": "Advertisements",
                                            "value": "ads",
                                            "description": "Get your advertisement here!",
                                            "emoji": {"id": megaphone_id, "name": megaphone_name},
                                        },
                                        {
                                            "label": "Los Angeles Elite & Merch",
                                            "value": "elite",
                                            "description": "Info about Los Angeles Elite and merch",
                                            "emoji": {"id": star_id, "name": star_name},
                                        },
                                        {
                                            "label": "Donations",
                                            "value": "donations",
                                            "description": "Info about donating to the server",
                                            "emoji": {"id": cash_id, "name": cash_name},
                                        },
                                        {
                                            "label": "Nitro Boosters",
                                            "value": "boosters",
                                            "description": "Info about server boosting perks",
                                            "emoji": {"id": shield_id, "name": shield_name},
                                        },
                                    ],
                                }
                            ],
                        },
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
                body = await resp.text()
                log.warning(f"[MARKET] Post failed {resp.status}: {body}")
            else:
                log.info(f"[MARKET] Panel posted by {ctx.author}")

        try:
            await ctx.message.delete()
        except discord.Forbidden:
            pass

async def setup(bot: commands.Bot):
    await bot.add_cog(Marketplace(bot))