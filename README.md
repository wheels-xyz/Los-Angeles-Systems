# Los Angeles Systems

This is the Discord bot I run for my Los Angeles Roleplay (ER:LC) server. It handles most
of the day-to-day stuff — staff shifts, moderation and punishments, applications, tickets,
the economy, sessions, verification, and so on — and hooks into the in-game server through
the PRC / ER:LC API.

It's built on discord.py using Components V2 (LayoutView, no embeds) with MongoDB through
motor. The cogs live in `cogs/` and get hot-loaded with cogwatch, so I can edit one and it
reloads without restarting the whole bot. Anything shared — the config IDs, the emoji
registry, the UI builders, permission tiers, the API wrappers and the punishment pipeline —
sits in `erlc_common.py`, and the cogs are mostly thin layers on top of that.

## Setup

You'll need Python 3.11 or newer.

```bash
pip install -r requirements.txt
```

Copy the example env file and put your own values in it:

```bash
cp .env.example .env
```

| key | what it is |
| --- | --- |
| `TOKEN` | Discord bot token |
| `PRC_SERVER_KEY` | ER:LC private server API key |
| `MONGO_URL` | MongoDB connection string |

Then run it:

```bash
python main.py
```

## Notes

- There's no `/setup` command — the guild, channel, role and emoji IDs are hardcoded in
  `erlc_common.py` (and a handful of the cogs). If you're standing this up on a different
  server, that's the first file to go through.
- Times are handled in US-Eastern with DST worked out by hand, so there's no pytz/tzdata
  dependency to deal with.
- `jishaku` loads automatically if it's installed. I keep it around for debugging but it's
  not required to run the bot.

## License

MIT — do whatever you want with it. See [LICENSE](LICENSE).
