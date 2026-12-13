"""Motori TTS locali.

Identificatori di voce:
  pocket:giovanni  -> Pocket TTS (Kyutai), modello italiano, voce Giovanni (predefinita)
  pocket:<file>    -> Pocket TTS con voce clonata da models/voices/<file> (.wav o .safetensors)
  piper:<nome>     -> models/piper/<nome>.onnx (+ .onnx.json), leggerissimo
  kokoro:<voce>    -> Kokoro-82M (if_sara, im_nicola)

Tutti i motori espongono synthesize(text, speed, stop) che produce blocchi
numpy float32 man mano che sono pronti; `stop` (threading.Event) interrompe
la generazione in caso di barge-in o di "Stop lettura".
"""
from __future__ import annotations

import importlib.util
import logging
import threading
from typing import Iterator

import numpy as np

from .config import PIPER_DIR, VOICES_DIR

log = logging.getLogger("parla.tts")

KOKORO_IT_VOICES = {"if_sara": "Sara (F)", "im_nicola": "Nicola (M)"}


def _import_piper():
    try:
        import piper_tts as piper  # nome del pacchetto da piper-tts >= 1.4
    except ImportError:
        import piper  # versioni precedenti
    return piper


class PiperEngine:
    def __init__(self, name: str, settings=None):
        self.settings = settings
        model = PIPER_DIR / f"{name}.onnx"
        if not model.exists():
            raise FileNotFoundError(
                f"Voce Piper non trovata: {model}. Esegui: python scripts/download_models.py --voices {name}"
            )
        piper = _import_piper()
        self._piper = piper
        self.voice = piper.PiperVoice.load(str(model))
        self.sample_rate = int(self.voice.config.sample_rate)

    def synthesize(self, text: str, speed: float, stop: threading.Event | None = None) -> Iterator[np.ndarray]:
        length_scale = 1.0 / max(speed, 0.1)
        if hasattr(self._piper, "SynthesisConfig"):  # API >= 1.3: un chunk per frase
            s = self.settings
            cfg = self._piper.SynthesisConfig(
                length_scale=length_scale,
                noise_scale=getattr(s, "piper_noise_scale", None),
                noise_w_scale=getattr(s, "piper_noise_w", None),
            )
            pause = np.zeros(int(self.sample_rate * getattr(s, "piper_sentence_silence", 0.0)), dtype=np.float32)
            for chunk in self.voice.synthesize(text, syn_config=cfg):
                yield np.asarray(chunk.audio_float_array, dtype=np.float32)
                if pause.size:
                    yield pause
        else:  # API 1.2
            for raw in self.voice.synthesize_stream_raw(text, length_scale=length_scale):
                yield np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


class KokoroEngine:
    sample_rate = 24000

    def __init__(self, voice: str):
        from kokoro import KPipeline  # import pesante (PyTorch): solo se richiesto
        self.voice = voice
        self.pipeline = KPipeline(lang_code="i", repo_id="hexgrad/Kokoro-82M")

    def synthesize(self, text: str, speed: float, stop: threading.Event | None = None) -> Iterator[np.ndarray]:
        for _gs, _ps, audio in self.pipeline(text, voice=self.voice, speed=speed, split_pattern=r"\n+"):
            if audio is None:
                continue
            if hasattr(audio, "detach"):
                audio = audio.detach().cpu().numpy()
            yield np.asarray(audio, dtype=np.float32)


class PocketEngine:
    """Pocket TTS di Kyutai: 100M parametri, pensato per girare su CPU, in streaming.

    La velocità di lettura non è regolabile nativamente: se diversa da 1.0 la
    frase viene generata per intero e poi accelerata/rallentata senza cambiare
    il tono (time-stretch WSOLA), al prezzo di un po' di latenza in più.
    """

    PREDEFINED = {"giovanni": "Giovanni (M)"}

    def __init__(self, voice: str):
        import torch
        from pocket_tts import TTSModel

        # Pocket usa 2 core per scelta progettuale: evitiamo che PyTorch occupi
        # tutta la CPU mentre Whisper e il resto lavorano
        torch.set_num_threads(max(2, min(4, torch.get_num_threads())))
        self.model = TTSModel.load_model(language="italian")
        self.sample_rate = int(self.model.sample_rate)
        if voice in self.PREDEFINED:
            src = voice
        else:
            path = VOICES_DIR / voice
            if not path.exists():
                raise FileNotFoundError(f"Campione vocale non trovato: {path}")
            src = str(path)
        self.state = self.model.get_state_for_audio_prompt(src)

    def synthesize(self, text: str, speed: float, stop: threading.Event | None = None) -> Iterator[np.ndarray]:
        try:
            stream = self.model.generate_audio_stream(self.state, text, stop=stop)
        except TypeError:  # versioni senza il parametro stop
            stream = self.model.generate_audio_stream(self.state, text)
        if abs(speed - 1.0) < 0.03:
            for chunk in stream:
                if stop is not None and stop.is_set():
                    break
                yield chunk.detach().cpu().numpy().astype(np.float32)
            return
        parts = []
        for chunk in stream:
            if stop is not None and stop.is_set():
                return
            parts.append(chunk.detach().cpu().numpy().astype(np.float32))
        if parts:
            yield time_stretch(np.concatenate(parts), speed)


