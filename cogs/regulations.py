import discord
import aiohttp
import logging
from discord.ext import commands

log = logging.getLogger("erlc-mod")

REGULATIONS_IMG = "https://media.discordapp.net/attachments/1507742053143023817/1507742178472890518/Copy_of_Copy_of_MARKETPLACE_2.png?ex=6a1301d3&is=6a11b053&hm=b4a6865b70f90272c23189b60f31d6ca8992d3022ddab7627ae2042f184fbc94&=&format=webp&quality=lossless&width=928&height=310"
FOOTER_URL = "https://media.discordapp.net/attachments/1507742053143023817/1507743157385826334/Copy_of_Copy_of_MARKETPLACE_14.png?ex=6a1302bd&is=6a11b13d&hm=6e75e217683255760fe18cabbf401738a3f017f92451b9e5cd95d1823b9dfe34&=&format=webp&quality=lossless&width=1032&height=71"

SELECT_CUSTOM_ID = "regulations_select"
RESTRICTED_SELECT_CUSTOM_ID = "restricted_select"

DISCORD_RULES_P1 = (
    "# LARP Discord Regulations\n\n"
    "> These rules are the **basic guidelines that all players must abide** when in the communications server.\n> \n"
    "> We strongly suggest that you read the document in its entirety to ensure you do not violate any of these enforced rules when you play **Los Angeles Roleplay**.\n> \n"
    "> Failing to abide by these rules will result in the **appropriate moderation** action being enforced on your logs. You **agree to these regulations** when you join the community.\n> \n"
    "> These guidelines cover both the main server and the relevant departments that are incorporated within LARP - not DMs.\n\n"
    "Some rules are not listed here. **You can still be warned/kicked** even if rules aren't listed here. Utilise common sense whenever communicating.\n\n"
    "---\n\n"
    "## [1] - Discord Guidelines\n\n"
    "### Section [1.1] - Discord ToS\n"
    "Ensure that you follow [Discord Terms of Service](https://discord.com/terms) at all times while communicating within our communications server. Breaking these rules will result in you being banned, and possibly suspended from Discord itself.\n\n"
    "### Section [1.2] - Advertising, Links & Promoting\n"
    "Do not advertise - this includes advertising other communities, servers & games. You are permitted to promote your own department to an extent - do not send **ANY** invite links for anything, other than LARP. Staff are able to bypass this (for department invite links).\n\n"
    "### Section [1.3] - Language & Media\n"
    "Light swearing is tolerated. Do not constantly and deliberately swear for no reason within our public channels. Do not send **ANY** form of images that violate Discord ToS - this includes gore, NSFW, etc. Do not use slurs, or words that disrespects a protected identity.\n\n"
    "### Section [1.4] - Politics\n"
    "Do not discuss **controversial** political matters within our public channels. They are not intended for this purpose. Avoid discussing such matters as it may cause harmful debates that lead to **arguments**.\n\n"
    "### Section [1.5] - Spam & Pings\n"
    "Do not repeatedly ping someone & do not spam within our public channels - you will be muted instantly by Wick Automation. Repeated offenses may result in escalation."
)

DISCORD_RULES_P2 = (
    "# LARP Discord Regulations\n\n"
    "### Section [1.6] - Staff Enforcement\n"
    "Abide by staff requests & topic changes. Failure to comply will result in a warning, and repeated offenses will lead to appropriate escalation.\n\n"
    "### Section [1.7] - Reporting Violations\n"
    "Ensure you report any violations to the appropriate channels within the server (assistance via a ticket) - do not attempt to escalate the situation yourself, or you may be punished accordingly as well.\n\n"
    "You are not permitted to report incidents that you are **fully aware** do not violate LARP or Discord ToS.\n\n"
    "### Section [1.8] - Tickets\n"
    "Abide by ticket regulations - do not ping any staff within the ticket unless 12 hours have passed since a response from the ticket team. Do not go off-topic within the ticket. Do not abuse the ticket system. Do not open a ticket for the same reason multiple times.\n\n"
    "### Section [1.9] - External Drama\n"
    "Do not bring drama from other communities into LARP - bring up any violations to the relevant assistance team for escalation. Equally, do not stir drama about LARP within our server and beyond.\n\n"
    "Take note, that we do not moderate anything that happens outside of the server. We will only moderate in cases where the rule broken directly causes an impact onto the main server.\n\n"
    "### Section [1.10] - Automation\n"
    "Do not attempt to bypass the bot features that have been implemented. Report instances of bugs/glitches to a ticket or bug-reports depending on severity. Abusing these bugs will result in you being permanently banned from the LARP Network.\n\n"
    "### Section [1.11] - Disrespect\n"
    "Do not disrespect any members or departments within LARP. This includes posting messages, images, and other forms of content that directly attacks an entity."
)

