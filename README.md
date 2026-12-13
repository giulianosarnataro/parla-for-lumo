# Parla — modalità vocale per Lumo (non ufficiale)

*English: [README.en.md](README.en.md)*

> Parla è un progetto indipendente e open source. Non è affiliato a Proton AG
> né da essa approvato. "Lumo" e "Proton" sono marchi di Proton AG.

Conversazione vocale a mani libere con **Lumo** (`lumo.proton.me`). Microfono,
riconoscimento vocale e sintesi vocale girano **solo sul tuo computer**: nessun
file audio lascia la tua macchina. A Lumo arriva solo il **testo** trascritto,
esattamente come se lo avessi scritto tu.

```
 microfono ──► Silero VAD ──► Whisper (OpenVINO) ──► testo ─┐
                                                           │  WebSocket 127.0.0.1
 altoparlanti ◄── Pocket TTS ◄── frasi pulite ◄────────────┤
                                                       ▼
                                 estensione del browser ◄──► pagina di Lumo
                                 (scrive il prompt, legge la risposta dal DOM)
```

## Perché un'estensione e non Playwright

Ho scelto **estensione Manifest V3 + server Python locale** invece di Playwright:

- **Nessun segnale da browser automatizzato.** Playwright avvia Chromium con
  flag e caratteristiche di automazione riconoscibili: le pagine protette da
  sistemi anti-bot possono chiedere verifiche o bloccare il login. L'estensione
  gira nel **tuo** browser normale, con la **tua** sessione Proton già aperta.
- **Avvio più semplice:** niente browser separato da scaricare né profilo da
  gestire. Avvii il server, apri Lumo come sempre, fine.
- **Separazione netta:** il browser si occupa solo della pagina; tutto l'audio
  sta nel processo Python, che non ha bisogno di accedere alla rete.

## Struttura del progetto

```
parla/
├── run.py                     # avvio del server (a mano, o da Chrome con --native)
├── README.en.md               # documentazione in inglese (GitHub)
├── PRIVACY.md                 # informativa privacy (richiesta dal Chrome Web Store)
├── store/                     # testi e immagini per la scheda del Chrome Web Store
├── .github/workflows/         # controlli automatici su GitHub
├── INSTALLA.bat               # installazione/aggiornamento completo con doppio clic (Windows)
├── setup_windows.ps1          # lo script eseguito da INSTALLA.bat
├── install_windows.ps1        # avvio automatico del server con Chrome/Edge/Brave
├── install_unix.sh            # lo stesso per macOS e Linux
├── native/                    # programma di avvio usato da Chrome
├── requirements.txt           # dipendenze principali
├── requirements-kokoro.txt    # opzionale: motore TTS Kokoro
├── requirements-piper.txt     # opzionale: voci Piper (licenza GPL-3.0)
├── LICENSE                    # MIT, per il codice di questo progetto
├── THIRD_PARTY_NOTICES.md     # licenze e attribuzioni dei componenti esterni
├── scripts/
│   └── download_models.py     # scarica Silero, Whisper e voci in ./models
├── server/
│   ├── config.py              # impostazioni (persistite in settings.json)
│   ├── main.py                # FastAPI: pannello + WebSocket /ws/ui e /ws/bridge
│   ├── orchestrator.py        # macchina a stati della conversazione, barge-in
│   ├── audio_input.py         # microfono, segmentazione VAD, filtro anti-eco
│   ├── vad.py                 # Silero VAD su onnxruntime (senza PyTorch)
│   ├── stt.py                 # Whisper via OpenVINO o faster-whisper + filtro allucinazioni
│   ├── tts.py                 # motori Pocket TTS, Piper, Kokoro + time-stretch
│   ├── player.py              # riproduzione interrompibile all'istante
│   └── text_clean.py          # pulizia Markdown/URL/codice prima del TTS
├── extension/                 # estensione Chrome/Edge/Brave (Manifest V3)
│   ├── manifest.json
│   ├── background.js          # service worker: WebSocket verso 127.0.0.1
│   ├── content.js             # pulsante in pagina, invio prompt, lettura in streaming
│   ├── selectors.js           # selettori DOM di Lumo (da adattare se cambiano)
│   └── panel/                 # pannello di controllo (dentro Lumo e su 127.0.0.1:8765)
│       ├── index.html
│       ├── style.css
│       └── app.js
├── tests/test_text_clean.py
└── models/                    # creata da download_models.py
```

