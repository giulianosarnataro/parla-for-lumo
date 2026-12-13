"""Speech-to-Text locale.

Due motori, scelti tramite un "profilo" (impostazione `stt_profile`):

- OpenVINO GenAI (Intel): Whisper large-v3-turbo accelerato sulla grafica
  integrata Intel (Iris Xe, Arc) o sul processore. È il più preciso tra quelli
  che girano bene su un portatile senza scheda NVIDIA.
- faster-whisper (CTranslate2): modelli small/medium/turbo sul processore,
  oppure su GPU NVIDIA.
"""
from __future__ import annotations

import importlib.util
import logging
import re

import numpy as np

from .config import OV_CACHE_DIR, OV_WHISPER_DIR, WHISPER_DIR

log = logging.getLogger("parla.stt")

OV_TURBO_REPO = "OpenVINO/whisper-large-v3-turbo-fp16-ov"
OV_TURBO_DIR = OV_WHISPER_DIR / OV_TURBO_REPO.split("/")[1]

# profilo -> (motore, dispositivo, modello, etichetta per il pannello)
STT_PROFILES: dict[str, tuple[str, str, str, str]] = {
    "ov-gpu":    ("openvino", "GPU", str(OV_TURBO_DIR), "Whisper turbo · grafica Intel ★"),
    "ov-cpu":    ("openvino", "CPU", str(OV_TURBO_DIR), "Whisper turbo · processore (lento)"),
    "fw-small":  ("faster-whisper", "auto", "small", "Whisper small · veloce, meno preciso"),
    "fw-medium": ("faster-whisper", "auto", "medium", "Whisper medium · processore"),
    "fw-turbo":  ("faster-whisper", "auto", "large-v3-turbo", "Whisper turbo · NVIDIA (faster-whisper)"),
}

PROMPT_IT = "Lumo, domanda rivolta all'assistente Lumo, in italiano, con punteggiatura."
HOTWORDS = "Lumo"

# Frasi che Whisper "allucina" sul silenzio o sul rumore (dataset di sottotitoli)
_HALLUCINATIONS = [
    r"sottotitoli (creati|a cura|e revisione)",
    r"amara\.org",
    r"grazie (a tutti )?per (la visione|l'?attenzione|aver guardato)",
    r"iscriviti al canale",
    r"qtss",
    r"^\W*(grazie|ciao)\W*$",
]
_HALLU_RE = re.compile("|".join(_HALLUCINATIONS), re.IGNORECASE)


def _clean_result(text: str) -> str:
    text = (text or "").strip()
    if not text or _HALLU_RE.search(text):
        if text:
            log.info("Scartata probabile allucinazione: %r", text)
        return ""
    return text


def available_profiles() -> list[dict]:
    out = []
    ov_ok = importlib.util.find_spec("openvino_genai") is not None and OV_TURBO_DIR.exists()
    fw_ok = importlib.util.find_spec("faster_whisper") is not None
    for pid, (engine, _dev, _model, label) in STT_PROFILES.items():
        if (engine == "openvino" and ov_ok) or (engine == "faster-whisper" and fw_ok):
            out.append({"id": pid, "label": label})
    return out


class OpenVINOTranscriber:
    def __init__(self, model_dir: str, device: str, language: str, beam_size: int):
        import openvino_genai as ov_genai
        from pathlib import Path

        if not Path(model_dir).exists():
            raise FileNotFoundError(
                f"Modello OpenVINO non trovato in {model_dir}. Esegui: python scripts/download_models.py"
            )
        OV_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        self.language = f"<|{language}|>"
        self.beam_size = beam_size
        self.device = device
        try:
            # CACHE_DIR: la compilazione per la GPU (lenta al primo avvio) viene riutilizzata
            self.pipe = ov_genai.WhisperPipeline(model_dir, device, CACHE_DIR=str(OV_CACHE_DIR))
        except Exception as e:
            if device == "CPU":
                raise
            log.warning("OpenVINO su %s non disponibile (%s): uso il processore", device, e)
            self.device = "CPU"
            self.pipe = ov_genai.WhisperPipeline(model_dir, "CPU", CACHE_DIR=str(OV_CACHE_DIR))
        self._use_prompt = True
        log.info("Whisper OpenVINO pronto su %s", self.device)

    def transcribe(self, audio: np.ndarray) -> str:
        if audio.size < 16000 * 0.3:
            return ""
        kwargs = dict(language=self.language, task="transcribe", return_timestamps=False,
                      num_beams=self.beam_size, max_new_tokens=220)
        if self._use_prompt:
            kwargs["hotwords"] = HOTWORDS
        samples = audio.astype(np.float32).tolist()
        try:
            if self._use_prompt:
                res = self.pipe.generate(samples, initial_prompt=PROMPT_IT, **kwargs)
            else:
                res = self.pipe.generate(samples, **kwargs)
        except Exception:
            if not self._use_prompt:
                raise
            self._use_prompt = False   # versioni di OpenVINO senza initial_prompt/hotwords
            kwargs.pop("hotwords", None)
            res = self.pipe.generate(samples, **kwargs)
        text = res.texts[0] if getattr(res, "texts", None) else str(res)
        return _clean_result(text)


class FasterWhisperTranscriber:
    def __init__(self, model_size: str, device: str, compute_type: str, language: str, beam_size: int):
        from faster_whisper import WhisperModel

        self.language = language
        self.beam_size = beam_size
        kwargs = dict(device=device, compute_type=compute_type, download_root=str(WHISPER_DIR))
        try:
            # Prima prova solo con i file locali: dopo il primo download nessuna rete.
            self.model = WhisperModel(model_size, local_files_only=True, **kwargs)
        except Exception:
            log.warning("Modello Whisper '%s' non presente in locale: download in corso...", model_size)
            self.model = WhisperModel(model_size, local_files_only=False, **kwargs)
        log.info("faster-whisper '%s' pronto (%s, %s)", model_size, device, compute_type)

    def transcribe(self, audio: np.ndarray) -> str:
        if audio.size < 16000 * 0.3:  # < 300 ms: troppo corto per essere un comando
            return ""
        segments, _info = self.model.transcribe(
            audio,
            language=self.language,
            beam_size=self.beam_size,
            vad_filter=False,                 # la segmentazione la fa già Silero
            condition_on_previous_text=False,
            without_timestamps=True,
            initial_prompt=PROMPT_IT,
            hotwords=HOTWORDS,
        )
        parts = [s.text.strip() for s in segments if not (s.no_speech_prob > 0.6 and s.avg_logprob < -1.0)]
        return _clean_result(" ".join(p for p in parts if p))


def make_transcriber(settings):
    """Crea il trascrittore per il profilo configurato."""
    s = settings
    profile = STT_PROFILES.get(s.stt_profile) or STT_PROFILES["fw-small"]
    engine, device, model, _label = profile
    if engine == "openvino":
        return OpenVINOTranscriber(model, device, s.language, s.beam_size)
    compute = s.whisper_compute_type
    return FasterWhisperTranscriber(model, s.whisper_device if device == "auto" else device, compute, s.language, s.beam_size)
