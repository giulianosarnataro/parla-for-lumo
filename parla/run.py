"""Avvio di Parla.

  python run.py              avvio manuale, con i messaggi nel terminale
  python run.py --debug      log dettagliati
  python run.py --offline    vieta qualsiasi download di modelli

  --native      usato da Chrome (native messaging, vedi install_windows.ps1):
                avvia il server in background come processo indipendente e
                termina subito.
  --background  il server avviato in quel modo: niente finestra, log in
                logs/parla.log, si spegne da solo quando per 2 minuti
                nessuna estensione è collegata (cioè quando chiudi Chrome).
"""
from __future__ import annotations

import argparse
import logging
import logging.handlers
import os
import socket
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# Niente telemetria dalle librerie Hugging Face, in nessun caso.
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ["OPENVINO_TELEMETRY_OPTOUT"] = "1"   # niente statistiche d'uso a Intel (Google Analytics)
os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")


def port_in_use(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex((host, port)) == 0


def launch_background() -> None:
    """Modalità --native: Chrome ci ha avviati. Facciamo partire il server come
    processo separato e senza finestra, poi usciamo subito (senza scrivere su
    stdout, che Chrome legge)."""
    import subprocess

    exe = Path(sys.executable)
    if os.name == "nt" and exe.with_name("pythonw.exe").exists():
        exe = exe.with_name("pythonw.exe")       # nessuna finestra del terminale
    kwargs = dict(cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                  stderr=subprocess.DEVNULL, close_fds=True)
    if os.name == "nt":
        kwargs["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED | NEW_GROUP | NO_WINDOW
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen([str(exe), str(ROOT / "run.py"), "--background"], **kwargs)


def setup_background_mode() -> None:
    log_dir = ROOT / "logs"
    log_dir.mkdir(exist_ok=True)
    out = open(log_dir / "parla-stderr.log", "a", encoding="utf-8", buffering=1)
    sys.stdout = out
    sys.stderr = out


def setup_logging(native: bool, debug: bool) -> None:
    level = logging.DEBUG if debug else logging.INFO
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s", "%H:%M:%S")
    root = logging.getLogger()
    root.setLevel(level)
    if native:
        h = logging.handlers.RotatingFileHandler(ROOT / "logs" / "parla.log", maxBytes=1_000_000,
                                                 backupCount=2, encoding="utf-8")
    else:
        h = logging.StreamHandler()
    h.setFormatter(fmt)
    root.addHandler(h)


def main() -> None:
    parser = argparse.ArgumentParser(description="Parla: chat vocale locale per Proton Lumo")
    parser.add_argument("--no-browser", action="store_true", help="non aprire il pannello automaticamente")
    parser.add_argument("--debug", action="store_true", help="log dettagliati")
    parser.add_argument("--offline", action="store_true",
                        help="vieta qualsiasi download di modelli (usa solo file già scaricati)")
    parser.add_argument("--native", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--background", action="store_true", help=argparse.SUPPRESS)
    # Chrome aggiunge argomenti propri (origine dell'estensione, handle della finestra): li ignoriamo
    args, _unknown = parser.parse_known_args()

    if args.background:
        setup_background_mode()
    if args.offline:
        os.environ["HF_HUB_OFFLINE"] = "1"

    # Controllo rapido, PRIMA di caricare librerie pesanti
    from server.config import SettingsStore

    settings = SettingsStore()
    s = settings.data
    if s.host not in ("127.0.0.1", "localhost"):
        raise SystemExit("Per sicurezza il server deve ascoltare solo su 127.0.0.1")
    if port_in_use(s.host, s.port):
        if args.native or args.background:
            sys.exit(0)   # c'è già un server attivo: va bene così
        raise SystemExit(
            f"\n  La porta {s.port} è già in uso: probabilmente Parla è già avviato in un'altra finestra.\n"
            "  Chiudi quella finestra (o premi Ctrl+C al suo interno) e riprova.\n"
            f"  Su Windows per trovarlo:  netstat -ano | findstr :{s.port}   poi   taskkill /PID <numero> /F\n"
        )

    if args.native:
        launch_background()
        sys.exit(0)

    setup_logging(args.background, args.debug)

    import uvicorn
    from server.main import create_app

    app = create_app(settings, auto_exit=args.background)
    url = f"http://127.0.0.1:{s.port}/"
    if not args.background:
        if s.auto_open_panel and not args.no_browser:
            import webbrowser
            threading.Timer(1.5, lambda: webbrowser.open(url)).start()
        print("\n  Parla è attivo: usa il pulsante in basso a destra nella pagina di Lumo.")
        print(f"  (Pannello anche in una scheda separata: {url})\n")
    else:
        logging.getLogger("parla").info("Avviato automaticamente da Chrome (in background)")
    extra = {"log_config": None} if args.background else {}   # in modalità Chrome: niente output su console
    uvicorn.run(app, host=s.host, port=s.port, log_level="warning", **extra)


if __name__ == "__main__":
    main()
