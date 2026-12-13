"""Configurazione centralizzata e persistente (settings.json nella root del progetto)."""
from __future__ import annotations

import json
import logging
import threading
from dataclasses import asdict, dataclass, fields
from pathlib import Path

log = logging.getLogger("parla.config")

ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "models"
PIPER_DIR = MODELS_DIR / "piper"
OV_WHISPER_DIR = MODELS_DIR / "whisper-openvino"
OV_CACHE_DIR = MODELS_DIR / "openvino-cache"
VOICES_DIR = MODELS_DIR / "voices"          # campioni per la clonazione vocale (Pocket TTS)
WHISPER_DIR = MODELS_DIR / "whisper"
SILERO_PATH = MODELS_DIR / "silero_vad.onnx"
SETTINGS_FILE = ROOT / "settings.json"
PANEL_DIR = ROOT / "extension" / "panel"   # stesso pannello usato dentro Lumo


@dataclass
class Settings:
    schema: int = 5                  # versione del formato di settings.json
    # --- Server -----------------------------------------------------------
    host: str = "127.0.0.1"          # NON cambiare in 0.0.0.0: il server deve restare locale
    port: int = 8765
    auto_open_panel: bool = False      # il pannello ora è dentro la pagina di Lumo

    # --- Dispositivi audio (indici di sounddevice; None = predefinito) ----
    input_device: int | None = None
    output_device: int | None = None

    # --- VAD (Silero) -------------------------------------------------------
    vad_threshold: float = 0.5               # probabilità minima per considerare "voce"
    min_speech_ms: int = 250                 # voce continua minima per aprire un turno
    end_silence_ms: int = 600                # silenzio che chiude il turno (regolabile dal pannello)
    speculative_ms: int = 250                # dopo questa pausa la trascrizione parte "in anticipo"
    pre_roll_ms: int = 300                   # audio conservato prima dell'attivazione
    max_utterance_s: float = 30.0            # taglio di sicurezza

    # --- Barge-in / anti-eco ---------------------------------------------
    # "keyword":    (predefinito) mentre Lumo risponde il microfono ascolta, ma
    #               interrompe SOLO se dici "stop/basta/fermati" o "Lumo, ...":
    #               rumori e voce dell'app vengono ignorati
    # "off":        il microfono è chiuso mentre Lumo elabora e parla
    # "headphones": qualunque voce interrompe subito (serve usare le cuffie)
    # "speakers":   qualunque voce interrompe, con soglie alzate e filtro anti-eco
    barge_in_mode: str = "keyword"
    duck_volume: float = 0.3         # volume della lettura mentre parli sopra (modalità keyword)
    # Se True, una domanda viene inviata solo se inizia con "Lumo" ("Lumo, che ore sono?")
    wake_word_required: bool = False
    reply_cooldown_ms: int = 700
    vad_threshold_while_speaking: float = 0.8
    barge_in_min_speech_ms: int = 400
    echo_margin: float = 3.0                 # di quanto la voce deve superare l'eco stimata

    # --- STT ---------------------------------------------------------------
    # Profilo di riconoscimento (vedi server/stt.py → STT_PROFILES):
    #   ov-gpu     Whisper large-v3-turbo con OpenVINO sulla grafica Intel (consigliato)
    #   ov-cpu     lo stesso modello sul processore (più lento)
    #   fw-small / fw-medium / fw-turbo   faster-whisper sul processore
    stt_profile: str = "ov-gpu"
    # parametri usati solo dai profili faster-whisper
    whisper_model: str = "small"
    whisper_device: str = "auto"             # auto | cpu | cuda
    whisper_compute_type: str = "int8"       # int8 (CPU) | float16 / int8_float16 (GPU)
    language: str = "it"
    beam_size: int = 1                       # 1 = più veloce; 3-5 = un po' più preciso

    # --- TTS ----------------------------------------------------------------
    # "pocket:giovanni" | "pocket:<file in models/voices>" | "piper:<nome>" | "kokoro:<voce>"
    voice: str = "pocket:giovanni"
    # Piper: variazione dell'intonazione (0.3 piatta – 1.0 molto mossa) e del ritmo
    piper_noise_scale: float = 0.667
    piper_noise_w: float = 0.8
    piper_sentence_silence: float = 0.15     # pausa tra le frasi, in secondi
    speech_rate: float = 1.0                 # 0.6 – 1.8

    # --- Lumo ---------------------------------------------------------------
    stop_lumo_on_barge_in: bool = True       # premi "Stop" su Lumo se lo interrompi parlando
    confirm_before_send: bool = False        # il testo dettato resta nella casella: lo invii tu
    read_typed_messages: bool = True         # leggi anche le risposte ai messaggi scritti a mano in Lumo
    debug_dom: bool = False                  # evidenzia nel DOM gli elementi rilevati


