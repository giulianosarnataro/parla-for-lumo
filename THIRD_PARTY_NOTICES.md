# Componenti di terze parti

Parla è distribuito con licenza MIT (vedi `LICENSE`). I componenti
elencati qui sotto **non** sono coperti da quella licenza: ognuno mantiene la
propria. Le librerie Python e i modelli vengono scaricati sul computer
dell'utente durante l'installazione e non sono inclusi in questo archivio,
tranne dove indicato.

> "Lumo" e "Proton" sono marchi di Proton AG. Questo progetto non è affiliato
> a Proton AG né da essa approvato: funziona con l'interfaccia web di Lumo
> usata dall'utente con il proprio account.

## Modelli

| Componente | Autore | Licenza | Note |
|---|---|---|---|
| **Pocket TTS**, modello italiano e voce "giovanni" | Kyutai Labs | Pesi: **CC BY 4.0**. Codice: MIT | **Attribuzione obbligatoria** (vedi sotto). La voce deriva da una registrazione Mozilla Common Voice (dataset CC0). |
| **Whisper large-v3-turbo**, conversione OpenVINO | OpenAI (modello), Intel / OpenVINO (conversione) | MIT (modello) | Scaricato da `OpenVINO/whisper-large-v3-turbo-fp16-ov` |
| Whisper small / medium / turbo per faster-whisper | OpenAI, conversione Systran | MIT | Facoltativi |
| **Silero VAD** | Silero Team | MIT | |
| Voci Piper (Paola, Riccardo) | vari | Variano per voce (Paola: dataset CC0) | Facoltative, vedi `MODEL_CARD` di ogni voce |
| Kokoro-82M | hexgrad | Apache 2.0 | Facoltativo |

### Attribuzione richiesta da Pocket TTS (CC BY 4.0)

Sintesi vocale: **Pocket TTS** di **Kyutai Labs**
(https://github.com/kyutai-labs/pocket-tts), pesi sotto licenza Creative
Commons Attribution 4.0 International
(https://creativecommons.org/licenses/by/4.0/). Il modello è usato senza
modifiche. La stessa attribuzione compare nel pannello dell'estensione.

Kyutai vieta di usare il modello per: imitare o clonare la voce di una
persona senza il suo consenso esplicito e legittimo; disinformazione o
inganno, compreso presentare audio generato come registrazione autentica di
persone o eventi reali; contenuti illegali, diffamatori, offensivi, molesti,
discriminatori o lesivi della privacy.

## Font inclusi nell'estensione

| Font | Autore | Licenza | File |
|---|---|---|---|
| Inter | The Inter Project Authors (Rasmus Andersson) | SIL Open Font License 1.1 | `extension/panel/fonts/LICENSE-Inter.txt` |
| Syne | The Syne Project Authors (Bonjour Monde) | SIL Open Font License 1.1 | `extension/panel/fonts/LICENSE-Syne.txt` |

## Librerie Python (installate da pip)

| Libreria | Licenza |
|---|---|
| faster-whisper, CTranslate2 | MIT |
| openvino, openvino-genai | Apache 2.0 |
| pocket-tts | MIT |
| PyTorch | BSD-3-Clause |
| onnxruntime | MIT |
| numpy | BSD-3-Clause |
| FastAPI | MIT |
| uvicorn | BSD-3-Clause |
| sounddevice (con PortAudio) | MIT |
| soxr (python-soxr, libsoxr) | LGPL-2.1 o successiva; libreria a collegamento dinamico, non modificata |
| huggingface_hub | Apache 2.0 |

### Componenti facoltativi con licenza copyleft

| Libreria | Licenza | Come si installa |
|---|---|---|
| **piper-tts** (OHF-Voice/piper1-gpl, con espeak-ng) | **GPL-3.0** | Non è installato di default: `pip install -r requirements-piper.txt`, oppure `INSTALLA.bat -Piper` |

Il codice di Parla importa Piper solo se è presente. Chi distribuisce il
progetto **insieme** a Piper deve rispettare la GPL-3.0 per l'insieme
distribuito.