## Installazione rapida (Windows)

1. Estrai lo zip dove preferisci, per esempio sul Desktop.
2. **Doppio clic su `INSTALLA.bat`.** Lo script:
   - trova Python 3.10–3.13; se manca, chiede il permesso di installare
     Python 3.12 con winget;
   - crea l'ambiente `.venv` e installa le librerie (PyTorch in versione solo
     processore);
   - scarica i modelli, circa 2 GB: Silero VAD, Whisper large-v3-turbo per la
     grafica Intel e la voce Giovanni di Pocket TTS;
   - configura l'avvio automatico del server con Chrome, Edge o Brave;
   - apre `chrome://extensions` e copia negli appunti il percorso della
     cartella `extension`.
3. In `chrome://extensions` attiva **Modalità sviluppatore**, scegli **Carica
   estensione non pacchettizzata** e incolla il percorso con Ctrl+V.
4. Chiudi e riapri il browser, poi apri `lumo.proton.me`.

Per **aggiornare**, estrai la nuova versione sopra quella vecchia (`.venv`,
`models` e `settings.json` restano) e rilancia `INSTALLA.bat`: salta ciò che
c'è già. Opzioni: `INSTALLA.bat -Piper` installa anche Piper (licenza GPL-3.0) e le sue voci di riserva,
`INSTALLA.bat -SkipModels` salta i modelli.

## Pubblicare su GitHub

Il repository è già pronto:
- `.gitignore` esclude modelli, ambiente Python, impostazioni e log personali;
- `LICENSE` (MIT), `THIRD_PARTY_NOTICES.md`, `PRIVACY.md` e `README.en.md`
  sono in inglese o bilingui;
- `.github/workflows/checks.yml` controlla a ogni modifica la sintassi di
  Python e JavaScript, esegue i test e verifica che il pacchetto per lo store
  si costruisca.

```
git init
git add .
git commit -m "Parla 3.0"
git branch -M main
git remote add origin https://github.com/<tuo-utente>/parla-for-lumo.git
git push -u origin main
```

Dopo la pubblicazione puoi aggiungere `"homepage_url": "https://github.com/<tuo-utente>/parla-for-lumo"`
in `extension/manifest.json`.

La chiave pubblica in `manifest.json` (campo `key`) serve solo a fissare l'ID
della versione caricata a mano. Non è un segreto e si può pubblicare.

## Pubblicare sul Chrome Web Store

1. `python scripts/build_store_package.py` crea
   `dist/parla-chrome-web-store.zip`, senza il campo `key` perché lo store
   assegna il proprio ID.
2. Registrati nella *Chrome Web Store Developer Dashboard* (quota una tantum di
   5 dollari) e carica lo zip.
3. Copia nella dashboard i testi pronti in **`store/LISTING.md`**: descrizioni
   in italiano e inglese, scopo unico, giustificazione di ogni permesso,
   dichiarazioni sull'uso dei dati e note per la revisione. Le immagini sono in
   `store/`:
   - `screenshot-1280x800.png`
   - `promo-440x280.png`

   L'icona è `extension/icons/icon128.png`.
4. Come informativa sulla privacy indica il link a `PRIVACY.md` nel tuo
   repository GitHub.
5. Dopo l'approvazione aggiungi l'ID assegnato dallo store come nuova riga in
   `extension/extension-id.txt` e rilancia `INSTALLA.bat`, così anche la
   versione dello store può avviare il programma locale.

Nome e descrizione dell'estensione sono in `extension/_locales/` (italiano e
inglese). Il nome segue le regole sui marchi: un nome proprio ("Parla"), "per
Lumo" solo per indicare la compatibilità e "non ufficiale" per non suggerire
un'approvazione di Proton.

Anche con l'estensione sullo store, chi la usa deve eseguire `INSTALLA.bat`:
un'estensione non può installare Python né scaricare i modelli da sola.

## Passare da "Lumo Voice" (2.x) a Parla (3.0)

L'ID dell'estensione non cambia. Cambiano invece il nome del programma locale
e il nome con cui si registra presso il browser (`com.parla.server`). Quindi:

1. Estrai Parla in una nuova cartella, per esempio `Desktop\parla`.
2. **Per non riscaricare 2 GB di modelli**, sposta la cartella `models` (e se
   vuoi `settings.json`) dalla vecchia cartella `lumo-voice` a quella nuova.