INGAME_RULES_P1 = (
    "# LARP In-Game Regulations\n\n"
    "> These rules are the **basic guidelines** that *all players* must abide by when roleplaying within the **in-game session**.\n\n"
    "---\n\n"
    "## [1] Background Information\n\n"
    "### Section [1.1] - Evidence\n"
    "* Evidence is absolutely essential when reporting an in-game player. The LARP Staff-Team is unable to assist you if no evidence in the form of a video is provided.\n"
    "* The only forms of evidence accepted are videos and/or screenshots. We suggest using appropriate software such as:\n"
    "  * Medal Recording\n"
    "  * OBS\n"
    "  * Hardware Recording\n"
    "* Moderators may accept proof if you screenshare it to them in a VC, such as the Lounge VC. **Witnesses and Kill-Logs are not usually accepted by the Los Angeles Staff-Team.**\n\n"
    "### Section [1.2] - Reporting Staff // Appeals\n"
    "* If you wish to report a staff member, ensure you create a 'Report' ticket within the communications server and provide all the evidence and statements that you wish to show to the HR team.\n"
    "  * The Management Team handles all major reports.\n"
    "  * The Supervision Team handles all minor reports.\n"
    "* You are able to request your logs via a ticket as per the guidelines set by the LARP network.\n"
    "* Any ban appeals should instead go directly via the website: Ban Appeals\n"
    "  * ToS violation bans are **not** appealable.\n"
    "* You can view your logs using Melonly.\n\n"
    "---\n\n"
    "## [2] In-Game Guidelines\n\n"
    "### Section [2.1] - Vehicle Deathmatch [VDM]\n"
    "* Vehicle Deathmatch is when you shoot at or repeatedly/unnecessarily collide with another vehicle.\n"
    "  * **Vehicle Deathmatch is punishable with a warning/kick/ban, depending on severity.**\n"
    "  * **Staff VDM** is a kick\n"
    "  * **Mass VDM** is a ban\n"
    "  * **Safezone VDM** is a warn/kick\n"
    "* Any form of shooting at a vehicle is classed as VDM.\n"
    "  * LEOs may not shoot at or attempt to damage a fleeing vehicle (except using PIT manoeuvres) unless the suspect poses or intends to cause **serious bodily harm** or **death** to an **officer** by attempting to **run over, crash into, or hurt a LEO**, or other person. Deadly force is **allowed only to the extent in which to stop serious bodily injury.**\n\n"
    "### Section [2.2] - Random Deathmatch [RDM]\n"
    "* **Random Deathmatch** is when you randomly shoot at/kill someone without any roleplay intentions, or unrealistically.\n"
    "* UoF (*use of force*) violations are coupled with this **RDM** rule.\n"
    "* RDM is punishable with a warning/kick/ban depending on severity.\n"
    "  * **Staff RDM** is a kick\n"
    "  * **Mass RDM** is a ban\n"
    "  * **Safe-zone RDM** is a warn/kick\n"
    "* Randomly entering a roleplay and shooting at the people involved is classed as RDM as well, even if you were trying to \"save someone\".\n"
    "* Killing LAFD / CDOT without any proper validated reason will result in a kick."
)

