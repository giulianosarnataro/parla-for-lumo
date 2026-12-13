"""Scarica i modelli una volta sola. Dopo, l'app funziona offline (python run.py --offline).

Uso:
  python scripts/download_models.py
      -> Silero VAD + Whisper large-v3-turbo per OpenVINO + Pocket TTS italiano (Giovanni)

  python scripts/download_models.py --stt fw-small        # Whisper small per faster-whisper
  python scripts/download_models.py --tts piper --voices it_IT-paola-medium
  python scripts/download_models.py --tts kokoro          # richiede requirements-kokoro.txt
"""
from __future__ import annotations

import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ["OPENVINO_TELEMETRY_OPTOUT"] = "1"   # niente statistiche d'uso a Intel (Google Analytics)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from server.config import PIPER_DIR, SILERO_PATH, WHISPER_DIR  # noqa: E402
from server.stt import OV_TURBO_DIR, OV_TURBO_REPO  # noqa: E402

SILERO_URLS = [
    "https://github.com/snakers4/silero-vad/raw/master/src/silero_vad/data/silero_vad.onnx",
    "https://raw.githubusercontent.com/snakers4/silero-vad/master/src/silero_vad/data/silero_vad.onnx",
]
PIPER_BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0"
FW_MODELS = {"fw-small": "small", "fw-medium": "medium", "fw-turbo": "large-v3-turbo"}


def fetch(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"  ↓ {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "parla-downloader"})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f)
    tmp.replace(dest)


# ----------------------------------------------------------------- VAD
def download_silero() -> None:
    if SILERO_PATH.exists():
        print("✓ Silero VAD già presente")
        return
    print("• Silero VAD")
    for url in SILERO_URLS:
        try:
            fetch(url, SILERO_PATH)
            print("✓ Silero VAD")
            return
        except Exception as e:
            print(f"  (fallito: {e})")
    try:  # piano B: il modello è incluso nel pacchetto pip "silero-vad"
        with tempfile.TemporaryDirectory() as td:
            subprocess.check_call([sys.executable, "-m", "pip", "download", "--no-deps", "-q", "silero-vad", "-d", td])
            whl = glob.glob(os.path.join(td, "silero_vad-*.whl"))[0]
            with zipfile.ZipFile(whl) as z, z.open("silero_vad/data/silero_vad.onnx") as src, \
                    open(SILERO_PATH, "wb") as dst:
                shutil.copyfileobj(src, dst)
        print("✓ Silero VAD (dal pacchetto pip)")
    except Exception as e:
        sys.exit(f"✗ Impossibile scaricare Silero VAD: {e}")


# ----------------------------------------------------------------- STT
def download_openvino_whisper() -> None:
    if (OV_TURBO_DIR / "openvino_encoder_model.xml").exists():
        print("✓ Whisper large-v3-turbo (OpenVINO) già presente")
        return
    print(f"• Whisper large-v3-turbo per OpenVINO (~1,6 GB) da {OV_TURBO_REPO}")
    from huggingface_hub import snapshot_download
    snapshot_download(OV_TURBO_REPO, local_dir=str(OV_TURBO_DIR))
    print(f"✓ Whisper OpenVINO in {OV_TURBO_DIR}")


def download_faster_whisper(size: str) -> None:
    print(f"• Whisper '{size}' (faster-whisper)")
    from faster_whisper import download_model
    path = download_model(size, cache_dir=str(WHISPER_DIR))
    print(f"✓ Whisper '{size}' in {path}")


# ----------------------------------------------------------------- TTS
def download_pocket() -> None:
    print("• Pocket TTS, modello italiano e voce Giovanni (cache Hugging Face)")
    from pocket_tts import TTSModel
    model = TTSModel.load_model(language="italian")
    model.get_state_for_audio_prompt("giovanni")
    print("✓ Pocket TTS")


def piper_url(name: str, ext: str) -> str:
    lang_region, voice, quality = name.split("-", 2)   # es. it_IT-paola-medium
    lang = lang_region.split("_")[0]
    return f"{PIPER_BASE}/{lang}/{lang_region}/{voice}/{quality}/{name}{ext}"


def download_piper(names: list[str]) -> None:
    for name in names:
        onnx, cfg = PIPER_DIR / f"{name}.onnx", PIPER_DIR / f"{name}.onnx.json"
        if onnx.exists() and cfg.exists():
            print(f"✓ Voce Piper {name} già presente")
            continue
        print(f"• Voce Piper {name}")
        fetch(piper_url(name, ".onnx.json"), cfg)
        fetch(piper_url(name, ".onnx"), onnx)
        print(f"✓ Voce Piper {name}")


def download_kokoro() -> None:
    print("• Kokoro-82M (voci italiane if_sara, im_nicola)")
    from huggingface_hub import snapshot_download
    snapshot_download(
        "hexgrad/Kokoro-82M",
        allow_patterns=["config.json", "kokoro-v1_0.pth", "voices/if_sara.pt", "voices/im_nicola.pt"],
    )
    print("✓ Kokoro")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stt", nargs="*", default=["ov-turbo"],
                    help="ov-turbo (grafica Intel/CPU) | fw-small | fw-medium | fw-turbo")
    ap.add_argument("--tts", nargs="*", default=["pocket"], help="pocket | piper | kokoro")
    ap.add_argument("--voices", nargs="*", default=["it_IT-paola-medium"], help="voci Piper")
    args = ap.parse_args()

    download_silero()
    for stt in args.stt:
        if stt == "ov-turbo":
            download_openvino_whisper()
        elif stt in FW_MODELS:
            download_faster_whisper(FW_MODELS[stt])
        else:
            print(f"? profilo STT sconosciuto: {stt}")
    for tts in args.tts:
        {"pocket": download_pocket, "kokoro": download_kokoro}.get(tts, lambda: download_piper(args.voices))()
    print("\nFatto. Avvia con:  python run.py   (oppure  python run.py --offline)")


if __name__ == "__main__":
    main()
