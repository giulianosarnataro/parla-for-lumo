"""Comandi vocali: parola "Lumo", comandi di stop, riconoscimento dell'eco.

- fix_lumo():      corregge le storpiature tipiche di Whisper ("Lumò", "Lummo", "Lu mo"...)
- parse_command(): riconosce "Lumo, ..." (attivazione) e "stop / basta / fermati" (interruzione)
- EchoGuard:       scarta le trascrizioni che sono solo la voce dell'app captata dal microfono
"""
from __future__ import annotations

import collections
import re
import time
import unicodedata

# varianti con cui Whisper scrive "Lumo" (solo forme che non sono parole italiane comuni)
_LUMO_VARIANTS = re.compile(r"\b(lumò|lummo|lumu|lumoh|loomo|lu\s?mo|l['’]umo)\b", re.IGNORECASE)
# a inizio frase anche "lume"/"lomo"/"limo" sono quasi sempre "Lumo" detto come richiamo
_LEAD = r"^\W*(?:(?:ehi|hey|ehy|ok|okay|ciao|senti|allora)\W+)?"
_WAKE = re.compile(_LEAD + r"(?:lumo|lume|lomo|limo|luma)\b\W*", re.IGNORECASE)
_STOP_WORDS = r"(?:stop|basta|fermati|ferma(?:ti)?|zitto|zitta|silenzio|aspetta|interrompi|smettila|pausa)"
_STOP = re.compile(_LEAD + r"(?:(?:lumo|lume|lomo)\W+)?" + _STOP_WORDS + r"\b\W*", re.IGNORECASE)


def fix_lumo(text: str) -> str:
    text = _LUMO_VARIANTS.sub("Lumo", text)
    return re.sub(r"\blumo\b", "Lumo", text, flags=re.IGNORECASE)


def parse_command(text: str) -> tuple[str | None, str]:
    """Restituisce (comando, resto): comando = "stop" | "wake" | None."""
    m = _STOP.match(text)
    if m:
        rest = text[m.end():].strip()
        return "stop", rest[:1].upper() + rest[1:] if rest else ""
    m = _WAKE.match(text)
    if m:
        rest = text[m.end():].strip()
        return "wake", rest[:1].upper() + rest[1:] if rest else ""
    return None, text


def _words(text: str) -> list[str]:
    t = unicodedata.normalize("NFKD", text.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return [w for w in re.findall(r"[a-z0-9]+", t) if len(w) > 2]


class EchoGuard:
    """Ricorda ciò che l'app ha detto negli ultimi secondi: se una trascrizione
    coincide in gran parte con quel testo, è la voce dell'app sentita dal microfono."""

    def __init__(self, window_s: float = 25.0):
        self.window = window_s
        self._recent: collections.deque[tuple[float, set[str]]] = collections.deque(maxlen=40)

    def spoken(self, text: str) -> None:
        self._recent.append((time.monotonic(), set(_words(text))))

    def is_echo(self, text: str, threshold: float = 0.6) -> bool:
        words = _words(text)
        if not words:
            return False
        now = time.monotonic()
        recent: set[str] = set()
        for t, ws in self._recent:
            if now - t <= self.window:
                recent |= ws
        return sum(w in recent for w in words) / len(words) >= threshold