3. Doppio clic su `INSTALLA.bat` nella nuova cartella. Rimuove da solo la
   vecchia registrazione `com.lumovoice.server`.
4. In `chrome://extensions` rimuovi la vecchia estensione e carica la cartella
   `parla\extension`.
5. Quando tutto funziona, puoi eliminare la vecchia cartella `lumo-voice`.

## Installazione manuale
## Installazione manuale

Serve **Python 3.10, 3.11 o 3.12** (alcune librerie audio non hanno ancora
pacchetti pronti per versioni più recenti) e un browser basato su Chromium
(Chrome, Edge, Brave, Vivaldi) versione 116 o successiva.

### 1. Dipendenze di sistema

| Sistema | Comando |
|---|---|
| **Windows** | niente da installare: PortAudio è incluso in `sounddevice` |
| **macOS** | niente da installare. Al primo avvio concedi al Terminale l'accesso al microfono |
| **Debian/Ubuntu** | `sudo apt install python3-venv libportaudio2` |
| **Fedora** | `sudo dnf install portaudio` |
| **Arch** | `sudo pacman -S portaudio` |

### 2. Ambiente Python

```bash
cd parla
python -m venv .venv
# Windows:        .venv\Scripts\activate
# macOS / Linux:  source .venv/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
opt_in_out --opt_out
```

- La prima riga di `pip` installa PyTorch in versione **solo CPU**, molto più
  leggera di quella standard. Serve a Pocket TTS.
- `opt_in_out --opt_out` disattiva la telemetria degli strumenti OpenVINO.

### 3. Modelli (una volta sola, poi tutto funziona offline)

```bash
python scripts/download_models.py
```

Scarica, in tutto circa 2 GB:

- **Silero VAD**, che rileva quando parli.
- **Whisper large-v3-turbo per OpenVINO**, in `models/whisper-openvino`. È
  molto più preciso di `small` e gira sulla grafica integrata Intel (Iris Xe,
  Arc).
- **Pocket TTS di Kyutai**, modello italiano con la voce *Giovanni*, nella
  cache di Hugging Face dell'utente. È una voce naturale pensata per girare
  sul processore, in streaming.

Modelli alternativi, da scegliere poi nel pannello:

```bash
python scripts/download_models.py --stt fw-small              # Whisper small, leggerissimo
python scripts/download_models.py --tts piper --stt           # voce Piper di riserva
python scripts/download_models.py --tts kokoro --stt          # Kokoro (requirements-kokoro.txt)
```

### 4. Estensione del browser

1. Apri `chrome://extensions` (o `edge://extensions`, `brave://extensions`)
2. Attiva **Modalità sviluppatore**
3. **Carica estensione non pacchettizzata** e scegli la cartella `extension/`

### 5. Avvio

```bash
python run.py
python run.py --offline    # vieta qualunque download (dopo il punto 3)
```

1. Apri `https://lumo.proton.me` ed entra con il tuo account.
2. In basso a destra compare il pulsante di Parla:
   - 🎙 **microfono**: avvia o mette in pausa l'ascolto. Il colore indica lo
     stato (grigio in pausa, verde in ascolto, giallo in trascrizione, blu in
     attesa di Lumo, viola mentre legge). Passandoci sopra col mouse ne vedi la
     descrizione.
   - ⚙ **impostazioni**: apre il pannello con tutti i parametri. Si chiude con
     Esc o con un altro clic.
3. Clicca il microfono e parla.

Il pannello resta disponibile anche in una scheda separata, su
`http://127.0.0.1:8765`.

Al primo avvio Whisper viene compilato per la grafica Intel: può servire un
minuto. Dagli avvii successivi la compilazione è già salvata in
`models/openvino-cache` e il caricamento è rapido.

### 6. Avvio automatico (consigliato): niente più `python run.py`

Si fa una volta sola. Dopo, il server parte da solo quando apri Chrome (o
Edge/Brave), senza finestre del terminale. Si spegne da solo 2 minuti dopo che
hai chiuso il browser.

**Windows**, dalla cartella `parla`:
```
powershell -ExecutionPolicy Bypass -File install_windows.ps1
```
**macOS / Linux:** `sh install_unix.sh`

Poi, in `chrome://extensions`, premi ↻ sull'estensione e riavvia il browser.

