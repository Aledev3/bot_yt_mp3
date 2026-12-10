# Report — sistemazione di Aledev3/bot_yt_mp3

Data: 10 dicembre 2026. Lavoro fatto **solo in locale** in questa cartella:
**nulla è stato pubblicato su GitHub** e il repository remoto non è stato toccato.
File originali scaricati da `raw.githubusercontent.com/Aledev3/bot_yt_mp3/main/`.

## Cosa era obsoleto / rotto

### Librerie
| Libreria | Prima | Ora | Perché |
|---|---|---|---|
| aiogram | 2.x (`aiogram.contrib.middlewares.logging`, `executor.start_polling`, `@dp.message_handler`, `ParseMode` da `aiogram.types`) | **3.34.0** | La 2.x non è più supportata; le API usate non esistono più nella 3.x |
| pytube | usato per titolo/autore/thumbnail | **rimosso → yt-dlp 2026.12.6** | pytube fermo alla 15.0.0 (7 mag 2023), non mantenuto, si rompe spesso con YouTube |
| yt-dlp | usato solo via `subprocess` con `shell=True` | **2026.12.6, API Python** | `shell=True` con l'URL dell'utente dentro la stringa di comando è un rischio di command injection |
| Telethon | 1.x (versione non fissata) | **1.46.0** | Il repo GitHub di Telethon è archiviato (feb 2026), sviluppo su Codeberg; la 1.46.0 è l'ultima su PyPI |
| ffmpeg | importato (`import ffmpeg`) ma mai usato | **rimosso dagli import** | Resta necessario come **binario di sistema** (yt-dlp lo chiama per fare l'mp3) |

### Bug nel codice originale
- **`bot_yt_mp3_aiogram.py`**: mancavano gli import di `sqlite3` e `asyncio`
  (usati ma mai importati → `NameError` all'avvio); `BROADCAST_MESSAGE`
  usato in `/post` ma mai definito → `NameError`; token hardcoded
  (`bot_token = 'token'`); `OWNER_ID` hardcoded; file temporanei
  `temp_audio(N).mp3` creati nella cartella corrente con contatore globale
  (collisioni se due utenti scaricano insieme); la thumbnail veniva passata
  come URL a `send_audio` (aiogram vuole un file); nessun controllo che
  il download fosse davvero riuscito prima di cancellare/inviare.
- **`bot_yt_tl.py`**: credenziali finte hardcoded (`api_id = 2`,
  `api_hash = 'di183s'`); percorso Android hardcoded
  `/storage/emulated/0/spammerBot/convert_mp3` (non esiste su un server);
  **doppia conversione**: yt-dlp estraeva già l'mp3 e poi un secondo
  `ffmpeg` riconvertiva il file (spesso con il nome sbagliato, perché
  `prepare_filename` restituisce l'estensione originale, non sempre
  `.webm`); **due handler `handle_message` duplicati** — in Python il
  secondo sovrascrive il primo, quindi il link diretto non funzionava
  più (restava solo `/download`); `except: pass` nascondeva ogni errore;
  `event.text` può essere `None` → crash su `.startswith`;
  `os.system("clear")` nel comando `/clear` cancellava il terminale del
  server; tempo stimato sbagliato (`duration / 60` etichettato come
  "secondi"); `duration` poteva essere `None`; file inviato con
  `voice=True` anche se è musica, non un vocale.
- **Nessun `requirements.txt`** e README che diceva di installare solo
  `pytube` e `aiogram` con `pip install ... -I`.

## Cosa ho cambiato, file per file

### `bot_yt_mp3_aiogram.py` (riscritto per aiogram 3.34)
- `Router` + `Dispatcher()` senza bot nel costruttore + `dp.include_router(router)`
  + `asyncio.run(main())` con `dp.start_polling(bot)`; decoratori
  `@router.message(Command(...))` al posto di `@dp.message_handler`.
- `ParseMode` da `aiogram.enums`, `ChatAction.UPLOAD_DOCUMENT`.
- pytube eliminato: titolo/autore/thumbnail e download fatti con
  `yt_dlp.YoutubeDL` (formato `bestaudio/best`, postprocessor
  `FFmpegExtractAudio` mp3 192k, `noplaylist=True`), eseguito in
  `asyncio.to_thread` per non bloccare il bot.
- `BOT_TOKEN` e `OWNER_ID` da variabili d'ambiente / `.env`; se manca il
  token il programma si ferma con un messaggio chiaro. `/post` controlla
  l'owner dentro l'handler e richiede il testo (`/post <testo>`) —
  `BROADCAST_MESSAGE` rimosso.
- Import `sqlite3`/`asyncio` ripristinati; DB gestito con context manager.
- File temporanei in cartella temp dedicata (`tempfile.gettempdir()/bot_yt_mp3`),
  cancellati in `finally` insieme alla thumbnail; limite 50 MB controllato
  prima dell'invio; errori loggati e comunicati all'utente.

### `bot_yt_tl.py` (sistemazione minima e sicura)
- `TELEGRAM_API_ID` / `TELEGRAM_API_HASH` / `OWNER_ID` da env/`.env`;
  avvio bloccato con messaggio chiaro se mancano.
- Percorso temporaneo con `tempfile.TemporaryDirectory` (ripulita sempre).
- Rimossa la seconda conversione ffmpeg e gli import `ffmpeg`/`subprocess`;
  yt-dlp produce direttamente l'mp3.
- **Un solo handler** `handle_message` che gestisce sia `/download <link>`
  sia il link YouTube diretto; guardia su `event.raw_text` vuoto/`None`.
- `except: pass` → logging + messaggio d'errore in chat.
- Rimosso `os.system("clear")` (e il comando `/clear`).
- Tempo stimato corretto (minuti se ≥ 60 s, altrimenti secondi);
  `duration=None` gestita; limite 50 MB aggiunto; file inviato come
  audio (non più `voice=True`).

### `requirements.txt` (nuovo)
`aiogram>=3.34,<4`, `yt-dlp>=2026.12.6`, `telethon>=1.46`,
`python-dotenv>=1.0`. `ffmpeg-python` **non** incluso: non serve,
serve il binario ffmpeg di sistema (vedi README).

### `.env.example` (nuovo)
Modello con `BOT_TOKEN`, `OWNER_ID`, `TELEGRAM_API_ID`, `TELEGRAM_API_HASH`.
Il `.env` vero non va mai committato.

### `.gitignore` (nuovo)
Esclude `.env`, `*.session`, `user_ids.db`, `user_data.json`, `__pycache__`, `.venv/`.

### `README.md` (riscritto)
Installazione con venv + `pip install -r requirements.txt`, tabella delle
variabili d'ambiente, avvio dei due bot, comandi, limite 50 MB, nota sul
copyright.

## Test eseguiti (in locale, 10 dicembre 2026)

| Test | Esito |
|---|---|
| `python3 -m py_compile` su entrambi i file (Python 3.12.3) | ✅ OK |
| venv temporaneo + `pip install -r requirements.txt` | ✅ OK — aiogram **3.34.0**, yt-dlp **2026.12.6**, Telethon **1.46.0**, python-dotenv 1.2.4 |
| Import dei due moduli con token/credenziali fittizie | ✅ OK — aiogram: 4 handler registrati sul router; Telethon: client creato senza avviare la connessione |
| `ffmpeg` di sistema presente su questa macchina | ✅ `/usr/bin/ffmpeg` |
| Ricerca residui legacy (`aiogram.contrib`, `executor`, `pytube` come codice) | ✅ nessuno — restano solo citazioni nel docstring/report |

Il venv di test è stato cancellato; i file di test generati all'import
(`bot_yt_tl.session`, `user_ids.db`) sono stati rimossi dalla cartella.

## Cosa NON ho potuto testare

- **Avvio vero dei bot**: serve un `BOT_TOKEN` reale (aiogram) e
  `TELEGRAM_API_ID`/`TELEGRAM_API_HASH` reali (Telethon). Non sono stati
  chiesti né usati token reali, e nessun bot è stato eseguito.
- **Download reale da YouTube**: serve yt-dlp live + ffmpeg + rete verso
  YouTube; il percorso di download/conversione/invio è lo stesso usato
  da yt-dlp, ma non è stato provato con un video vero.
- **Invio su Telegram**: serve un bot attivo e una chat; non testato
  (limite 50 MB, thumbnail, `send_audio`/`send_file`).
- **Broadcast `/post`**: serve più di un utente registrato nel DB.
- **Telethon su Codeberg**: la 1.46.0 è l'ultima su PyPI; eventuali
  versioni successive vivono solo su Codeberg e non sono state verificate.

## Per pubblicare (quando vorrai)

```bash
cd bot_yt_mp3-fixed
# controlla che non ci siano segreti, poi copia i file nel repo e:
git add bot_yt_mp3_aiogram.py bot_yt_tl.py requirements.txt .env.example .gitignore README.md REPORT.md
git commit -m "Aggiorna ad aiogram 3, sostituisci pytube con yt-dlp, fix sicurezza"
git push
```

Non farlo finché non hai testato almeno un download con il tuo token.
