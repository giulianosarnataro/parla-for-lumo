"""Pulizia del testo di Lumo prima della sintesi vocale.

Il bridge estrae già il testo "renderizzato" dal DOM (senza simboli Markdown e
con i blocchi <pre> sostituiti dal marcatore [[CODE_BLOCK]]), ma durante lo
streaming può comparire Markdown grezzo: qui lo togliamo comunque.
"""
from __future__ import annotations

import re

CODE_MARKER = "[[CODE_BLOCK]]"
CODE_PHRASE = "Ho generato un blocco di codice."

_EMOJI = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF\U0000FE0F\U0000200D]+"
)


# etichette dell'interfaccia di Lumo che non vanno lette (anche se finiscono nel testo)
_UI_PHRASES = re.compile(
    r"conversazione\s+crittografata(\s+end[- ]to[- ]end)?|encrypted\s+conversation|"
    r"crittografat[ao]\s+end[- ]to[- ]end|end[- ]to[- ]end\s+encrypted",
    re.IGNORECASE,
)


def _url_to_speech(m: re.Match) -> str:
    host = m.group(1).lower()
    if host.startswith("www."):
        host = host[4:]
    return f" link a {host} "


def clean_for_speech(text: str) -> str:
    t = _UI_PHRASES.sub(" ", text)

    # blocchi di codice: marcatore del DOM e fence Markdown (anche non chiusi)
    t = t.replace(CODE_MARKER, f"\n{CODE_PHRASE}\n")
    t = re.sub(r"```.*?(```|$)", f"\n{CODE_PHRASE}\n", t, flags=re.S)
    # codice inline: breve -> lo leggiamo, lungo -> "codice"
    t = re.sub(r"`([^`\n]{1,40})`", r"\1", t)
    t = re.sub(r"`[^`\n]*`", " codice ", t)

    # immagini e link Markdown -> solo il testo
    t = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    # URL nudi -> "link a dominio"
    t = re.sub(r"https?://([^\s/)\]]+)[^\s)\]]*", _url_to_speech, t)

    # strutture a inizio riga
    t = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", t)            # titoli
    t = re.sub(r"(?m)^\s*>\s?", "", t)                    # citazioni
    t = re.sub(r"(?m)^\s*[-*+•]\s+", "", t)               # elenchi puntati
    t = re.sub(r"(?m)^\s*(\d+)[.)]\s+", r"\1: ", t)       # elenchi numerati
    t = re.sub(r"(?m)^\s*([-*_]\s*){3,}$", "", t)         # linee orizzontali
    t = re.sub(r"(?m)^\s*\|?\s*:?-{2,}.*$", "", t)        # separatori di tabella

    # enfasi
    t = re.sub(r"(\*\*|__)(.+?)\1", r"\2", t)
    t = re.sub(r"(?<!\w)[*_]([^*_\n]+)[*_](?!\w)", r"\1", t)
    t = re.sub(r"~~(.+?)~~", r"\1", t)

    # celle di tabella e simboli residui
    t = t.replace("|", ", ")
    t = re.sub(r"[*#~^<>{}\[\]\\]", " ", t)
    t = _EMOJI.sub(" ", t)

    # una sola frase "codice" anche per blocchi consecutivi
    phrase = re.escape(CODE_PHRASE)
    t = re.sub(rf"({phrase}\s*)+", CODE_PHRASE + " ", t)

    # spazi e virgole doppie
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"(\s*,\s*){2,}", ", ", t)
    t = re.sub(r"\s+([,.;:!?])", r"\1", t)
    t = t.strip(" ,")

    return t if re.search(r"\w", t) else ""
