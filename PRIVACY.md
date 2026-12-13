# Informativa sulla privacy — Parla

*Ultimo aggiornamento: 13 dicembre 2026*

**Parla – modalità vocale per Lumo (non ufficiale)** è composta da un'estensione
per il browser e da un programma locale (server Python) che girano entrambi sul
tuo computer. Non è un servizio online e non è affiliata a Proton AG.

## In breve

- **Nessun dato viene raccolto, conservato o inviato dagli sviluppatori di
  Parla.** Non ci sono server di Parla, account, statistiche d'uso, pubblicità
  o tracciamento.
- **L'audio del microfono non lascia mai il tuo computer.** Rilevamento della
  voce, trascrizione e sintesi vocale avvengono in locale.

## Quali dati tratta, e dove

| Dato | Dove viene trattato | Dove va |
|---|---|---|
| Audio del microfono | Solo nel programma locale, in memoria | Da nessuna parte: viene trascritto e scartato |
| Testo trascritto (la tua domanda) | Programma locale ed estensione | Viene scritto nella casella di Lumo e inviato a Lumo **come se lo avessi digitato tu**. Da lì vale l'informativa di Proton per Lumo |
| Testo delle risposte di Lumo | Estensione (letto dalla pagina) e programma locale | Convertito in voce sul tuo computer. Non viene salvato |
| Impostazioni (microfono, voce, velocità…) | Programma locale | File `settings.json` sul tuo computer |
| Registro tecnico (`logs/`) | Programma locale | Solo sul tuo computer; non contiene audio |

L'estensione comunica **solo** con il programma locale all'indirizzo
`127.0.0.1` (il tuo computer) e con la pagina `lumo.proton.me` che hai aperto.
Il programma locale accetta connessioni solo dal tuo computer e rifiuta quelle
provenienti da altri siti web.

## Connessioni a Internet

- **Durante l'installazione**, `INSTALLA.bat` scarica le librerie (PyPI,
  PyTorch) e i modelli (Hugging Face, GitHub). Non vengono inviati dati
  personali.
- **Durante l'uso** non c'è alcuna connessione da parte di Parla. La telemetria
  delle librerie usate (Hugging Face, OpenVINO) è disattivata nel codice. Puoi
  avviare il programma con `--offline` per vietare anche i download.

## Permessi dell'estensione

| Permesso | Perché serve |
|---|---|
| Accesso a `lumo.proton.me` | Scrivere nella casella la domanda dettata e leggere il testo della risposta per pronunciarlo |
| `nativeMessaging` | Avviare il programma vocale locale quando apri il browser |
| `scripting` | Attivarsi nelle schede di Lumo già aperte al momento dell'installazione |
| `alarms` | Ricollegarsi al programma locale se il browser sospende l'estensione |

## Contatti

Per domande apri una segnalazione (*issue*) nel repository GitHub del progetto.

---

# Privacy policy — Parla (English)

*Last updated: 13 December 2026*

**Parla – voice mode for Lumo (unofficial)** is a browser extension plus a
local companion program (a Python server). Both run on your own computer. It is
not an online service and it is not affiliated with Proton AG.

- **The developers of Parla collect, store and receive no data.** There are no
  Parla servers, accounts, analytics, ads or tracking.
- **Microphone audio never leaves your computer.** Voice detection,
  transcription and speech synthesis run locally.
- **Your transcribed question** is typed into Lumo's input box and sent to Lumo
  exactly as if you had typed it. From there, Proton's privacy policy for Lumo
  applies. **Lumo's answers** are read from the page and turned into speech
  locally. They are not stored.
- The extension talks **only** to the local program at `127.0.0.1` and to the
  `lumo.proton.me` page you opened. The local program accepts connections only
  from your own computer.
- **Network use:** the installer downloads libraries and models once.
  During use, Parla makes no network connections; the telemetry of the
  libraries it uses (Hugging Face, OpenVINO) is disabled in code.
- **Permissions:** access to `lumo.proton.me` lets it type the dictated question
  and read the answer aloud; `nativeMessaging` starts the local voice program;
  `scripting` activates it in Lumo tabs that were already open; `alarms` lets it
  reconnect to the local program.

Questions: open an issue in the project's GitHub repository.
