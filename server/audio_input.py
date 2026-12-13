"""Acquisizione microfono + segmentazione del parlato con Silero VAD.

- MicCapture apre il microfono alla sua frequenza nativa (più compatibile di
  forzare 16 kHz, che su molti driver Windows/WASAPI fallisce), ricampiona a
  16 kHz con soxr e consegna frame da 512 campioni in una coda.
- SpeechSegmenter gira in un thread dedicato: per ogni frame calcola la
  probabilità di voce, decide quando inizia/finisce un turno e gestisce il
  barge-in e il filtro anti-eco mentre l'app sta parlando.
"""
from __future__ import annotations

import collections
import logging
import queue
import threading
from typing import Callable

import numpy as np
import sounddevice as sd
import soxr

from .config import SettingsStore
from .vad import FRAME_MS, FRAME_SAMPLES, SAMPLE_RATE, SileroVAD

log = logging.getLogger("parla.mic")


class MicCapture:
    def __init__(self, device: int | None, frames_out: "queue.Queue[np.ndarray]"):
        self.device = device
        self.frames_out = frames_out
        self._stream: sd.InputStream | None = None
        self._resampler: soxr.ResampleStream | None = None
        self._pending = np.zeros(0, dtype=np.float32)
        self._lock = threading.Lock()

    def start(self) -> None:
        info = sd.query_devices(self.device, "input")
        native_rate = int(info["default_samplerate"])
        if native_rate != SAMPLE_RATE:
            self._resampler = soxr.ResampleStream(native_rate, SAMPLE_RATE, 1, dtype="float32")
        blocksize = int(native_rate * 0.02)  # 20 ms
        self._stream = sd.InputStream(
            samplerate=native_rate,
            channels=1,
            dtype="float32",
            blocksize=blocksize,
            device=self.device,
            callback=self._callback,
        )
        self._stream.start()
        log.info("Microfono avviato: %s @ %d Hz", info["name"], native_rate)

    def stop(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            finally:
                self._stream = None

    def _callback(self, indata, frames, time_info, status):  # thread audio PortAudio
        if status:
            log.debug("Stato input: %s", status)
        mono = indata[:, 0].astype(np.float32, copy=True)
        if self._resampler is not None:
            mono = self._resampler.resample_chunk(mono)
        with self._lock:
            buf = np.concatenate([self._pending, mono])
            n = len(buf) // FRAME_SAMPLES
            for i in range(n):
                frame = buf[i * FRAME_SAMPLES:(i + 1) * FRAME_SAMPLES]
                try:
                    self.frames_out.put_nowait(frame)
                except queue.Full:
                    pass  # meglio perdere un frame che bloccare il thread audio
            self._pending = buf[n * FRAME_SAMPLES:]


class SpeechSegmenter(threading.Thread):
    """Macchina a stati: silenzio -> (voce sostenuta) -> turno -> (silenzio) -> fine turno."""

    def __init__(
        self,
        vad: SileroVAD,
        settings: SettingsStore,
        frames_in: "queue.Queue[np.ndarray]",
        *,
        is_enabled: Callable[[], bool],
        is_playing: Callable[[], bool],
        playback_rms: Callable[[], float],
        on_speech_start: Callable[[bool], None],
        on_utterance: Callable[[np.ndarray, tuple], None],
        on_level: Callable[[float, float], None] | None = None,
        on_pause: Callable[[np.ndarray, tuple], None] | None = None,
    ):
        super().__init__(daemon=True, name="speech-segmenter")
        self.vad = vad
        self.settings = settings
        self.frames_in = frames_in
        self.is_enabled = is_enabled
        self.is_playing = is_playing
        self.playback_rms = playback_rms
        self.on_speech_start = on_speech_start
        self.on_utterance = on_utterance
        self.on_level = on_level
        self.on_pause = on_pause
        self._turn = 0
        self._stop = threading.Event()
        self._echo_gain = 1.0      # stima |mic| / |altoparlante| (anti-eco a energia)
        self._noise_floor = 1e-3
        self._level_counter = 0
        self._reset()

    # ------------------------------------------------------------------ util
    def _reset(self) -> None:
        s = self.settings.data
        maxlen = max(1, (s.pre_roll_ms + max(s.min_speech_ms, s.barge_in_min_speech_ms)) // FRAME_MS + 1)
        self._preroll: collections.deque[np.ndarray] = collections.deque(maxlen=maxlen)
        self._in_speech = False
        self._voiced_run = 0
        self._silence_run = 0
        self._buffer: list[np.ndarray] = []
        self._voiced = 0           # frame con voce nel turno: identifica "quanto hai detto"
        self._spec_sent = False

    def stop(self) -> None:
        self._stop.set()

    def _echo_filter(self, frame: np.ndarray, prob: float) -> float:
        """In modalità altoparlanti: azzera la probabilità se l'energia del microfono
        è spiegabile come eco di ciò che stiamo riproducendo.

        Stimiamo il guadagno d'eco (rapporto energia mic/uscita) mentre l'utente
        tace e consideriamo "voce dell'utente" solo ciò che lo supera di
        `echo_margin` volte. È un double-talk detector semplice: non sostituisce
        la cancellazione d'eco del sistema operativo o delle cuffie.
        """
        mic_rms = float(np.sqrt(np.mean(frame * frame)) + 1e-9)
        out_rms = self.playback_rms()
        if out_rms < 1e-4:
            return prob
        expected_echo = self._echo_gain * out_rms
        margin = self.settings.data.echo_margin
        if mic_rms > max(expected_echo * margin, self._noise_floor * 4):
            return prob  # l'utente parla sopra l'eco
        # aggiorna la stima solo quando con buona probabilità sentiamo solo eco
        ratio = min(mic_rms / out_rms, 4.0)
        self._echo_gain = 0.95 * self._echo_gain + 0.05 * ratio
        return 0.0

    # ------------------------------------------------------------------ loop
    def run(self) -> None:
        while not self._stop.is_set():
            try:
                frame = self.frames_in.get(timeout=0.2)
            except queue.Empty:
                continue

            s = self.settings.data
            if not self.is_enabled():
                if self._in_speech or self._voiced_run:
                    self._reset()
                    self.vad.reset()
                continue

            playing = self.is_playing()
            if playing and s.barge_in_mode == "off":
                # Half-duplex: il microfono è sordo mentre l'app parla.
                if self._in_speech or self._voiced_run:
                    self._reset()
                self.vad(frame)  # mantiene coerente lo stato ricorrente del modello
                continue

            prob = self.vad(frame)
            rms = float(np.sqrt(np.mean(frame * frame)))
            if not playing and prob < 0.2:
                self._noise_floor = 0.98 * self._noise_floor + 0.02 * rms

            if playing and s.barge_in_mode in ("speakers", "keyword"):
                prob = self._echo_filter(frame, prob)
                threshold = s.vad_threshold_while_speaking
            else:
                threshold = s.vad_threshold
            min_speech = s.barge_in_min_speech_ms if playing else s.min_speech_ms
            neg_threshold = max(threshold - 0.15, 0.05)

            self._level_counter += 1
            if self.on_level and self._level_counter % 3 == 0:  # ~10 aggiornamenti/s
                self.on_level(rms, prob)

            if not self._in_speech:
                self._preroll.append(frame)
                if prob >= threshold:
                    self._voiced_run += 1
                    if self._voiced_run * FRAME_MS >= min_speech:
                        self._in_speech = True
                        self._silence_run = 0
                        self._buffer = list(self._preroll)
                        self._turn += 1
                        self.on_speech_start(playing)
                else:
                    self._voiced_run = max(0, self._voiced_run - 1)
                continue

            # --- dentro un turno
            self._buffer.append(frame)
            if prob < neg_threshold:
                self._silence_run += 1
            else:
                self._silence_run = 0
                self._voiced += 1
                self._spec_sent = False
            total_ms = len(self._buffer) * FRAME_MS
            key = (self._turn, self._voiced)
            if self._silence_run * FRAME_MS >= s.end_silence_ms or total_ms >= s.max_utterance_s * 1000:
                audio = self._trimmed()
                self._reset()
                self.vad.reset()
                self.on_utterance(audio, key)
            elif (self.on_pause and not self._spec_sent
                  and self._silence_run * FRAME_MS >= min(s.speculative_ms, s.end_silence_ms - 100)):
                # TRASCRIZIONE ANTICIPATA: alla prima breve pausa trascriviamo già;
                # se poi non riprendi a parlare, il testo è pronto quando il turno si chiude
                self._spec_sent = True
                self.on_pause(self._trimmed(), key)

    def _trimmed(self) -> np.ndarray:
        """Audio del turno senza gran parte del silenzio finale (ne restano ~200 ms)."""
        keep_tail = max(0, self._silence_run - 200 // FRAME_MS)
        frames = self._buffer[: len(self._buffer) - keep_tail] if keep_tail else self._buffer
        return np.concatenate(frames).astype(np.float32)
