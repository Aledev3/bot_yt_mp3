"""YouTube -> MP3 bot con Telethon (versione sistemata, minima).

Sistemazione 2026-12-10 del file originale (2023). Cambiamenti:
  * api_id / api_hash / owner_id da variabili d'ambiente (prima erano
    valori finti hardcoded: api_id=2, api_hash='di183s').
  * Percorso Android hardcoded /storage/emulated/0/spammerBot/...
    sostituito da una cartella temporanea (tempfile) ripulita sempre.
  * Rimossa la doppia conversione: yt-dlp con FFmpegExtractAudio
    produce gia' l'mp3, non serve piu' un secondo passaggio ffmpeg
    (e quindi spariscono gli import ffmpeg e subprocess).
  * Un solo handler NewMessage (prima ce n'erano due duplicati con
    lo stesso nome handle_message: il secondo sovrascriveva il primo).
  * event.text puo' essere None: ora si usa event.raw_text con guardia.
  * except: pass sostituito da logging + messaggio d'errore all'utente.
  * Rimosso os.system("clear") del comando /clear (cancellava il
    terminale del server, inutile e pericoloso).
  * Durata mancante gestita (info.get('duration')), tempo stimato
    espresso correttamente in minuti/secondi.
  * Il file viene inviato come audio, non come messaggio vocale
    (prima voice=True su un mp3 musicale).

Requisiti di sistema: Python 3.9+, ffmpeg installato (binario di
sistema) e dipendenze in requirements.txt.

Avvio:  TELEGRAM_API_ID=... TELEGRAM_API_HASH=... python bot_yt_tl.py
         oppure con un file .env (vedi .env.example)
"""

import asyncio
import json
import logging
import os
import tempfile
from pathlib import Path

import yt_dlp
from telethon import TelegramClient, events
from telethon.tl.types import DocumentAttributeAudio

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

API_ID_RAW = os.environ.get("TELEGRAM_API_ID", "")
API_HASH = os.environ.get("TELEGRAM_API_HASH", "")
if not API_ID_RAW or not API_HASH:
    raise SystemExit(
        "Mancano TELEGRAM_API_ID / TELEGRAM_API_HASH: "
        "impostali come variabili d'ambiente o in .env"
    )
try:
    API_ID = int(API_ID_RAW)
except ValueError:
    raise SystemExit("TELEGRAM_API_ID deve essere un numero intero")

OWNER_ID_RAW = os.environ.get("OWNER_ID", "")
OWNER_ID = int(OWNER_ID_RAW) if OWNER_ID_RAW.isdigit() else None

DATA_FILE = Path(__file__).with_name("user_data.json")
MAX_MB = 50

client = TelegramClient("bot_yt_tl", API_ID, API_HASH)

# Un solo lock per chat: evita download duplicati in parallelo.
downloading_chats: set[int] = set()


def load_data() -> list[int]:
    try:
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_data(data: list[int]) -> None:
    DATA_FILE.write_text(json.dumps(data), encoding="utf-8")


user_data = load_data()


@client.on(events.NewMessage(pattern="/start"))
async def start_handler(event):
    user_id = event.sender_id
    if user_id not in user_data:
        user_data.append(user_id)
        save_data(user_data)
    await event.respond(
        "Ciao, mandami un link di YouTube e ti mandero' il file come mp3"
    )


@client.on(events.NewMessage(pattern="/post"))
async def post_handler(event):
    if OWNER_ID is None or event.sender_id != OWNER_ID:
        return
    if event.reply_to_msg_id:
        replied_msg = await event.get_reply_message()
        for user_id in user_data:
            try:
                await replied_msg.forward_to(user_id)
            except Exception as exc:
                logger.info("Forward saltato per %s: %s", user_id, exc)
        await event.respond("Messaggio inviato a tutti gli utenti.")
    else:
        await event.respond(
            "Rispondi al messaggio che vuoi inviare a tutti gli utenti."
        )


def _download_mp3_sync(video_url: str, tmpdir: str) -> dict | None:
    """Bloccante: va chiamata con asyncio.to_thread()."""
    ydl_opts = {
        "format": "bestaudio/best",
        "outtmpl": os.path.join(tmpdir, "%(id)s.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "320",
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
    return {
        "path": mp3_path,
        "title": info.get("title") or "Audio YouTube",
        "performer": info.get("uploader") or info.get("creator") or "",
        "duration": info.get("duration"),
    }


async def download_and_send_audio(event, video_url: str) -> None:
    chat_id = event.chat_id
    if chat_id in downloading_chats:
        return
    downloading_chats.add(chat_id)
    try:
        status_msg = await event.respond("Sto scaricando la musica, attendi...")
        with tempfile.TemporaryDirectory(prefix="bot_yt_mp3_") as tmpdir:
            try:
                result = await asyncio.to_thread(
                    _download_mp3_sync, video_url, tmpdir
                )
            except Exception as exc:
                logger.exception("Download fallito per %s", video_url)
                await status_msg.edit(f"Errore durante il download: {exc}")
                return
            if result is None:
                await status_msg.edit(
                    "Errore durante la conversione dell'audio in formato MP3."
                )
                return

            mp3_path: Path = result["path"]
            if mp3_path.stat().st_size / (1024 * 1024) > MAX_MB:
                await status_msg.edit(
                    "Il file audio supera il limite di 50MB e non puo' essere inviato."
                )
                return

            duration = result["duration"] or 0
            if duration >= 60:
                eta = f"{duration / 60:.1f} minuti"
            else:
                eta = f"{duration} secondi"
            await client.send_file(
                chat_id,
                mp3_path,
                attributes=[
                    DocumentAttributeAudio(
                        duration=duration,
                        title=result["title"],
                        performer=result["performer"] or None,
                    )
                ],
            )
            await status_msg.edit(f"Download completato! Durata: {eta}")
            # La TemporaryDirectory ripulisce mp3 e file intermedi.
    finally:
        downloading_chats.discard(chat_id)


@client.on(events.NewMessage)
async def handle_message(event):
    """Unico handler per i messaggi: /download, link YouTube diretti."""
    text = event.raw_text or ""
    text = text.strip()
    if not text:
        return
    if text.startswith("/download"):
        parts = text.split(maxsplit=1)
        if len(parts) < 2:
            await event.respond("Uso: /download <link YouTube>")
            return
        await download_and_send_audio(event, parts[1].strip())
    elif text.startswith(
        (
            "http://www.youtube.com/",
            "https://www.youtube.com/",
            "http://youtu.be/",
            "https://youtu.be/",
        )
    ):
        await download_and_send_audio(event, text)


if __name__ == "__main__":
    with client:
        print("bot on ok")
        client.run_until_disconnected()