# Chiavi modificabili dal pannello (whitelist, con tipo atteso)
UI_EDITABLE = {
    "input_device": (int, type(None)),
    "output_device": (int, type(None)),
    "voice": (str,),
    "stt_profile": (str,),
    "speech_rate": (float, int),
    "barge_in_mode": (str,),
    "vad_threshold": (float, int),
    "stop_lumo_on_barge_in": (bool,),
    "wake_word_required": (bool,),
    "read_typed_messages": (bool,),
    "confirm_before_send": (bool,),
    "end_silence_ms": (int,),
    "debug_dom": (bool,),
}


class SettingsStore:
    """Wrapper thread-safe attorno a Settings con salvataggio su disco."""

    def __init__(self, path: Path = SETTINGS_FILE):
        self.path = path
        self._lock = threading.Lock()
        self.data = self._load()

    def _load(self) -> Settings:
        s = Settings()
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                known = {f.name for f in fields(Settings)}
                for k, v in raw.items():
                    if k in known:
                        setattr(s, k, v)
                if raw.get("schema", 1) < 2:
                    # aggiornamento dalla 1.0: nuovi valori predefiniti
                    s.barge_in_mode = "off"
                    s.voice = Settings.voice
                    s.stt_profile = Settings.stt_profile
                if raw.get("schema", 1) < 5 and s.end_silence_ms == 800:
                    s.end_silence_ms = 600           # novità 2.2: risposta più rapida
                if raw.get("schema", 1) < 5:
                    s.schema = Settings.schema
                    self.path.write_text(json.dumps(asdict(s), indent=2), encoding="utf-8")
                if raw.get("schema", 1) < 4 and s.barge_in_mode == "off":
                    s.barge_in_mode = "keyword"      # novità 2.1: interruzione con "stop"/"Lumo"
                if raw.get("schema", 1) < 4:
                    s.schema = Settings.schema
                    self.path.write_text(json.dumps(asdict(s), indent=2), encoding="utf-8")
                if raw.get("schema", 1) < 3:
                    s.auto_open_panel = False
                    s.schema = Settings.schema
                    self.path.write_text(json.dumps(asdict(s), indent=2), encoding="utf-8")
            except Exception as e:  # file corrotto: si riparte dai default
                log.warning("settings.json non leggibile (%s), uso i valori predefiniti", e)
        else:
            self.path.write_text(json.dumps(asdict(s), indent=2), encoding="utf-8")
        return s

    def save(self) -> None:
        with self._lock:
            self.path.write_text(json.dumps(asdict(self.data), indent=2), encoding="utf-8")

    def update(self, key: str, value) -> None:
        if key not in UI_EDITABLE:
            raise KeyError(f"Impostazione non modificabile: {key}")
        if not isinstance(value, UI_EDITABLE[key]) or (isinstance(value, bool) and bool not in UI_EDITABLE[key]):
            raise TypeError(f"Valore non valido per {key}: {value!r}")
        if key == "speech_rate":
            value = float(min(max(value, 0.6), 1.8))
        if key == "end_silence_ms":
            value = int(min(max(value, 300), 1500))
        if key == "vad_threshold":
            value = float(min(max(value, 0.2), 0.95))
        if key == "barge_in_mode" and value not in ("keyword", "headphones", "speakers", "off"):
            raise ValueError("barge_in_mode deve essere keyword | headphones | speakers | off")
        with self._lock:
            setattr(self.data, key, value)
        self.save()

    def as_dict(self) -> dict:
        return asdict(self.data)
