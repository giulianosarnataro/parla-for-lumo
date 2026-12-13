"""Crea dist/parla-chrome-web-store.zip, pronto da caricare sul Chrome Web Store.

Differenze rispetto alla cartella extension/:
- niente campo "key" nel manifest (lo store assegna il proprio ID);
- niente extension-id.txt.

Dopo la pubblicazione, aggiungi l'ID assegnato dallo store come nuova riga in
extension/extension-id.txt e rilancia INSTALLA.bat (o install_windows.ps1):
cosi' anche la versione dello store potra' avviare il server.
"""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "extension"
OUT = ROOT / "dist" / "parla-chrome-web-store.zip"
SKIP = {"extension-id.txt"}


def main() -> None:
    OUT.parent.mkdir(exist_ok=True)
    manifest = json.loads((SRC / "manifest.json").read_text(encoding="utf-8"))
    manifest.pop("key", None)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))
        for f in sorted(SRC.rglob("*")):
            rel = f.relative_to(SRC).as_posix()
            if f.is_file() and rel != "manifest.json" and f.name not in SKIP:
                z.write(f, rel)
    print(f"Creato: {OUT}")
    print(f"Versione: {manifest['version']}  -  file: {len(zipfile.ZipFile(OUT).namelist())}")


if __name__ == "__main__":
    main()
