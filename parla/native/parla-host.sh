#!/bin/sh
# Avviato da Chrome (native messaging) su macOS/Linux. Non scrivere nulla su stdout.
cd "$(dirname "$0")/.." || exit 1
if [ -x .venv/bin/python ]; then exec .venv/bin/python run.py --native; else exec python3 run.py --native; fi