- Funziona con il meccanismo *native messaging* di Chrome: lo script registra,
  solo per il tuo utente, che l'estensione Parla (e nessun'altra) può
  avviare `native/parla-host.bat`. L'estensione ha un ID fisso, scritto
  in `extension/extension-id.txt`.
- Se il server si interrompe, l'estensione lo riavvia entro circa 30 secondi.
- I messaggi del server finiscono in `logs/parla.log`.
- `python run.py` continua a funzionare, per esempio per vedere i messaggi nel
  terminale. Se il server è già attivo, l'avvio automatico non ne apre un
  secondo.
- Per annullare: `powershell -ExecutionPolicy Bypass -File install_windows.ps1 -Uninstall`
  (oppure `sh install_unix.sh --uninstall`).
- Se sposti la cartella `parla`, esegui di nuovo lo script di installazione.

### Aggiornare dalla versione 1.0

Sostituisci tutti i file tranne `.venv`, `models` e `settings.json`, poi esegui:

```bash
pip install -r requirements.txt
python scripts/download_models.py
```

Le impostazioni esistenti vengono aggiornate da sole ai nuovi valori
predefiniti: microfono chiuso durante le risposte, voce Giovanni e Whisper su
OpenVINO. Microfono, altoparlanti e velocità che avevi scelto restano invariati.

**Consiglio:** per tenere il pannello in una finestrella separata, aprilo in
modalità app, per esempio `chrome --app=http://127.0.0.1:8765`. Su Windows usa
`msedge --app=...`.

## Come funziona

**Ciclo:** *In ascolto → Ti sento → Trascrizione → In attesa di Lumo → Lumo sta parlando → In ascolto*.

**Streaming della risposta (`content.js`).** Al momento dell'invio l'estensione
annota tutti gli elementi già presenti nella pagina. La risposta di Lumo è il
**nuovo blocco** comparso dopo l'invio che **non contiene il tuo messaggio**.
Questo funziona dal primo istante, quindi la lettura parte mentre Lumo sta
ancora scrivendo. Barra laterale, menu, finestre di dialogo e casella di testo
restano esclusi. Se una frase supera i 220 caratteri senza un punto, viene
letta fino all'ultima virgola per non farti aspettare.
Ogni 120 ms il testo visibile viene estratto: i blocchi `<pre>` diventano
`[[CODE_BLOCK]]`, mentre pulsanti e icone vengono ignorati. Una frase parte
verso il TTS appena è chiusa da `. ! ? : ;` seguiti da spazio, oppure da un a
capo, e risulta identica per due letture consecutive (testo stabilizzato).
Il punto di lettura si misura contando lettere e cifre, così non si perde
quando il Markdown viene riformattato durante lo streaming. La fine della
risposta si riconosce dalla scomparsa del pulsante Stop, oppure dopo 2 s senza
modifiche se quel pulsante non viene trovato.

**Pulizia (`text_clean.py`).** Toglie i simboli Markdown e le emoji. I blocchi
di codice diventano "Ho generato un blocco di codice." e gli URL diventano
"link a dominio.it". Delle tabelle legge solo il testo delle celle.

**Interrompere Lumo mentre risponde** (pannello → Impostazioni):