INGAME_RULES_P2 = (
    "# LARP In-Game Regulations\n\n"
    "### Section [2.3] - No Intent to Roleplay [NITRP]\n"
    "* NITRP is No Intent to Roleplay - when you are either in the session for trolling purposes, or you stay within an area with no roleplay intentions.\n"
    "  * Camping within a safe-zone without roleplaying can be classed as NITRP.\n"
    "  * This excludes those who are AFK\n"
    "  * NITRP is punishable with a ban, with the possibility of a rare VW given beforehand depending on the situation.\n"
    "* Repeatedly disrupting roleplays, not roleplaying certain situations and being completely unrealistic - contributing zero worth to the roleplay quality is also classed as NITRP.\n"
    "* You are unable to refuse a MedRP if EMS is online.\n"
    "  * This means you are also unable to evade such roleplays by saying \"my vest caught it\". Moderators will not heal you if you attempt to do this - you may be warned.\n\n"
    "### Section [2.4] - Fail Roleplay [FRP]\n"
    "* You must attempt to replicate all scenes/roleplays as closely to real-life as you physically can with the resources you are equipped with, while abiding by ROBLOX Terms of Service, and LARP Terms of Service.\n\n"
    "### Section [2.4.1] - Water Evading\n"
    "* You cannot run into a river/lake when evading by foot.\n"
    "  * You may only swim for a maximum time of +/- 30 seconds in a river/lake and must be at the surface of the water at all times during this roleplay.\n\n"
    "### Section [2.4.2] - Radio Spam\n"
    "* You may not spam the RTO with panic/backup requests.\n"
    "* You may not misuse the RTO for anything other than LEO operations.\n"
    "* Talking on the radio after being shot at and downed\n"
    "  * Misusing the Radio system will result in a **warning and temporary removal from the team.**"
)

INGAME_RULES_P3 = (
    "# LARP In-Game Regulations\n\n"
    "### Section [2.4.3] - Inappropriate Callsigns\n"
    "* Inappropriate callsigns are simply callsigns that do not vaguely align with real-life standards.\n"
    "  * Unwhitelisted LAPD are expected to use callsigns such as \"1A-72\" etc, and not a bunch of random numbers/letters\n"
    "  * Violations of this rule will result in a **verbal warning and temporary removal from the team.**\n\n"
    "### Section [2.4.4] - GTA Driving\n"
    "* GTA Driving is when you drive with the intent of violating traffic rules to ruin and damage roleplays, unrealistically. Examples include:\n"
    "  * Driving on the wrong side of the road with intent\n"
    "  * Driving off the road with intent, unrealistically\n"
    "  * Speeding excessively (30+ above the speedlimit) with no roleplay reason\n"
    "  * Intentionally cutting someone off with no roleplay reason\n"
    "  * Violations of this rule will result in a **warn under the GTA Driving rule.**\n\n"
    "### Section [2.4.5] - Jumping while shooting\n"
    "* Also known as bunny-hopping - it severely damages gunfighting roleplays and therefore is not permitted\n"
    "  * This rule simply prohibits excessive jumping to \"dodge\" bullets during gun fights\n"
    "  * Violations of this rule will result in a **warning under the FRP rule.**\n\n"
    "### Section [2.4.6] - Refusing Detain Requests\n"
    "* Refusing detain requests is a simple violation that will result in a warning and an auto-jail.\n"
    "  * This rule includes \"denying\" the request and \"ignoring\" the request.\n"
    "  * You are exempt if you are AFK during this period.\n"
    "  * If you are LEO, and someone has denied a detain request, simply contact an in-game moderator.\n"
    "  * If an in-game moderator doesn't respond in a timely manner, proceed to jail them anyways, with video evidence of the detain denial.\n"
    "  * Violations of this rule will result in a **warning under the FRP rule.**\n\n"
    "### Section [2.4.7] - Unauthorised Breaching\n"
    "* Breaching during hostage situations should only happen when the suspect is a good length away from the hostage.\n"
    "  * Breaching is not permitted if the suspect is too close to the hostage.\n"
    "  * Violations of this rule will result in a **verbal warning/warning/kick under the FRP rule.**\n\n"
    "### Section [2.4.8] - Cop Baiting\n"
    "* False 911 calls via the in-game phone system\n"
    "* Purposely breaking traffic laws with no intent in front of cops\n"
    "* Doing \"donuts\" in front of cops\n"
    "* Excessively shooting with no roleplay intent near LEO\n"
    "  * Violations of this rule will result in a **warning/kick under the Cop Baiting rule.**\n\n"
    "### Section [2.9] - Unrealistic Avatars\n"
    "* Avatars must remain blocky - no layered, UGC, or overly customised bodies.\n"
    "  * Avatars may not have overly exaggerated accessories.\n"
    "  * Avatars may not portray anything related to animals, furries, creatures, insects, or robots.\n"
    "  * Avatars must be at a regular height and cannot be too small or too large - though slightly smaller/larger avatars are permitted if they do not damage immersion.\n"
    "  * Failing to abide by this rule will result in a verbal warning to change, and then a kick if you do not change, after being requested to do so.\n"
    "  * Unrealistic Avatars are marked as \"unrealistic\" because they break in-game physics and/or are intended to cause drama. Even if they are present in-real-life, certain avatars will not be authorised in-game.\n"
    "  * Avatars or avatar items that are specifically restricted are: 3D Avatars, Troll Avatars, Furry Avatars, Unrealistic Items, Shoulder Buddies, Inappropriate Avatars, Impersonation Avatars, Profanity intended avatars, and more."
)

