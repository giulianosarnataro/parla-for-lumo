"""Silero VAD eseguito direttamente con onnxruntime (niente PyTorch).

Il modello lavora a 16 kHz su frame da 512 campioni (32 ms). Dalla v5 il modello
si aspetta anche 64 campioni di "contesto" (la coda del frame precedente)
concatenati davanti al frame corrente, più uno stato ricorrente [2, 1, 128].
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import onnxruntime as ort

SAMPLE_RATE = 16000
FRAME_SAMPLES = 512
FRAME_MS = FRAME_SAMPLES * 1000 // SAMPLE_RATE  # 32 ms
_CONTEXT = 64


class SileroVAD:
    def __init__(self, model_path: Path):
        if not Path(model_path).exists():
            raise FileNotFoundError(
                f"Modello Silero VAD non trovato in {model_path}. "
                "Esegui: python scripts/download_models.py"
            )
        opts = ort.SessionOptions()
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = 1
        opts.log_severity_level = 3
        self._session = ort.InferenceSession(
            str(model_path), sess_options=opts, providers=["CPUExecutionProvider"]
        )
        self._sr = np.array(SAMPLE_RATE, dtype=np.int64)
        self.reset()

    def reset(self) -> None:
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._context = np.zeros((1, _CONTEXT), dtype=np.float32)

    def __call__(self, frame: np.ndarray) -> float:
        """Restituisce la probabilità (0–1) che il frame contenga voce."""
        if frame.shape[-1] != FRAME_SAMPLES:
            raise ValueError(f"Il frame deve avere {FRAME_SAMPLES} campioni")
        x = np.concatenate([self._context, frame.reshape(1, -1).astype(np.float32)], axis=1)
        out, state = self._session.run(None, {"input": x, "state": self._state, "sr": self._sr})
        self._state = state
        self._context = x[:, -_CONTEXT:]
        return float(out[0][0])
