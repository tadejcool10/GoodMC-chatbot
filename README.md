# Gemini Discord Bot

A Discord bot that chats via Google's Gemini API and remembers conversation
history (per-channel or per-user), persisted to disk so it survives restarts.

## Features

- Replies when **mentioned** (`@YourBot hey there`) or DM'd directly
- Also works as an explicit command: `!ai chat <message>`
- Remembers context — Gemini sees prior turns of the conversation
- `!ai reset` clears memory for the current conversation
- Replies use Discord's native "reply" feature (shows the little arrow back
  to the message it's answering)
- Can talk to **other bots**, with a built-in loop guard (`BOT_REPLY_LIMIT`)
  so two bots don't end up replying to each other forever

## Setup

1. **Create a Discord application & bot**
   - Go to https://discord.com/developers/applications → New Application
   - Go to the "Bot" tab → Reset Token → copy it (this is `DISCORD_TOKEN`)
   - Under "Privileged Gateway Intents", enable **Message Content Intent**
   - Go to "OAuth2 → URL Generator", check `bot`, and under bot permissions
     check at least: Send Messages, Read Message History, Read Messages/View
     Channels. Use the generated URL to invite the bot to your server.

2. **Get a Gemini API key**
   - https://aistudio.google.com/apikey → create a key (this is `GEMINI_API_KEY`)

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure**
   ```bash
   cp .env.example .env
   # then edit .env and fill in DISCORD_TOKEN and GEMINI_API_KEY
   ```

5. **Run**
   ```bash
   python bot.py
   ```

## Usage

- `@YourBot what's the weather like on Mars?` — mention it anywhere
- Direct message it — no mention needed in DMs
- `!ai chat tell me a joke` — same thing via command
- `!ai reset` — wipes memory for that channel (or user, if `MEMORY_SCOPE=user`)

## Notes on talking to other bots

`TALK_TO_BOTS=true` (the default) lets this bot respond to messages from
other bots, not just humans — useful if you want two AI bots to converse.
To be safe:

- `BOT_REPLY_LIMIT` caps how many **consecutive** bot-to-bot replies happen
  in a row before this bot goes quiet again (resets as soon as a human
  speaks). Raise or lower this in `.env`.
- Since every reply is a real Gemini API call, an unattended bot-to-bot
  conversation will use up API quota — keep an eye on usage, or set
  `TALK_TO_BOTS=false` if you only want it responding to people.

## Files

- `bot.py` — the bot itself
- `memory_store.py` — simple JSON-backed conversation memory
- `memory.json` — created automatically at runtime, holds the actual history
- `.env` — your secrets/config (don't commit this)