BANNED_WEAPONS_CONTENT = (
    "# LARP — Banned Weapons\n\n"
    "> To make roleplays **fairer** some weapons on civilian have been banned from use. This is inclusive of "
    "both **staff members** and **civilians**. Using these banned weapons may result into the appropriate "
    "moderation actions being executed upon your account.\n> \n"
    "> The weapons listed below are **banned** using the ER:LC banning system, however if you see someone "
    "using a banned weapon please open a [report ticket](https://discord.com/channels/1507415735247573052/1507417190075465878).\n\n"
    "### ⚔️ **Banned Weapons:**\n"
    "**Civilian:**\n"
    "- `Remington 870`\n"
    "- `Remington MSR`\n"
    "- `PPSH 41`\n"
    "- `Colt Python`\n"
    "- `M249`\n"
    "- `LMT L129A1`\n"
    "- `KRISS Vector SMG`\n"
    "- `Remington 700`\n\n"
    "**Law Enforcement:**\n"
    "- `SPAS 12`\n"
    "- `G36C`\n\n"
    "> Using any of the banned weapons is punishable with up to a **warning**, a first violation will "
    "result in you being jailed for 5 minutes."
)

RESTRICTED_VEHICLES_CONTENT = (
    "# LARP — Restricted Vehicles\n\n"
    "> Most of the prestige vehicles within **Los Angeles Roleplay** have been restricted to "
    "those with the <@&1507488747363762227> role. By boosting our server one of the *many perks* you "
    "obtain is access to **these restricted vehicles**.\n> \n"
    "> You may be moderated if you are found to be driving a **restricted vehicle** without the required "
    "role, our bots are set up to do this process **automatically** however you can still be questioned and "
    "approached by staff members.\n\n"
    "### 🏎️ **Restricted Vehicles:**\n"
    "> The vehicles below are to be used by <@&1507488747363762227>'s only.\n\n"
    "**Civilian:**\n"
    "- `Strugatti Ettore 2020`\n"
    "- `Celestial Truckatron 2024`\n"
    "- `BKM Risen Roadster 2020`\n"
    "- `Celestial Type-6 2023`\n"
    "- `Navara Horizon 2013`\n"
    "- `Chevlon Corbeta RZR 2014`\n"
    "- `Chevlon Corbeta 8 2023`\n"
    "- `Takeo Experience 2021`\n"
    "- `Averon R8 2017`\n"
    "- `Surrey 650S 2016`\n"
    "- `Falcon Heritage Track 2022`\n"
    "- `Kovac Heladera 2023`\n"
    "- `Falcon Heritage 2021`\n\n"
    "> If you are told to **change your vehicle** by a staff member, then you are required to change to a "
    "**non-restricted vehicle**. Failure to comply with these orders will result in a **kick** from the "
    "in-game server, making you unable to re-join for 30 minutes."
)

