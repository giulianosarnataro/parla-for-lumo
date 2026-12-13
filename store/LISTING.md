# Scheda per il Chrome Web Store

Testi da copiare nella *Chrome Web Store Developer Dashboard*. Nome e
descrizione breve vengono presi automaticamente dal manifest (`_locales`).

## Dati principali

| Campo | Valore |
|---|---|
| Categoria | Accessibilità *(in alternativa: Produttività)* |
| Lingue | Italiano (predefinita), Inglese |
| Sito web | l'indirizzo del repository GitHub |
| Informativa sulla privacy | link a `PRIVACY.md` nel repository GitHub |
| Icona | `extension/icons/icon128.png` |
| Screenshot (1280×800) | `store/screenshot-1280x800.png` |
| Riquadro promozionale piccolo (440×280) | `store/promo-440x280.png` |

## Descrizione dettagliata — italiano

> **Parla** aggiunge una modalità vocale a mani libere a Lumo, l'assistente di
> Proton. Fai la tua domanda a voce e ascolta la risposta mentre Lumo la scrive.
>
> **Privacy prima di tutto.** Il riconoscimento vocale (Whisper) e la voce
> (Pocket TTS) girano sul tuo computer: il tuo audio non viene mai inviato da
> nessuna parte. A Lumo arriva solo il testo della domanda, come se l'avessi
> scritta tu.
>
> **Funzioni**
> • Conversazione continua: parli, Lumo risponde a voce, l'ascolto riprende.
> • Lettura in tempo reale: la risposta viene letta frase per frase mentre è
>   ancora in scrittura.
> • Interrompi Lumo dicendo «stop», oppure «Lumo, …» seguito da una nuova
>   domanda. Rumori e voce dell'app vengono ignorati.
> • Legge anche le risposte ai messaggi che scrivi a mano.
> • Opzione «conferma prima dell'invio» per controllare il testo dettato.
> • Pulsante e pannello direttamente nella pagina di Lumo.
>
> **Requisiti.** Parla ha bisogno del suo programma locale gratuito e open
> source (Windows, macOS, Linux), che si installa una volta sola con
> INSTALLA.bat dal repository GitHub. L'estensione da sola non elabora l'audio.
>
> Parla è un progetto indipendente e open source (licenza MIT). Non è affiliato
> a Proton AG né da essa approvato. "Lumo" e "Proton" sono marchi di Proton AG.

## Detailed description — English

> **Parla** adds a hands-free voice mode to Lumo, Proton's AI assistant. Ask
> your question out loud and hear the answer while Lumo is still writing it.
>
> **Privacy first.** Speech recognition (Whisper) and the voice (Pocket TTS)
> run on your computer: your audio is never sent anywhere. Lumo only receives
> the text of your question, as if you had typed it.
>
> **Features**
> • Continuous conversation: you speak, Lumo answers aloud, listening resumes.
> • Real-time reading: answers are read sentence by sentence while being written.
> • Interrupt Lumo by saying "stop", or "Lumo, …" followed by a new question.
>   Background noise and the app's own voice are ignored.
> • Also reads answers to messages you type yourself.
> • Optional "confirm before sending" to review dictated text.
> • Button and settings panel right inside the Lumo page.
>
> **Requirements.** Parla needs its free, open-source local companion program
> (Windows, macOS, Linux), installed once with INSTALLA.bat from the GitHub
> repository. The extension alone does not process audio.
>
> Parla is an independent open-source project (MIT license). It is not
> affiliated with or endorsed by Proton AG. "Lumo" and "Proton" are trademarks
> of Proton AG. Languages: Italian interface, voice and speech recognition.

## Scheda "Privacy" della dashboard

**Scopo unico (single purpose):**
> Aggiunge a lumo.proton.me una modalità vocale: inserisce nella casella di
> Lumo le domande dettate dall'utente e legge ad alta voce le risposte, con
> elaborazione dell'audio in locale.

**Giustificazione dei permessi:**

| Permesso | Giustificazione da incollare |
|---|---|
| Host / content script `https://lumo.proton.me/*` | Per scrivere nella casella di Lumo la domanda dettata dall'utente e leggere il testo della risposta, che viene pronunciato in locale. Non agisce su nessun altro sito. |
| `nativeMessaging` | Per avviare il programma vocale locale dell'utente (riconoscimento e sintesi vocale) quando si apre il browser. Comunica solo con `com.parla.server` installato dall'utente. |
| `scripting` | Per attivare l'estensione nelle schede di Lumo già aperte al momento dell'installazione o dell'aggiornamento, senza doverle ricaricare. |
| `alarms` | Per ricollegarsi periodicamente al programma locale se il browser sospende il service worker. |

**Codice remoto:** No, non uso codice remoto. Tutti gli script e i font sono
inclusi nel pacchetto.

**Uso dei dati** (caselle della dashboard):
- Tipi di dati: **Contenuti del sito web** (il testo delle risposte di Lumo,
  letto per pronunciarlo) e **Comunicazioni personali** (la domanda dettata,
  inserita nella casella di Lumo).
- Dichiarazioni da spuntare: i dati **non vengono venduti** a terzi; **non
  vengono usati né trasferiti** per scopi diversi dalla funzione principale;
  **non vengono usati** per valutare l'affidabilità creditizia o per prestiti.
- Nota da riportare se richiesta: i dati vengono trattati solo localmente sul
  dispositivo dell'utente (programma locale su 127.0.0.1) e non vengono
  trasmessi agli sviluppatori.

## Note per la revisione

Se il revisore chiede come provarla, spiega che serve il programma locale
(INSTALLA.bat dal repository GitHub). Senza programma l'estensione mostra
"server non attivo" e non fa nulla. Le domande partono solo quando l'utente
parla o scrive. Con l'opzione «conferma prima dell'invio» il testo resta nella
casella finché l'utente non preme Invio.
