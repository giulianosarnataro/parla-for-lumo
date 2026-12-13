"""Orchestratore: collega microfono/VAD, Whisper, bridge con Lumo e TTS.

Ciclo hands-free:
  ascolto (VAD) -> trascrizione (Whisper) -> invio a Lumo -> lettura (TTS) -> ascolto

Modello di concorrenza:
  - thread PortAudio: acquisizione mic e riproduzione (callback brevissimi)
  - thread "speech-segmenter": VAD frame per frame
  - thread "tts-worker": sintesi vocale
  - executor a 1 thread per Whisper (le trascrizioni restano in ordine)
  - event loop asyncio: TUTTO lo stato della conversazione viene modificato qui.
    I thread comunicano con il loop via loop.call_soon_threadsafe.
"""
from __future__ import annotations

import asyncio
import logging
import queue
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from enum import Enum

import numpy as np
import sounddevice as sd

from .audio_input import MicCapture, SpeechSegmenter
from .commands import EchoGuard, fix_lumo, parse_command
from .config import SILERO_PATH, SettingsStore
from .player import AudioPlayer
from .stt import STT_PROFILES, available_profiles, make_transcriber
from .text_clean import clean_for_speech
from .tts import TTSManager
from .vad import SileroVAD

log = logging.getLogger("parla.orchestrator")


class State(str, Enum):
    LOADING = "loading"
    ERROR = "error"
    PAUSED = "paused"
    LISTENING = "listening"
    HEARING = "hearing"
    TRANSCRIBING = "transcribing"
    WAITING = "waiting"
    SPEAKING = "speaking"


def list_audio_devices() -> dict:
    hostapis = sd.query_hostapis()
    inputs, outputs = [], []
    for idx, d in enumerate(sd.query_devices()):
        label = f"{d['name']} ({hostapis[d['hostapi']]['name']})"
        if d["max_input_channels"] > 0:
            inputs.append({"index": idx, "name": label})
        if d["max_output_channels"] > 0:
            outputs.append({"index": idx, "name": label})
    return {"inputs": inputs, "outputs": outputs}