FORBIDDEN_ROLEPLAYS_CONTENT = (
    "# LARP — Forbidden Roleplays\n\n"
    "> Certain roleplays within **Los Angeles Roleplay** have been banned by the **Board of Directors**. "
    "These choices have been made to ensure your roleplay is as immersive as it can be.\n> \n"
    "> Some roleplays rather than being banned **require permissions** to be obtained from staff. "
    "These permissions are then **logged** by the staff member in our communications server.\n\n"
    "### 🚫 **Forbidden Roleplays**\n"
    "> Roleplays must abide by LARP and Roblox Terms of Service **at all times** - any form of roleplays "
    "that do not follow either ToS will result in a **permanent ban**.\n\n"
    "**Forbidden Roleplays:**\n"
    "- `Corruption Roleplays`\n"
    "- `Alcohol & Drug Related Roleplays`\n"
    "- `Reproduction Roleplays (Ro-Banging)`\n"
    "- `Un-Whitelisted Operations (Unauthorised Mafias)`\n"
    "- `ICE Roleplays`\n"
    "- `Any Roleplay that Utilises Bombs (Terrorism Roleplay)`\n"
    "- `Replication of Real-Life Terrorist Attacks`\n"
    "- `Roleplays that Consist of 3+ Players and Cause a Significant Impact to the Server's Operations.`\n"
    "- `Interrogations That Last Longer Than 15 Minutes`\n"
    "  * Bans for this roleplay won't be issued, instead a lighter punishment will be issued.\n\n"
    "### 👥 **Restricted Roleplays**\n"
    "> **Certain** roleplays require **permissions** from the in-game staff-team before being initiated. "
    "Call staff using `!mod` or `!help` in-game to ask for **permissions**.\n\n"
    "**Restricted Roleplays:**\n"
    "- `Hostage Roleplays - Authorised Mafias`\n"
    "  * You are unable to take any LEO \"group\" hostage, due to it being unrealistic.\n"
    "  * You are unable to take anyone currently performing a **department ride along or training**.\n"
    "  * You are unable to take a **Department High Command** member hostage.\n"
    "- `Checkpoint Roleplays`\n"
    "- `Minor / Major Roadworks`\n"
    "- `Bank Robberies`\n"
    "- `Other Major Roleplays`"
)

SAFEZONES_JURISDICTIONS_CONTENT = (
    "# LARP — Safezones & Jurisdictions\n\n"
    "> Safezones are areas where **roleplays are strictly prohibited**. You must **exit** the area promptly "
    "*after setting up everything you need for your roleplay*. Engaging in roleplay within these perimeters "
    "will result in **moderation**. Do not enter **Law Enforcement safezones** or else you will be **loaded**.\n\n"
    "**Civilian Spawn [River City]**\n"
    "- RC Civilian Spawn is completely fenced. Anything **within the fence** is considered a part of the **safe-zone**.\n"
    "- The DMV is **not considered a safe-zone**.\n"
    "- The Springfield Civilian Spawn is **not considered a safe-zone**.\n\n"
    "**Civilians are not authorised to re-enter a safe-zone at all upon leaving the safe-zone. You are authorised to "
    "respawn a vehicle but you must leave the spawn immediately once done (as long as you aren't being chased).**\n\n"
    "**Police Department**\n"
    "- The entire building of the Police Department is **considered a safe-zone**.\n"
    "- The parking lots directly next to the Police Department is **considered a safe-zone**.\n\n"
    "**Fire Department [River City & Springfield]**\n"
    "- The **entire building** of the Fire Department is **considered a safe-zone**.\n"
    "- The **exterior** of the Fire Department is **not considered a safe-zone**.\n\n"
    "**Sheriff's Department**\n"
    "- The **interior** of the Sheriff's Department is **considered a safe-zone**.\n"
    "- The **officer parking** lot is **considered a safe-zone**.\n"
    "- The **visitor parking** lot is **not considered a safe-zone**.\n\n"
    "**DOT Department**\n"
    "- Anything within the **fences** of the DOT Building is **considered as a safezone**.\n"
    "- The **impound** office is **not considered as a safezone**.\n\n"
    "**Jurisdiction**\n"
    "- Only the Los Angeles Police Department has an enforced Jurisdiction (CITY ONLY), while every other department "
    "has **state-wide/county-wide Jurisdiction**."
)