def time_stretch(x: np.ndarray, speed: float, sr: int = 24000) -> np.ndarray:
    """Time-stretch WSOLA minimale: cambia la durata senza alterare l'intonazione."""
    if x.size < sr // 10:
        return x
    frame = int(sr * 0.040)
    hop_out = frame // 2
    hop_in = hop_out * speed
    tol = int(sr * 0.010)
    win = np.hanning(frame).astype(np.float32)
    n_frames = int((len(x) - frame - tol) / hop_in)
    if n_frames < 2:
        return x
    out = np.zeros(n_frames * hop_out + frame, dtype=np.float32)
    norm = np.zeros_like(out)
    prev_tail = x[:frame]
    for i in range(n_frames):
        center = int(i * hop_in)
        lo, hi = max(0, center - tol), min(len(x) - frame, center + tol)
        if i and hi > lo:
            # sposta il prelievo dove la forma d'onda continua meglio il frammento precedente
            target = prev_tail[hop_out:hop_out + frame // 2]
            best, best_c = center, -np.inf
            for pos in range(lo, hi + 1, 4):
                c = float(np.dot(x[pos:pos + frame // 2], target))
                if c > best_c:
                    best, best_c = pos, c
            center = best
        seg = x[center:center + frame]
        o = i * hop_out
        out[o:o + frame] += seg * win
        norm[o:o + frame] += win
        prev_tail = x[center:center + frame + hop_out] if center + frame + hop_out <= len(x) else seg
    norm[norm < 1e-3] = 1.0
    return out / norm


class TTSManager:
    """Carica i motori su richiesta e li tiene in cache."""

    def __init__(self, settings=None):
        self.settings = settings
        self._engines: dict[str, object] = {}
        self._lock = threading.Lock()

    @staticmethod
    def available_voices() -> list[dict]:
        voices = []
        if importlib.util.find_spec("pocket_tts") is not None:
            for vid, label in PocketEngine.PREDEFINED.items():
                voices.append({"id": f"pocket:{vid}", "label": f"Giovanni · Pocket TTS ★"})
            if VOICES_DIR.exists():
                for f in sorted(VOICES_DIR.iterdir()):
                    if f.suffix.lower() in (".wav", ".mp3", ".flac", ".safetensors"):
                        voices.append({"id": f"pocket:{f.name}", "label": f"{f.stem} · voce clonata"})
        piper_ok = (importlib.util.find_spec("piper_tts") is not None
                    or importlib.util.find_spec("piper") is not None)
        for onnx in (sorted(PIPER_DIR.glob("*.onnx")) if piper_ok else []):
            if onnx.with_suffix(".onnx.json").exists():
                name = onnx.stem
                voices.append({"id": f"piper:{name}", "label": "{} · Piper".format(name.split("-")[1].capitalize() if name.count("-") >= 2 else name)})
        if importlib.util.find_spec("kokoro") is not None:
            for vid, label in KOKORO_IT_VOICES.items():
                voices.append({"id": f"kokoro:{vid}", "label": f"{label} · Kokoro"})
        return voices

    def get(self, voice_id: str):
        with self._lock:
            if voice_id in self._engines:
                return self._engines[voice_id]
            kind, _, name = voice_id.partition(":")
            if kind == "pocket":
                engine = PocketEngine(name)
            elif kind == "piper":
                engine = PiperEngine(name, self.settings)
            elif kind == "kokoro":
                engine = KokoroEngine(name)
            else:
                raise ValueError(f"Voce sconosciuta: {voice_id}")
            self._engines[voice_id] = engine
            log.info("Voce caricata: %s", voice_id)
            return engine
