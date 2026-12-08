# Discord group-vote bot (spike)

Play a Choices Matter story in a Discord channel: the bot posts a scene, people vote on buttons, the story moves on. It reuses `web/engine.js` unchanged. Needs Node 20.6 or newer.

## Setup

1. In the [Discord Developer Portal](https://discord.com/developers/applications), create an application and copy its bot token.
2. Invite it to your server with the `bot` and `applications.commands` scopes and the permissions View Channel, Send Messages and Embed Links.
3. Copy `.env.example` to `.env` and fill in the token and your server's ID (enable Developer Mode in Discord, right-click the server, Copy Server ID). `.env` is gitignored.
4. In this folder:

```powershell
npm install
```

```powershell
npm start
```

## Playing

- `/cm play` starts a story; whoever runs it is the host. One game per channel.
- `/cm stop` ends it (host only).
- Everyone can vote and change their vote. Ties are broken at random.
- The host's **Settings** button changes the open vote at any time: close rule (timer, host closes, quorum), timer length, quorum size, and whether counts are live or hidden. The full split always shows after a vote closes.
- **Close now** (host) closes a vote in any mode. A vote with no votes never advances.

## Limits of the spike

- Games live in memory; restarting the bot ends them. No saves, no ending gallery.
- Saga chapters are not offered.
- Corrupted text shows clean, and `{pause}` is ignored.
- The protagonist name is the story's default; there is no name prompt.
- Stories come from `web/stories.json` and are not fully validated here (a story with a choice that leads to a missing node is skipped, with a warning); run `python scripts/validate_story.py` on new ones.

## Tests

From the repository root (no token or `npm install` needed):

```powershell
python -m pytest tests/test_discord_bot.py
```
