# Parla — voice mode for Lumo (unofficial)

*Italian documentation: [README.md](README.md)*

**Parla** adds a hands-free voice mode to [Lumo](https://lumo.proton.me), Proton's
AI assistant: ask out loud, hear the answer while Lumo is still writing it.
**Microphone audio never leaves your computer**: voice detection, speech
recognition and speech synthesis all run locally. Lumo only receives the text
of your question, exactly as if you had typed it.

> Parla is an independent open-source project. It is not affiliated with or
> endorsed by Proton AG. "Lumo" and "Proton" are trademarks of Proton AG.

```
 mic ──► Silero VAD ──► Whisper (OpenVINO / faster-whisper) ──► text ─┐
                                                                      │ WebSocket 127.0.0.1
 speakers ◄── Pocket TTS ◄── cleaned sentences ◄──────────────────────┤
                                                                      ▼
                          browser extension ◄──► lumo.proton.me (your own session)
```

## Features

- Continuous conversation: speak → transcription → Lumo → spoken answer → listen again.
- Answers are read sentence by sentence **while Lumo is still writing**.
- Interrupt by saying "stop" / "basta", or "Lumo, …" followed by a new question.
  Background noise and the app's own voice are ignored (echo guard).
- Also reads answers to messages you type yourself in Lumo.
- Optional "confirm before sending": dictated text is placed in Lumo's input
  box and you press Enter.
- Button and settings panel inside the Lumo page; the local server starts
  automatically with the browser (native messaging) and stops when you close it.
- Works with Lumo in a background tab.

## Quick start (Windows)

1. Download or clone this repository.
2. Double-click **`INSTALLA.bat`**. It finds or installs Python, creates a
   virtual environment, installs the dependencies (CPU-only PyTorch), downloads
   the models (~2 GB) and registers the native-messaging host.
3. In `chrome://extensions` enable *Developer mode* → *Load unpacked* → select
   the `extension` folder (or install Parla from the Chrome Web Store, once it
   is published).
4. Restart the browser and open `lumo.proton.me`.

macOS / Linux: follow the manual steps in [README.md](README.md) and run
`sh install_unix.sh`.

## Models (all local)

| Task | Default | Alternatives |
|---|---|---|
| Voice activity | Silero VAD (ONNX) | — |
| Speech recognition | Whisper large-v3-turbo on Intel iGPU via OpenVINO | faster-whisper small / medium / turbo (CPU or NVIDIA) |
| Speech synthesis | Kyutai Pocket TTS, Italian voice "giovanni" (CPU) | Piper (GPL-3.0, optional), Kokoro |

The interface, the voice and the default speech recognition language are
Italian. Other languages need small changes in `server/config.py` (language)
and a different voice.

## Privacy

See [PRIVACY.md](PRIVACY.md). In short: no data is collected by Parla, the
local server only listens on `127.0.0.1` and checks `Host`/`Origin` headers,
and library telemetry (Hugging Face, OpenVINO) is disabled in code.

## License

Code: [MIT](LICENSE). Third-party models, libraries and fonts keep their own
licenses; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Pocket TTS
weights are CC BY 4.0 (attribution to Kyutai Labs). Piper is optional because
it is GPL-3.0.

Please use Parla in line with Lumo's terms of service: it sends one message at
a time, at conversation pace, from your own account. Don't use it for automated
or bulk messaging.
