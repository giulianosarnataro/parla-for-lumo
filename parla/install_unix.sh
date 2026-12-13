#!/bin/sh
# Parla: fa avviare il server automaticamente da Chrome/Chromium/Brave/Edge (macOS e Linux).
#   sh install_unix.sh            installa
#   sh install_unix.sh --uninstall
set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
NAME="com.parla.server"
# un ID per riga in extension-id.txt -> elenco JSON di origini consentite
ORIGINS="$(grep -v '^#' "$ROOT/extension/extension-id.txt" | tr -d '\r' | awk 'NF{printf "%s\"chrome-extension://%s/\"", (n++?", ":""), $1}')"
if [ "$(uname)" = "Darwin" ]; then
  B="$HOME/Library/Application Support"
  DIRS="$B/Google/Chrome/NativeMessagingHosts
$B/Chromium/NativeMessagingHosts
$B/BraveSoftware/Brave-Browser/NativeMessagingHosts
$B/Microsoft Edge/NativeMessagingHosts"
else
  DIRS="$HOME/.config/google-chrome/NativeMessagingHosts
$HOME/.config/chromium/NativeMessagingHosts
$HOME/.config/BraveSoftware/Brave-Browser/NativeMessagingHosts
$HOME/.config/microsoft-edge/NativeMessagingHosts"
fi
# un percorso per riga: i nomi delle cartelle contengono spazi
echo "$DIRS" | while IFS= read -r D; do
  if [ "$1" = "--uninstall" ]; then rm -f "$D/$NAME.json"; continue; fi
  mkdir -p "$D"
  cat > "$D/$NAME.json" <<JSON
{
  "name": "$NAME",
  "description": "Parla - server vocale locale",
  "path": "$ROOT/native/parla-host.sh",
  "type": "stdio",
  "allowed_origins": [$ORIGINS]
}
JSON
done
echo "Fatto. Ricarica l'estensione e riavvia il browser. Log: $ROOT/logs/parla.log"
