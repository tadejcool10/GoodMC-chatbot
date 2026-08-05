import os
import asyncio
import logging

import discord
from discord.ext import commands
import google.generativeai as genai
from dotenv import load_dotenv

from memory_store import MemoryStore

# ---------------------------------------------------------------------------
# Config (all overridable via .env)
# ---------------------------------------------------------------------------
load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")
COMMAND_PREFIX = os.getenv("COMMAND_PREFIX", "!ai")
MAX_HISTORY_TURNS = int(os.getenv("MAX_HISTORY_TURNS", "20"))
MEMORY_SCOPE = os.getenv("MEMORY_SCOPE", "channel")  # "channel" or "user"
TALK_TO_BOTS = os.getenv("TALK_TO_BOTS", "true").lower() == "true"
BOT_REPLY_LIMIT = int(os.getenv("BOT_REPLY_LIMIT", "4"))  # loop guard, see below
SYSTEM_PROMPT = os.getenv(
    "SYSTEM_PROMPT",
    "You are a helpful, friendly assistant chatting in a Discord server. "
    "Keep replies concise unless asked for detail.",
)

if not DISCORD_TOKEN or not GEMINI_API_KEY:
    raise RuntimeError(
        "Missing DISCORD_TOKEN or GEMINI_API_KEY. Copy .env.example to .env "
        "and fill both in."
    )

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("gemini-discord-bot")

# ---------------------------------------------------------------------------
# Gemini setup
# ---------------------------------------------------------------------------
genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel(GEMINI_MODEL, system_instruction=SYSTEM_PROMPT)

memory = MemoryStore(path="memory.json", max_turns=MAX_HISTORY_TURNS)

# Counts consecutive bot-only exchanges per conversation key so two bots
# can't end up replying to each other forever. Resets whenever a human speaks.
_consecutive_bot_replies: dict[str, int] = {}

# ---------------------------------------------------------------------------
# Discord bot setup
# ---------------------------------------------------------------------------
intents = discord.Intents.default()
intents.message_content = True  # required to read message text

bot = commands.Bot(
    command_prefix=COMMAND_PREFIX + " ",
    intents=intents,
    help_command=None,
)


def memory_key(message: discord.Message) -> str:
    """Decide whether memory is scoped per-channel or per-user."""
    if MEMORY_SCOPE == "user":
        return f"user:{message.author.id}"
    return f"channel:{message.channel.id}"


def history_to_gemini(history: list) -> list:
    """Convert our stored history into Gemini's chat history format."""
    return [{"role": h["role"], "parts": [h["content"]]} for h in history]


async def ask_gemini(key: str, prompt: str) -> str:
    """Send a prompt to Gemini, including this key's remembered history."""
    history = memory.get_history(key)
    chat = model.start_chat(history=history_to_gemini(history))

    # google-generativeai's SDK is synchronous; run it off the event loop
    # so the bot doesn't block while waiting on the API.
    response = await asyncio.to_thread(chat.send_message, prompt)

    reply = (response.text or "").strip() or "(Gemini returned an empty response.)"
    memory.add_exchange(key, prompt, reply)
    return reply


async def send_long_message(target_message: discord.Message, text: str):
    """
    Reply directly to target_message (shows the little reply arrow in
    Discord), splitting into multiple messages if over the 2000-char cap.
    """
    limit = 2000
    chunks = [text[i : i + limit] for i in range(0, len(text), limit)] or [""]
    await target_message.reply(chunks[0], mention_author=False)
    for chunk in chunks[1:]:
        await target_message.channel.send(chunk)


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------
@bot.event
async def on_ready():
    log.info(f"Logged in as {bot.user} (id={bot.user.id})")


@bot.event
async def on_message(message: discord.Message):
    # Only ever ignore ourselves — never our own past messages re-triggering.
    if message.author.id == bot.user.id:
        return

    # Other bots are optionally allowed to talk to this bot.
    if message.author.bot and not TALK_TO_BOTS:
        return

    # Let explicit commands (!ai chat / !ai reset) still run
    await bot.process_commands(message)

    is_mentioned = bot.user in message.mentions
    is_dm = isinstance(message.channel, discord.DMChannel)

    if not (is_mentioned or is_dm):
        return

    key = memory_key(message)

    # --- Loop guard -------------------------------------------------
    # If this message came from a bot, bump the consecutive-bot-reply
    # counter for this conversation. Once it crosses BOT_REPLY_LIMIT,
    # stay quiet so two bots can't mention each other forever.
    # Any human message resets the counter back to zero.
    if message.author.bot:
        count = _consecutive_bot_replies.get(key, 0) + 1
        _consecutive_bot_replies[key] = count
        if count > BOT_REPLY_LIMIT:
            log.info(f"Bot-reply limit hit for {key}; staying quiet until a human speaks.")
            return
    else:
        _consecutive_bot_replies[key] = 0

    content = message.content
    for mention in message.mentions:
        content = content.replace(f"<@{mention.id}>", "")
        content = content.replace(f"<@!{mention.id}>", "")
    content = content.strip()

    if not content:
        return

    async with message.channel.typing():
        try:
            reply = await ask_gemini(key, content)
        except Exception as e:
            log.exception("Gemini request failed")
            reply = f"Sorry, I hit an error talking to Gemini: `{e}`"

    await send_long_message(message, reply)


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------
@bot.command(name="chat")
async def chat_command(ctx: commands.Context, *, prompt: str):
    """Chat with Gemini, e.g. `!ai chat what's the capital of France?`"""
    key = memory_key(ctx.message)
    async with ctx.typing():
        try:
            reply = await ask_gemini(key, prompt)
        except Exception as e:
            log.exception("Gemini request failed")
            reply = f"Sorry, I hit an error talking to Gemini: `{e}`"
    await send_long_message(ctx.message, reply)


@bot.command(name="reset")
async def reset_memory(ctx: commands.Context):
    """Wipe the bot's memory for this conversation."""
    key = memory_key(ctx.message)
    memory.reset(key)
    await ctx.send("🧠 Memory cleared for this conversation.")


if __name__ == "__main__":
    bot.run(DISCORD_TOKEN)
