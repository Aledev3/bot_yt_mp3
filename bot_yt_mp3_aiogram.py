"""YouTube -> MP3 Telegram bot (aiogram 3.x).

Riscrittura 2026-12-10 del file originale (aiogram 2.x / pytube, 2023).
Cambiamenti principali:
  * aiogram 2.x -> aiogram 3.34 (Router, Dispatcher senza bot nel
    costruttore, dp.include_router(), asyncio.run(), start_polling).
  * pytube (non mantenuto dal 2023) -> yt-dlp (Python API).
  * Token e OWNER_ID da variabili d'ambiente, mai hardcoded.
  * Nessun subprocess con shell=True: yt-dlp e ffmpeg sono invocati
    da yt-dlp stesso, con argomenti (non stringhe di shell).
  * File temporanei in una cartella temp dedicata, sempre ripulita.
  * Import mancanti ripristinati (sqlite3, asyncio).

Requisiti di sistema: Python 3.9+, ffmpeg installato (binario di
sistema, non pacchetto pip) e dipendenze in requirements.txt.

Avvio:  BOT_TOKEN=... python bot_yt_mp3_aiogram.py
         oppure con un file .env (vedi .env.example)
"""

import asyncio
import logging
import os
import re
import shutil
import sqlite3
import tempfile
import urllib.request
from pathlib import Path

import yt_dlp
from aiogram import Bot, Dispatcher, Router, types
from aiogram.enums import ChatAction, ParseMode
from aiogram.filters import Command
from aiogram.types import FSInputFile

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv opzionale: le env si possono
    pass              # impostare anche senza file .env

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
if not BOT_TOKEN:
    raise SystemExit("Manca BOT_TOKEN: impostalo come variabile d'ambiente o in .env")

OWNER_ID_RAW = os.environ.get("OWNER_ID", "")
try:
    OWNER_ID = int(OWNER_ID_RAW) if OWNER_ID_RAW else None
except ValueError:
    logger.warning("OWNER_ID non valido (%r): broadcast disattivato", OWNER_ID_RAW)
    OWNER_ID = None

MAX_MB = 50
DB_PATH = Path(__file__).with_name("user_ids.db")
TEMP_DIR = Path(tempfile.gettempdir()) / "bot_yt_mp3"
TEMP_DIR.mkdir(parents=True, exist_ok=True)

router = Router()


# ---------------------------------------------------------------- database
def create_users_table() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY)"
        )
        conn.commit()


def register_user(user_id: int) -> None:
    with sqlite3.connect(DB_PATH) as conn:
        try:
            conn.execute("INSERT INTO users (id) VALUES (?)", (user_id,))
            conn.commit()
        except sqlite3.IntegrityError:
            pass  # utente gia' registrato


def get_all_user_ids() -> list[int]:
    with sqlite3.connect(DB_PATH) as conn:
        return [row[0] for row in conn.execute("SELECT id FROM users")]


create_users_table()


# ---------------------------------------------------------------- comandi
@router.message(Command("start"))
async def start(message: types.Message) -> None:
    await message.reply(
        "Welcome to the YouTube Music Bot!\n\n"
        "This bot allows you to download audio from YouTube videos "
        "and send them as MP3 files.\n\n"
        "How to use:\n"
        "1. Send me a YouTube video link.\n"
        "2. I will download the audio from the video and send it to "
        "you as an MP3 file.\n\n"
        "Please note:\n"
        "- The audio file size is limited to 50MB due to Telegram "
        "API limits.\n"
        "- Only valid YouTube video links are supported.\n\n"
        "Send me a YouTube video link to get started!"
    )


@router.message(Command("source"))
async def source(message: types.Message) -> None:
    await message.reply(
        "I'm an open source bot! You can find my source code on GitHub:\n\n"
        "[Link to source code](https://github.com/Aledev3/bot_yt_mp3)",
        parse_mode=ParseMode.MARKDOWN,
    )


