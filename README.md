# Bot Scaricatore Video/Canzoni YouTube

Bot Telegram che scarica l'audio da un link YouTube e lo invia come file MP3.
Source originale: [Aledev3/bot_yt_mp3](https://github.com/Aledev3/bot_yt_mp3)
(il bot di t.me/FullUsername0Bot).

> ⚠️ **Versione sistemata (10 dicembre 2026), non pubblicata su GitHub.**
> Il codice originale era del 2023 e non funzionava più: usava
> aiogram 2.x e pytube (abbandonato), con token e credenziali finti
> hardcoded. Vedi `REPORT.md` per il dettaglio dei cambiamenti.
> Usa il bot solo per contenuti che hai il diritto di scaricare:
> non siamo responsabili di alcun tipo di crack video e/o
> infrangimento del copyright.

## Requisiti

- Python 3.9+
- **ffmpeg** installato come programma di sistema (yt-dlp lo usa per
  creare l'mp3):
  - Ubuntu/Debian: `sudo apt install ffmpeg`
  - macOS: `brew install ffmpeg`
  - Windows: scaricarlo da https://ffmpeg.org e metterlo nel PATH

## Installazione

```bash
git clone https://github.com/Aledev3/bot_yt_mp3.git
cd bot_yt_mp3
python -m venv .venv
source .venv/bin/activate   # su Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Configurazione

Copia il file di esempio e compilalo con i tuoi valori:

```bash
cp .env.example .env
```

| Variabile | Dove si trova | Serve a |
|---|---|---|
| `BOT_TOKEN` | @BotFather su Telegram | `bot_yt_mp3_aiogram.py` |
| `OWNER_ID` | il tuo ID utente Telegram (es. @userinfobot) | comando `/post` in entrambi i bot |
| `TELEGRAM_API_ID` / `TELEGRAM_API_HASH` | https://my.telegram.org | solo `bot_yt_tl.py` |

**Non committare mai il file `.env`**: contiene segreti. Esistono
due bot alternativi, ne basta uno: scegli quello che preferisci.

## Avvio

```bash
# Versione aiogram (consigliata)
python bot_yt_mp3_aiogram.py

# Oppure versione Telethon (alternativa)
python bot_yt_tl.py
```

## Uso

- `/start` — presentazione del bot
- Invia un link YouTube (es. `https://www.youtube.com/watch?v=...`)
  e ricevi l'mp3 in chat
- `/source` — link al codice sorgente (solo versione aiogram)
- `/post <testo>` — solo il proprietario (`OWNER_ID`): invia un
  messaggio a tutti gli utenti registrati
- `/download <link>` — solo versione Telethon, alternativa all'invio
  diretto del link

Limite: i file audio sopra i **50 MB** non possono essere inviati
(limite dell'API di Telegram per i bot).

## File del progetto

| File | Cosa fa |
|---|---|
| `bot_yt_mp3_aiogram.py` | Bot con aiogram 3.x + yt-dlp |
| `bot_yt_tl.py` | Bot con Telethon + yt-dlp |
| `requirements.txt` | Dipendenze Python con versioni pin |
| `.env.example` | Modello per la configurazione (da copiare in `.env`) |
| `REPORT.md` | Cosa era rotto e cosa è stato cambiato |
| `user_ids.db` / `user_data.json` | Creati all'avvio: utenti registrati (non committare) |