def build_main_payload() -> dict:
    """Build the Components v2 regulations message with double select menus."""
    return {
        "flags": 32768,
        "components": [
            {
                "type": 17,
                "components": [
                    {"type": 12, "items": [{"media": {"url": REGULATIONS_IMG}}]},
                    {"type": 14, "divider": True, "spacing": 2},
                    {
                        "type": 10,
                        "content": "# Regulations\n> Upon joining **Los Angeles Roleplay**, you agree to **review and abide to** all of the regulations and restrictions that are enclosed within this channel. By following our guidelines you enable us to make our roleplay **immersive** for all players. Punishments will be enforced for those who *violate* our community guidelines."
                    },
                    {"type": 14, "divider": True, "spacing": 2},
                    {
                        "type": 10,
                        "content": "**Regulations:**\n- <:Application:1507419564781076540>    **In-Game Regulations**\n- <:discord:1508171900772159638>    **Discord Regulations**"
                    },
                    {"type": 14, "divider": True, "spacing": 2},
                    {
                        "type": 1,
                        "components": [
                            {
                                "type": 3,
                                "custom_id": SELECT_CUSTOM_ID,
                                "placeholder": "View Regulations",
                                "min_values": 1,
                                "max_values": 1,
                                "options": [
                                    {
                                        "label": "In-Game Regulations",
                                        "value": "ingame_rules",
                                        "description": "",
                                        "emoji": {
                                            "id": "1507419564781076540",
                                            "name": "Application"
                                        }
                                    },
                                    {
                                        "label": "Discord Regulations",
                                        "value": "discord_rules",
                                        "description": "",
                                        "emoji": {
                                            "id": "1508171900772159638",
                                            "name": "discord"
                                        }
                                    }
                                ]
                            }
                        ]
                    },
                    {"type": 14, "divider": True, "spacing": 2},
                    {
                        "type": 10,
                        "content": "**Restricted Elements:**\n- <:warning:1507419751075283005>    **Banned Weapons**\n- <:siren:1508172170784674043>    **Restricted Vehicles**\n- <:Member:1507419550507995227>    **Forbidden Roleplays**\n- <:map:1508175953074061364>    **Safezones & Jurisdictions**"
                    },
                    {"type": 14, "divider": True, "spacing": 2},
                    {
                        "type": 1,
                        "components": [
                            {
                                "type": 3,
                                "custom_id": RESTRICTED_SELECT_CUSTOM_ID,
                                "placeholder": "View Restricted Elements",
                                "min_values": 1,
                                "max_values": 1,
                                "options": [
                                    {
                                        "label": "Banned Weapons",
                                        "value": "banned_weapons",
                                        "description": "",
                                        "emoji": {
                                            "id": "1507419751075283005",
                                            "name": "warning"
                                        }
                                    },
                                    {
                                        "label": "Restricted Vehicles",
                                        "value": "restricted_vehicles",
                                        "description": "",
                                        "emoji": {
                                            "id": "1508172170784674043",
                                            "name": "siren"
                                        }
                                    },
                                    {
                                        "label": "Forbidden Roleplays",
                                        "value": "forbidden_roleplays",
                                        "description": "",
                                        "emoji": {
                                            "id": "1507419550507995227",
                                            "name": "Member"
                                        }
                                    },
                                    {
                                        "label": "Safezones & Jurisdictions",
                                        "value": "safezones_jurisdictions",
                                        "description": "",
                                        "emoji": {
                                            "id": "1508175953074061364",
                                            "name": "map"
                                        }
                                    }
                                ]
                            }
                        ]
                    },
                    {"type": 14, "divider": True, "spacing": 2},
                    {
                        "type": 10,
                        "content": "-# **Los Angeles Roleplay** staff personnel have the right to take any necessary action against a user who violated any of the guidelines above. We have migrated to a discord embed rather than our in-game and discord rule documents, these have since been discontinued and are outdated."
                    },
                    {"type": 14, "divider": True, "spacing": 2},
                    {"type": 12, "items": [{"media": {"url": FOOTER_URL}}]}
                ]
            }
        ]
    }

def build_rules_payload(content: str, buttons: list = None) -> dict:
    """Build an ephemeral Components v2 payload for the rules response with buttons."""
    comp = {
        "type": 17,
        "components": [
            {"type": 12, "items": [{"media": {"url": REGULATIONS_IMG}}]},
            {"type": 14, "divider": True, "spacing": 2},
            {"type": 10, "content": content},
            {"type": 14, "divider": True, "spacing": 2},
            {"type": 12, "items": [{"media": {"url": FOOTER_URL}}]}
        ]
    }
    
    if buttons:
        comp["components"].append({"type": 14, "divider": True, "spacing": 2})
        comp["components"].append({
            "type": 1,
            "components": buttons
        })
        
    return {
        "flags": 32768 | 64,
        "components": [comp]
    }