@router.message(Command("post"))
async def post_to_users(message: types.Message, bot: Bot) -> None:
    """Broadcast solo per il proprietario: /post <testo>."""
    if OWNER_ID is None or message.from_user is None or message.from_user.id != OWNER_ID:
        await message.answer("Non hai il permesso di usare questo comando.")
        return
    if not message.text:
        return
    parts = message.text.split(" ", 1)
    if len(parts) < 2 or not parts[1].strip():
        await message.answer("Uso: /post <testo del messaggio>")
        return
    custom_message = parts[1].strip()  # prima era BROADCAST_MESSAGE, mai definito

    sent = 0
    for user_id in get_all_user_ids():
        try:
            await bot.send_message(user_id, custom_message)
            sent += 1
        except Exception as exc:  # utente bloccato / account cancellato...
            logger.info("Broadcast saltato per %s: %s", user_id, exc)
    await message.answer(f"Broadcast inviato a {sent} utenti.")


# ---------------------------------------------------------------- download
YOUTUBE_RE = re.compile(
    r"(https?://(?:www\.)?(?:youtube\.com|youtu\.be)\S+)"
)


def extract_youtube_link(text: str | None) -> str | None:
    if not text:
        return None
    match = YOUTUBE_RE.search(text)
    return match.group(1) if match else None


def _download_mp3_sync(video_url: str) -> dict | None:
    """Bloccante: va chiamata con asyncio.to_thread(). Ritorna i metadati
    e il percorso del file mp3 dentro TEMP_DIR, oppure None."""
    outtmpl = str(TEMP_DIR / "%(id)s.%(ext)s")
    ydl_opts = {
        "format": "bestaudio/best",
        "outtmpl": outtmpl,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        ],
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(video_url, download=True)
    if not info:
        return None

    mp3_path = Path(ydl.prepare_filename(info)).with_suffix(".mp3")
    if not mp3_path.exists():
        return None

    thumb_path = None
    thumb_url = info.get("thumbnail")
    if thumb_url:
        try:
            thumb_path = TEMP_DIR / f"{info['id']}_thumb.jpg"
            urllib.request.urlretrieve(thumb_url, thumb_path)
        except Exception as exc:
            logger.warning("Thumbnail non scaricata: %s", exc)
            thumb_path = None

    return {
        "path": mp3_path,
        "title": info.get("title") or "Audio YouTube",
        "performer": info.get("uploader") or info.get("artist") or "",
        "duration": info.get("duration"),
        "thumb": thumb_path,
    }


@router.message()
async def handle_text(message: types.Message, bot: Bot) -> None:
    if message.from_user is None or not message.text:
        return
    register_user(message.from_user.id)

    youtube_link = extract_youtube_link(message.text)
    if not youtube_link:
        await message.answer("Please provide a valid YouTube link.")
        return

    waiting = await message.reply("Please wait, I'm processing your request...")
    await bot.send_chat_action(message.chat.id, ChatAction.UPLOAD_DOCUMENT)

    try:
        result = await asyncio.to_thread(_download_mp3_sync, youtube_link)
    except Exception as exc:
        logger.exception("Download fallito per %s", youtube_link)
        await waiting.edit_text(f"Sorry, unable to extract audio: {exc}")
        return

    if result is None:
        await waiting.edit_text("Sorry, unable to extract audio from the provided video.")
        return

    mp3_path: Path = result["path"]
    try:
        size_mb = mp3_path.stat().st_size / (1024 * 1024)
        if size_mb > MAX_MB:
            await waiting.edit_text(
                "The audio file exceeds the 50MB limit and cannot be sent."
            )
            return
        thumb = FSInputFile(result["thumb"]) if result["thumb"] else None
        await bot.send_audio(
            message.chat.id,
            audio=FSInputFile(mp3_path),
            title=result["title"][:64],
            performer=result["performer"][:64] or None,
            duration=result["duration"],
            thumb=thumb,
        )
        await waiting.delete()
    except Exception as exc:
        logger.exception("Invio audio fallito")
        await waiting.edit_text(f"Errore durante l'invio dell'audio: {exc}")
    finally:
        # Pulizia: file mp3 e thumbnail temporanei
        for p in (mp3_path, result["thumb"]):
            if p:
                try:
                    Path(p).unlink(missing_ok=True)
                except OSError:
                    pass


# ---------------------------------------------------------------- avvio
async def main() -> None:
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
