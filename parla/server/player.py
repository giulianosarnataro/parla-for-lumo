"""Riproduzione audio interrompibile all'istante.

Lo stream di uscita resta sempre aperto (niente latenza di avvio) e nel callback
preleva campioni da un buffer interno. `stop()` svuota il buffer: entro un blocco
(~20 ms) l'audio tace. Tiene anche traccia dell'energia appena riprodotta, usata
dal filtro anti-eco del VAD.
"""
from __future__ import annotations

import collections
import logging
import threading
import time

import numpy as np
import sounddevice as sd
import soxr

log = logging.getLogger("parla.player")


class AudioPlayer:
    def __init__(self, device: int | None = None):
        self.device = device
        self._lock = threading.Lock()
        self._chunks: collections.deque[np.ndarray] = collections.deque()
        self._stream: sd.OutputStream | None = None
        self.rate = 48000
        self._rms_hist: collections.deque[tuple[float, float]] = collections.deque(maxlen=64)
        self._last_sound = 0.0
        self.gain = 1.0     # abbassato durante il "ducking" mentre l'utente parla sopra

    # ----------------------------------------------------------- lifecycle
    def start(self) -> None:
        info = sd.query_devices(self.device, "output")
        self.rate = int(info["default_samplerate"])
        self._stream = sd.OutputStream(
            samplerate=self.rate,
            channels=1,
            dtype="float32",
            blocksize=int(self.rate * 0.02),
            device=self.device,
            callback=self._callback,
        )
        self._stream.start()
        log.info("Uscita audio: %s @ %d Hz", info["name"], self.rate)

    def close(self) -> None:
        self.stop()
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            finally:
                self._stream = None

    def set_device(self, device: int | None) -> None:
        self.close()
        self.device = device
        self.start()

    # ------------------------------------------------------------- playback
    def write(self, audio: np.ndarray, sample_rate: int) -> None:
        """Accoda audio mono float32 [-1, 1] (ricampionato alla frequenza del dispositivo)."""
        if audio.size == 0:
            return
        audio = audio.astype(np.float32, copy=False)
        if sample_rate != self.rate:
            audio = soxr.resample(audio, sample_rate, self.rate).astype(np.float32)
        with self._lock:
            self._chunks.append(audio)

    def stop(self) -> None:
        """Interrompe subito la riproduzione e scarta l'audio in coda."""
        with self._lock:
            self._chunks.clear()

    def has_pending(self) -> bool:
        with self._lock:
            return bool(self._chunks)

    def is_playing(self) -> bool:
        # consideriamo "in riproduzione" anche i ~150 ms successivi all'ultimo
        # campione, per coprire la latenza di uscita e la coda dell'eco
        return self.has_pending() or (time.monotonic() - self._last_sound) < 0.15

    def seconds_since_sound(self) -> float:
        return time.monotonic() - self._last_sound

    def recent_rms(self, window: float = 0.35) -> float:
        """Energia massima riprodotta nell'ultima finestra (copre la latenza mic/casse)."""
        now = time.monotonic()
        vals = [r for t, r in list(self._rms_hist) if now - t <= window]
        return max(vals) if vals else 0.0

    def _callback(self, outdata, frames, time_info, status):  # thread audio PortAudio
        out = outdata[:, 0]
        filled = 0
        with self._lock:
            while filled < frames and self._chunks:
                chunk = self._chunks[0]
                n = min(len(chunk), frames - filled)
                out[filled:filled + n] = chunk[:n]
                if n == len(chunk):
                    self._chunks.popleft()
                else:
                    self._chunks[0] = chunk[n:]
                filled += n
        out[filled:] = 0.0
        if self.gain != 1.0:
            out[:filled] *= self.gain
        now = time.monotonic()
        if filled:
            self._last_sound = now
            self._rms_hist.append((now, float(np.sqrt(np.mean(out[:filled] ** 2)))))
        else:
            self._rms_hist.append((now, 0.0))