class Regulations(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="regulations", aliases=["rules", "regs"])
    @commands.has_permissions(manage_messages=True)
    async def cmd_regulations(self, ctx: commands.Context):
        """Post the Los Angeles Roleplay regulations with dropdown select menu."""

        token = ctx.bot.http.token
        channel_id = ctx.channel.id

        async with aiohttp.ClientSession() as session:
            resp = await session.post(
                f"https://discord.com/api/v10/channels/{channel_id}/messages",
                headers={
                    "Authorization": f"Bot {token}",
                    "Content-Type":  "application/json",
                },
                json=build_main_payload(),
            )
            if not resp.ok:
                body = await resp.text()
                log.warning(f"[REGULATIONS] Post failed {resp.status}: {body}")
            else:
                log.info(f"[REGULATIONS] Posted by {ctx.author}")

        try:
            await ctx.message.delete()
        except discord.Forbidden:
            pass

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        """Handle the regulations select menu dropdowns and pagination buttons."""

        if interaction.type != discord.InteractionType.component:
            return
        
        custom_id = interaction.data.get("custom_id")
        
        is_select = custom_id in (SELECT_CUSTOM_ID, RESTRICTED_SELECT_CUSTOM_ID)
        is_button = custom_id and custom_id.startswith("regs_")
        
        if not (is_select or is_button):
            return

        selected = None
        if is_select:
            selected = interaction.data["values"][0]
        else:
            selected = custom_id

        buttons = None
        payload = None
        
        if selected in ("discord_rules", "regs_discord_p1"):
            buttons = [
                {"type": 2, "style": 2, "label": "Page 1", "disabled": True, "custom_id": "regs_discord_p1_indicator"},
                {"type": 2, "style": 3, "label": "Next Page", "custom_id": "regs_discord_p2"}
            ]
            payload = build_rules_payload(DISCORD_RULES_P1, buttons)
            
        elif selected == "regs_discord_p2":
            buttons = [
                {"type": 2, "style": 2, "label": "Page 2", "disabled": True, "custom_id": "regs_discord_p2_indicator"},
                {"type": 2, "style": 3, "label": "Next Page", "custom_id": "regs_discord_p1"}
            ]
            payload = build_rules_payload(DISCORD_RULES_P2, buttons)
            
        elif selected in ("ingame_rules", "regs_ingame_p1"):
            buttons = [
                {"type": 2, "style": 2, "label": "Page 1", "disabled": True, "custom_id": "regs_ingame_p1_indicator"},
                {"type": 2, "style": 3, "label": "Next Page", "custom_id": "regs_ingame_p2"}
            ]
            payload = build_rules_payload(INGAME_RULES_P1, buttons)
            
        elif selected == "regs_ingame_p2":
            buttons = [
                {"type": 2, "style": 2, "label": "Page 2", "disabled": True, "custom_id": "regs_ingame_p2_indicator"},
                {"type": 2, "style": 3, "label": "Next Page", "custom_id": "regs_ingame_p3"}
            ]
            payload = build_rules_payload(INGAME_RULES_P2, buttons)
            
        elif selected == "regs_ingame_p3":
            buttons = [
                {"type": 2, "style": 2, "label": "Page 3", "disabled": True, "custom_id": "regs_ingame_p3_indicator"},
                {"type": 2, "style": 3, "label": "Next Page", "custom_id": "regs_ingame_p1"}
            ]
            payload = build_rules_payload(INGAME_RULES_P3, buttons)
            
        elif selected == "banned_weapons":
            payload = build_rules_payload(BANNED_WEAPONS_CONTENT)
        elif selected == "restricted_vehicles":
            payload = build_rules_payload(RESTRICTED_VEHICLES_CONTENT)
        elif selected == "forbidden_roleplays":
            payload = build_rules_payload(FORBIDDEN_ROLEPLAYS_CONTENT)
        elif selected == "safezones_jurisdictions":
            payload = build_rules_payload(SAFEZONES_JURISDICTIONS_CONTENT)
        else:
            return

        token          = self.bot.http.token
        interaction_id = interaction.id
        interaction_token = interaction.token

        resp_type = 4 if is_select else 7

        async with aiohttp.ClientSession() as session:
            resp = await session.post(
                f"https://discord.com/api/v10/interactions/{interaction_id}/{interaction_token}/callback",
                headers={
                    "Authorization": f"Bot {token}",
                    "Content-Type":  "application/json",
                },
                json={
                    "type": resp_type,
                    "data": payload,
                },
            )
            if not resp.ok:
                body = await resp.text()
                log.warning(f"[REGULATIONS] Interaction response failed {resp.status}: {body}")

async def setup(bot: commands.Bot):
    await bot.add_cog(Regulations(bot))