- **Con «stop»** (predefinito): mentre Lumo parla il microfono ascolta, ma
  agisce solo sui comandi. Quando inizi a parlare la lettura si abbassa di
  volume:
  - «stop», «basta», «fermati», «zitto», «aspetta» fermano la lettura (e la
    generazione di Lumo, se l'opzione è attiva);
  - «Lumo, …» oppure «Basta, …» seguiti da una domanda la interrompono e
    inviano la nuova domanda;
  - qualunque altra cosa (rumori, persone nella stanza, la voce dell'app
    captata dal microfono) viene ignorata e il volume torna normale.
- **Mai**: il microfono è chiuso mentre Lumo elabora e parla.
- **Cuffie / Casse**: qualunque voce interrompe subito, senza aspettare la
  trascrizione. Da usare con le cuffie, oppure con le casse e il filtro anti-eco.

**Parola di attivazione.** Con l'opzione *«Invia solo le frasi che iniziano con
Lumo»* attiva, l'app invia solo le frasi come «Lumo, che tempo fa?» e ignora
tutto il resto: utile se nella stanza si parla. Anche senza questa opzione,
«Lumo, …» all'inizio di una frase viene tolto prima dell'invio. Whisper viene
istruito a scrivere correttamente la parola «Lumo», e le storpiature tipiche
(«Lumò», «Lummo», «Lu mo») vengono corrette.

**Lumo in secondo piano o chiuso.** Basta che Chrome sia aperto con
l'estensione. Con la scheda di Lumo in background o Chrome ridotto a icona,
l'app funziona normalmente: i tempi d'attesa passano dal service worker
dell'estensione, che Chrome non rallenta. Se nessuna scheda di Lumo è aperta,
alla prima domanda l'estensione ne apre una in background. Il pannello è
sempre raggiungibile dall'icona dell'estensione nella barra di Chrome.

## Voce e riconoscimento: quale scegliere

| Riconoscimento | Precisione | Velocità su Core i5 + Iris Xe |
|---|---|---|
| **Whisper large-v3-turbo · grafica Intel** (predefinito) | alta | buona, ~1–2 s per frase (stima) |
| Whisper large-v3-turbo · processore | alta | lenta, diversi secondi |
| Whisper small · processore | media | rapida |

| Voce | Qualità | Note |
|---|---|---|
| **Pocket TTS · Giovanni** (predefinita) | naturale | maschile; la velocità diversa da 1× aggiunge un po' di attesa |
| Piper · Paola / Riccardo | meccanica | leggerissima, di riserva; regolabile (vedi sotto) |
| Kokoro · Sara / Nicola | discreta | richiede `requirements-kokoro.txt` |

**Regolare Piper.** In `settings.json` puoi cambiare tre valori. Riavvia l'app
dopo ogni modifica.

- `piper_noise_scale`: quanto varia l'intonazione. 0.667 è il valore
  predefinito; con 0.8–0.9 la voce è più espressiva, con 0.4 più piatta.
- `piper_noise_w`: quanto varia il ritmo. 0.8 è il predefinito; 1.0 dà un
  andamento più naturale ma meno regolare.
- `piper_sentence_silence`: la pausa tra le frasi, in secondi.

Per una voce Piper davvero tua serve un *fine-tuning*: registri 1–2 ore di
frasi (o almeno 20–30 minuti) e riaddestri un modello italiano esistente, per
esempio Paola. Serve una GPU NVIDIA: con la grafica Iris Xe si usa Google
Colab. Esistono notebook già pronti, come "Piper training" nel repository di
Piper e TextyMcSpeechy. Il risultato è un file `.onnx` da mettere in
`models/piper`. Per avere una voce personale, però, la clonazione di Pocket
TTS descritta qui sotto è molto più semplice e dà risultati migliori.

**Clonare una voce (Pocket TTS).** Metti in `models/voices/` una registrazione
pulita di 10–30 secondi (`.wav`), per esempio la tua voce o quella di qualcuno
che te lo consente, poi riavvia l'app: comparirà tra le voci. La clonazione
usa pesi che Kyutai distribuisce solo dopo aver accettato i termini sulla
pagina Hugging Face `kyutai/pocket-tts`. Serve quindi un login con
`huggingface-cli login`, una volta sola.

## Calibrazione selettori (se Proton cambia l'interfaccia)

L'estensione non dipende da classi CSS precise: usa selettori generici ed
euristiche. Se qualcosa non funziona:

1. Nel pannello attiva **"Evidenzia nella pagina di Lumo gli elementi rilevati"**.
2. Nella scheda di Lumo apri i DevTools (F12) → **Console** e invia una domanda
   (anche scritta, dal campo "Scrivi per provare" del pannello).
3. I bordi colorati mostrano cosa è stato riconosciuto: arancione la casella di
   testo, verde il pulsante di invio, blu il tuo messaggio, rosa la risposta.
   In console trovi il percorso CSS di ciascun elemento.
4. Se un elemento è sbagliato o manca, ispezionalo (tasto destro → Ispeziona) e
   aggiungi un selettore **in cima** alla lista giusta in `extension/selectors.js`.
   Gli attributi `data-testid` o `aria-label` sono più stabili delle classi.
   Per la risposta compila `assistantMessage`, per esempio
   `['[data-testid="assistant-message"]']`.
5. In `chrome://extensions` premi ↻ sull'estensione e ricarica la scheda di Lumo.

I bordi colorati compaiono **solo** quando quell'opzione è attiva: toglila
quando hai finito.

Problemi tipici:

| Sintomo | Cosa controllare |
|---|---|
| "casella di testo non trovata" | selettore `composer` |
| Il testo viene scritto ma non inviato | selettore `sendButton` |
| Lettura che parte tardi o si interrompe | selettore `stopButton` (serve a capire quando Lumo ha finito) |
| Vengono letti pulsanti o etichette | aggiungili a `ignoreInsideMessage` |
| "Nessuna risposta rilevata" | imposta `assistantMessage` |

## Privacy e sicurezza

- La telemetria di OpenVINO (statistiche d'uso inviate a Intel tramite
  Google Analytics) è disattivata nel codice con `OPENVINO_TELEMETRY_OPTOUT=1`,
  così come quella di Hugging Face.
- Audio, VAD, trascrizione e sintesi avvengono in locale. Dopo il download dei
  modelli puoi avviare con `--offline` e il processo Python non contatta più
  nessun server (anche la telemetria di Hugging Face è disattivata).
- Il server ascolta solo su `127.0.0.1` e rifiuta le connessioni con header
  `Host` o `Origin` estranei. Un sito aperto nel browser non può collegarsi ai
  WebSocket locali per leggere le tue conversazioni o inviare prompt, e il DNS
  rebinding viene bloccato.
- L'estensione chiede solo l'accesso a `lumo.proton.me` (nessun permesso
  `tabs`, `storage` o `<all_urls>`).
- Il pannello mostra le conversazioni ma non le salva su disco.
- Tieni presente che il bridge automatizza l'interfaccia web di un servizio di
  terzi: usalo con il tuo account e nel rispetto dei termini di Proton.

## Prestazioni

- **Grafica Intel:** se il profilo "grafica Intel" non parte, aggiorna i driver
  grafici Intel. L'app ripiega da sola sul processore e lo segnala nel pannello.
- **GPU NVIDIA:** scegli il profilo "Whisper large-v3-turbo · NVIDIA o
  processore" e in `settings.json` imposta `"whisper_device": "cuda"` e
  `"whisper_compute_type": "float16"`.
- **Velocità dell'input vocale.** Dopo l'ultima parola l'app aspetta una breve
  pausa per capire che hai finito. Il valore predefinito è 0,6 s e si regola
  con il cursore *Attesa di fine frase*. La trascrizione non aspetta la fine di
  quella pausa: parte già dopo 0,25 s di silenzio. Se riprendi a parlare viene
  scartata, altrimenti il testo è pronto quasi subito. Il pannello mostra
  *"Trascritto in … s"* dopo ogni frase. Whisper viene "riscaldato" all'avvio,
  così la prima frase non è più lenta delle altre. L'estensione ricorda quale
  metodo di invio funziona con Lumo e usa quello per primo.
- Se la trascrizione resta lenta, prova il profilo *Whisper small ·
  processore*: è molto più rapido, ma meno preciso.
- **Lettura:** la prima frase viene letta appena Lumo la completa, senza
  aspettare il resto.

## Firefox

Il server accetta già connessioni `moz-extension://`. Per l'estensione, in
`manifest.json` sostituisci `"service_worker": "background.js"` con
`"scripts": ["background.js"]` e aggiungi
`"browser_specific_settings": {"gecko": {"id": "parla@localhost"}}`, poi
caricala da `about:debugging` → *Carica componente aggiuntivo temporaneo*.

## Licenze

- **Codice di Parla:** MIT (`LICENSE`).
- **Componenti di terze parti:** ognuno con la propria licenza, elencati in
  `THIRD_PARTY_NOTICES.md`. In sintesi: modelli e librerie con licenze
  permissive (MIT, Apache 2.0, BSD); Pocket TTS sotto **CC BY 4.0**, che
  richiede di citare Kyutai Labs (la citazione è anche in fondo al pannello);
  font Inter e Syne sotto SIL OFL 1.1, inclusi con le loro licenze.
- **Piper è facoltativo** perché ha licenza **GPL-3.0**: non viene installato
  di default. Si aggiunge con `INSTALLA.bat -Piper` oppure
  `pip install -r requirements-piper.txt`.
- "Lumo" e "Proton" sono marchi di Proton AG. Il progetto non è affiliato a
  Proton e non ne usa loghi; il pannello ne riprende solo la palette di colori.
- I termini di servizio di Lumo considerano non conforme l'uso automatizzato o
  non coerente con il normale uso umano. Parla invia un messaggio alla
  volta, al ritmo della conversazione, dal tuo account: non usarlo per invii
  in serie.

## Test

```bash
pip install pytest
python -m pytest -q tests
```