class Orchestrator:
    def __init__(self, settings: SettingsStore, hub):
        self.settings = settings
        self.hub = hub
        self.loop: asyncio.AbstractEventLoop | None = None

        self.vad: SileroVAD | None = None
        self.stt = None
        self.tts = TTSManager(settings.data)
        self.echo = EchoGuard()
        self.player = AudioPlayer(settings.data.output_device)
        self.frames: queue.Queue[np.ndarray] = queue.Queue(maxsize=400)
        self.mic: MicCapture | None = None
        self.segmenter: SpeechSegmenter | None = None
        self.stt_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="whisper")

        # --- stato conversazione (modificato solo nel loop, letto ovunque)
        self.loading = True
        self.fatal_error: str | None = None
        self.listening = False           # si parte in pausa: premi "Avvia"
        self.user_speaking = False
        self.transcribing = 0
        self.awaiting_lumo = False
        self.current_id: str | None = None
        self.epoch = 0                   # incrementato a ogni interruzione: invalida l'audio vecchio
        self._state: State = State.LOADING
        self._spec: dict[tuple, asyncio.Future] = {}   # trascrizioni anticipate per (turno, voce)

        # --- TTS
        self.tts_queue: queue.Queue[tuple[int, str]] = queue.Queue()
        self._tts_busy = False
        self._tts_stop = threading.Event()
        self._tts_thread = threading.Thread(target=self._tts_worker, daemon=True, name="tts-worker")

    # =================================================================== avvio
    async def start(self) -> None:
        self.loop = asyncio.get_running_loop()
        self.loop.create_task(self._state_monitor())
        try:
            await self.loop.run_in_executor(None, self._load_blocking)
        except Exception as e:
            log.exception("Avvio fallito")
            self.fatal_error = str(e)
            await self.hub.broadcast_ui({"type": "error", "message": f"Avvio fallito: {e}"})
        finally:
            self.loading = False

    def _load_blocking(self) -> None:
        s = self.settings.data
        self.vad = SileroVAD(SILERO_PATH)
        self.player.start()
        self._tts_thread.start()
        self._load_voice_with_fallback()
        self._load_stt_with_fallback()
        self._start_mic()
        self.segmenter = SpeechSegmenter(
            self.vad,
            self.settings,
            self.frames,
            is_enabled=self.mic_open,
            is_playing=self.player.is_playing,
            playback_rms=self.player.recent_rms,
            on_speech_start=self._on_speech_start_thread,
            on_utterance=self._on_utterance_thread,
            on_level=self._on_level_thread,
            on_pause=self._on_pause_thread,
        )
        self.segmenter.start()

    def _load_voice_with_fallback(self) -> None:
        s = self.settings.data
        try:
            self.tts.get(s.voice)  # precarica la voce scelta
            return
        except Exception as e:
            log.error("Voce '%s' non disponibile: %s", s.voice, e)
            self._notify_threadsafe({"type": "error", "message": f"Voce {s.voice} non disponibile: {e}"})
        for v in self.tts.available_voices():
            try:
                self.tts.get(v["id"])
                s.voice = v["id"]
                log.warning("Uso la voce di riserva %s", v["id"])
                return
            except Exception:
                continue

    def _warmup_stt(self) -> None:
        # la prima inferenza (soprattutto su GPU) è lenta: la facciamo subito, a vuoto
        try:
            t0 = time.perf_counter()
            self.stt.transcribe(np.zeros(16000, dtype=np.float32) + 1e-4)
            log.info("Riscaldamento Whisper: %.1f s", time.perf_counter() - t0)
        except Exception:
            pass

    def _load_stt_with_fallback(self) -> None:
        s = self.settings.data
        try:
            self.stt = make_transcriber(s)
            self._warmup_stt()
            return
        except Exception as e:
            log.error("Riconoscimento '%s' non disponibile: %s", s.stt_profile, e)
            self._notify_threadsafe({"type": "error", "message": f"Riconoscimento {s.stt_profile} non disponibile: {e}. Uso Whisper small."})
            s.stt_profile = "fw-small"
            self.stt = make_transcriber(s)
            self._warmup_stt()

    def mic_open(self) -> bool:
        """Il microfono "ascolta" solo quando ha senso.

        Con barge_in_mode = "off" resta chiuso dalla fine della tua frase fino a
        `reply_cooldown_ms` dopo l'ultima parola letta. Nelle altre modalità resta
        aperto (in "keyword" ciò che senti viene poi filtrato: vedi _process_utterance).
        """
        if not self.listening or self.loading:
            return False
        s = self.settings.data
        if s.barge_in_mode != "off":
            return True
        if self.awaiting_lumo or self.transcribing or self.is_speaking():
            return False
        return self.player.seconds_since_sound() * 1000 >= s.reply_cooldown_ms

    def _start_mic(self) -> None:
        if self.mic:
            self.mic.stop()
        self.mic = MicCapture(self.settings.data.input_device, self.frames)
        self.mic.start()

    async def shutdown(self) -> None:
        if self.segmenter:
            self.segmenter.stop()
        if self.mic:
            self.mic.stop()
        self.player.close()

    # ================================================================ stato
    def compute_state(self) -> State:
        if self.loading:
            return State.LOADING
        if self.fatal_error:
            return State.ERROR
        if self.listening and self.user_speaking:
            return State.HEARING
        if self.transcribing:
            return State.TRANSCRIBING
        if self.is_speaking():
            return State.SPEAKING
        if self.awaiting_lumo:
            return State.WAITING
        return State.LISTENING if self.listening else State.PAUSED

    def is_speaking(self) -> bool:
        return self.player.is_playing() or self._tts_busy or not self.tts_queue.empty()

    async def _state_monitor(self) -> None:
        while True:
            if self.player.gain != 1.0 and not self.user_speaking and not self.transcribing:
                self.player.gain = 1.0
            st = self.compute_state()
            if st != self._state:
                self._state = st
                await self.hub.broadcast_ui({"type": "state", "state": st.value})
                await self.push_bridge_state()
            await asyncio.sleep(0.08)

    async def push_bridge_state(self) -> None:
        """Aggiorna il pulsante nella pagina di Lumo (colore e stato)."""
        await self.hub.send_bridge({"type": "voice_state", "state": self.compute_state().value,
                                    "listening": self.listening})

    def snapshot(self) -> dict:
        return {
            "type": "snapshot",
            "state": self.compute_state().value,
            "listening": self.listening,
            "settings": self.settings.as_dict(),
            "devices": list_audio_devices(),
            "voices": self.tts.available_voices(),
            "stt_profiles": available_profiles(),
            "lumo": self.hub.lumo_status(),
            "error": self.fatal_error,
        }

    def _notify_threadsafe(self, msg: dict) -> None:
        if self.loop:
            asyncio.run_coroutine_threadsafe(self.hub.broadcast_ui(msg), self.loop)

    # ======================================================= eventi dal VAD
    def _interrupt_audio(self) -> None:
        """Silenzio immediato: invalida l'audio in coda e ferma la sintesi in corso."""
        self.epoch += 1
        self._tts_stop.set()
        self.player.stop()

    def _on_speech_start_thread(self, during_playback: bool) -> None:
        """Thread VAD: l'utente ha iniziato a parlare."""
        speaking = self.is_speaking()
        mode = self.settings.data.barge_in_mode
        barged = speaking and mode in ("headphones", "speakers")
        if barged:
            # BARGE-IN: silenzio immediato, senza aspettare il loop
            self._interrupt_audio()
        elif speaking and mode == "keyword":
            # abbassa la lettura mentre parli: se era un comando si ferma, altrimenti riprende
            self.player.gain = self.settings.data.duck_volume
        self.loop.call_soon_threadsafe(self._handle_speech_start, barged)

    def _handle_speech_start(self, barged: bool) -> None:
        self.user_speaking = True
        if barged:
            self._drain_tts()
            if self.current_id:
                # smetti di leggere la risposta in corso (Lumo verrà fermato,
                # se previsto, solo quando invieremo il nuovo comando)
                self.hub.send_bridge_nowait({"type": "cancel", "id": self.current_id, "stop_generation": False})
                self.current_id = None
                self.awaiting_lumo = False
            asyncio.ensure_future(self.hub.broadcast_ui({"type": "log", "role": "system", "text": "⏹ Interrotto"}))

    def _on_utterance_thread(self, audio: np.ndarray, key: tuple = ()) -> None:
        self.loop.call_soon_threadsafe(lambda: asyncio.ensure_future(self._process_utterance(audio, key)))

    def _on_pause_thread(self, audio: np.ndarray, key: tuple) -> None:
        self.loop.call_soon_threadsafe(self._start_speculative, audio, key)

    def _start_speculative(self, audio: np.ndarray, key: tuple) -> None:
        # una sola trascrizione anticipata alla volta: quelle vecchie non servono più
        for k, f in list(self._spec.items()):
            f.cancel()   # se non è ancora partita non occupa Whisper
            del self._spec[k]
        self._spec[key] = self.loop.run_in_executor(self.stt_executor, self._timed_transcribe, audio)

    def _timed_transcribe(self, audio: np.ndarray) -> tuple[str, float]:
        t0 = time.perf_counter()
        return self.stt.transcribe(audio), time.perf_counter() - t0

    def _on_level_thread(self, rms: float, prob: float) -> None:
        self.loop.call_soon_threadsafe(
            lambda: asyncio.ensure_future(self.hub.broadcast_ui({"type": "level", "rms": rms, "vad": prob}))
        )

    async def _process_utterance(self, audio: np.ndarray, key: tuple = ()) -> None:
        self.user_speaking = False
        reply_active = self.is_speaking() or self.awaiting_lumo   # stavi parlando sopra Lumo?
        self.transcribing += 1
        t0 = time.perf_counter()
        spec = self._spec.pop(key, None) if key else None
        for f in self._spec.values():
            f.cancel()
        self._spec.clear()
        try:
            text = None
            if spec is not None and not spec.cancelled():
                try:
                    text, _ = await spec          # già pronta (o quasi): trascrizione anticipata
                except asyncio.CancelledError:
                    text = None
            if text is None:
                text, _ = await self.loop.run_in_executor(self.stt_executor, self._timed_transcribe, audio)
            waited = time.perf_counter() - t0
            if text:
                log.info("Trascrizione pronta %.2f s dopo la fine della frase%s", waited,
                         " (anticipata)" if spec is not None else "")
                await self.hub.broadcast_ui({"type": "timing", "stt_s": round(waited, 2)})
        except Exception as e:
            log.exception("Errore di trascrizione")
            await self.hub.broadcast_ui({"type": "error", "message": f"Trascrizione fallita: {e}"})
            self.player.gain = 1.0
            return
        finally:
            self.transcribing -= 1
        text = fix_lumo(text)
        s = self.settings.data

        if reply_active and text and self.echo.is_echo(text):
            log.info("Ignorata (era la voce dell'app): %r", text)
            text = ""
        if not text:
            self.player.gain = 1.0
            return

        command, rest = parse_command(text)
        if reply_active and s.barge_in_mode == "keyword":
            if command is None:
                log.info("Ignorata durante la risposta (non è un comando): %r", text)
                self.player.gain = 1.0
                return
            await self._stop_reply(f"⏹ {text}")
            if command == "wake" and len(rest.split()) >= 2 or command == "stop" and len(rest.split()) >= 3:
                await self.send_prompt(rest)
            return

        if command == "stop":
            await self._stop_reply(f"⏹ {text}")
            if len(rest.split()) >= 3:
                await self.send_prompt(rest)
            return
        if s.wake_word_required:
            if command != "wake" or not rest:
                log.info("Ignorata (non inizia con 'Lumo'): %r", text)
                await self.hub.broadcast_ui({"type": "log", "role": "system", "text": f"(ignorato: «{text}»)"})
                return
            text = rest
        elif command == "wake" and rest:
            text = rest            # "Lumo, che ore sono?" -> "Che ore sono?"
        elif command == "wake":
            return                 # solo "Lumo": niente da chiedere
        await self.send_prompt(text)

    async def _stop_reply(self, note: str) -> None:
        """Ferma la lettura e (se previsto) la generazione di Lumo."""
        self._interrupt_audio()
        self._drain_tts()
        self.player.gain = 1.0
        if self.current_id:
            self.hub.send_bridge_nowait({"type": "cancel", "id": self.current_id,
                                         "stop_generation": self.settings.data.stop_lumo_on_barge_in})
            self.current_id = None
            self.awaiting_lumo = False
        await self.hub.broadcast_ui({"type": "log", "role": "system", "text": note})

    # ===================================================== verso / da Lumo
    async def send_prompt(self, text: str) -> None:
        await self.hub.broadcast_ui({"type": "log", "role": "user", "text": text})
        if not self.hub.lumo_ready():
            await self.hub.broadcast_ui({
                "type": "error",
                "message": "Estensione non collegata: verifica che Chrome sia aperto e l'estensione attiva.",
            })
            self.say("Non riesco a collegarmi al browser. Controlla che Chrome sia aperto.")
            return
        # nuova richiesta: invalida qualunque lettura precedente
        self._interrupt_audio()
        self.player.gain = 1.0
        self._drain_tts()
        confirm = self.settings.data.confirm_before_send
        prompt_id = uuid.uuid4().hex[:10]
        if confirm:
            # il testo va solo nella casella: quando lo invii tu, l'estensione lo
            # rileva come messaggio scritto a mano e la risposta viene letta
            self.current_id = None
            self.awaiting_lumo = False
        else:
            self.current_id = prompt_id
            self.awaiting_lumo = True
        await self.hub.send_bridge({
            "type": "send_prompt",
            "id": prompt_id,
            "text": text,
            "submit": not confirm,
            "stop_current": self.settings.data.stop_lumo_on_barge_in,
        })

    async def on_bridge_message(self, msg: dict) -> None:
        t = msg.get("type")
        mid = msg.get("id")
        if t == "assistant_chunk":
            if mid != self.current_id:
                return  # risposta vecchia o interrotta
            raw = msg.get("text", "")
            await self.hub.broadcast_ui({"type": "log", "role": "assistant", "text": raw, "id": mid, "append": True})
            spoken = clean_for_speech(raw)
            if spoken:
                self.tts_queue.put((self.epoch, spoken))
        elif t == "assistant_done":
            if mid == self.current_id:
                self.awaiting_lumo = False
        elif t == "prompt_staged":
            await self.hub.broadcast_ui({"type": "log", "role": "system",
                                         "text": "✎ Testo pronto nella casella di Lumo: controllalo e premi Invio"})
        elif t == "prompt_sent":
            log.info("Prompt %s inviato a Lumo", mid)
        elif t == "prompt_error":
            if mid == self.current_id:
                self.awaiting_lumo = False
                self.current_id = None
            err = msg.get("error", "errore sconosciuto")
            await self.hub.broadcast_ui({"type": "error", "message": f"Invio a Lumo fallito: {err}"})
            self.say("Non sono riuscito a inviare il messaggio a Lumo.")
        elif t == "manual_prompt":
            # hai scritto e inviato un messaggio direttamente in Lumo
            if not self.settings.data.read_typed_messages:
                log.info("Messaggio scritto in Lumo: lettura disattivata nelle impostazioni")
                return
            log.info("Messaggio scritto in Lumo rilevato: leggo la risposta")
            self._interrupt_audio()
            self._drain_tts()
            self.player.gain = 1.0
            self.current_id = mid
            self.awaiting_lumo = True
            await self.hub.broadcast_ui({"type": "log", "role": "user", "text": f"⌨ {msg.get('text', '')}"})
        elif t == "prompt_unsent":
            # testo scritto ma invio non confermato: la lettura resta attiva
            await self.hub.broadcast_ui({"type": "error", "message": f"Lumo: {msg.get('error')}"})
            self.say("Non riesco a premere invio. Premilo tu, poi leggerò la risposta.")
        elif t == "no_response":
            if mid == self.current_id:
                self.awaiting_lumo = False
            await self.hub.broadcast_ui({
                "type": "error",
                "message": "Nessuna risposta rilevata nel DOM di Lumo: vedi la sezione 'Calibrazione selettori' del README.",
            })

    def on_tab_ready(self) -> None:
        self.hub.send_bridge_nowait({"type": "config", "debug": self.settings.data.debug_dom})

    # ================================================================= TTS
    def say(self, text: str) -> None:
        spoken = clean_for_speech(text)
        if spoken:
            self.tts_queue.put((self.epoch, spoken))

    def _drain_tts(self) -> None:
        try:
            while True:
                self.tts_queue.get_nowait()
        except queue.Empty:
            pass

    def _tts_worker(self) -> None:
        while True:
            epoch, text = self.tts_queue.get()
            if epoch != self.epoch:
                continue
            self._tts_busy = True
            stop = threading.Event()
            self._tts_stop = stop
            try:
                engine = self.tts.get(self.settings.data.voice)
                self.echo.spoken(text)
                for audio in engine.synthesize(text, self.settings.data.speech_rate, stop):
                    if epoch != self.epoch or stop.is_set():  # barge-in durante la sintesi
                        stop.set()
                        break
                    self.player.write(audio, engine.sample_rate)
            except Exception as e:
                log.exception("Errore TTS")
                self._notify_threadsafe({"type": "error", "message": f"Sintesi vocale fallita: {e}"})
            finally:
                self._tts_busy = False

    # ========================================================= comandi UI
    async def handle_ui_command(self, msg: dict) -> None:
        cmd = msg.get("cmd")
        if cmd == "set_listening":
            self.listening = bool(msg.get("value"))
            if not self.listening:
                self.user_speaking = False
            await self.hub.broadcast_ui({"type": "listening", "value": self.listening})
            await self.push_bridge_state()
        elif cmd == "stop_speaking":
            self._interrupt_audio()
            self._drain_tts()
            if self.current_id:
                self.hub.send_bridge_nowait({
                    "type": "cancel", "id": self.current_id,
                    "stop_generation": self.settings.data.stop_lumo_on_barge_in,
                })
                self.current_id = None
                self.awaiting_lumo = False
        elif cmd == "test_voice":
            self.say("Ciao! Questa è la voce che userò per leggerti le risposte di Lumo.")
        elif cmd == "send_text":
            text = str(msg.get("text", "")).strip()
            if text:
                await self.send_prompt(text)
        elif cmd == "refresh":
            await self.hub.broadcast_ui(self.snapshot())
        elif cmd == "set":
            await self._apply_setting(msg.get("key"), msg.get("value"))

    async def _apply_setting(self, key: str, value) -> None:
        try:
            self.settings.update(key, value)
        except Exception as e:
            await self.hub.broadcast_ui({"type": "error", "message": str(e)})
            return
        try:
            if key == "input_device":
                await self.loop.run_in_executor(None, self._start_mic)
            elif key == "output_device":
                await self.loop.run_in_executor(None, self.player.set_device, value)
            elif key == "voice":
                await self.loop.run_in_executor(None, self.tts.get, value)
            elif key == "stt_profile":
                if value not in STT_PROFILES:
                    raise ValueError(f"Profilo sconosciuto: {value}")
                self.loading = True          # chiude il microfono durante il cambio
                try:
                    self.stt = await self.loop.run_in_executor(self.stt_executor, make_transcriber, self.settings.data)
                    await self.loop.run_in_executor(self.stt_executor, self._warmup_stt)
                finally:
                    self.loading = False
            elif key == "debug_dom":
                self.hub.send_bridge_nowait({"type": "config", "debug": bool(value)})
        except Exception as e:
            log.exception("Impostazione %s non applicata", key)
            await self.hub.broadcast_ui({"type": "error", "message": f"{key}: {e}"})
        await self.hub.broadcast_ui({"type": "settings", "settings": self.settings.as_dict()})
