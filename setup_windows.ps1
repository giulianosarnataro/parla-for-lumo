# Parla - installazione completa per Windows
# Si avvia con un doppio clic su INSTALLA.bat. Si puo' rilanciare in qualsiasi
# momento: salta cio' che e' gia' presente e aggiorna il resto.
#
#   1. trova Python 3.10-3.13 (se manca, propone di installarlo con winget)
#   2. crea l'ambiente .venv
#   3. installa le librerie (PyTorch in versione solo processore)
#   4. scarica i modelli: Silero VAD, Whisper large-v3-turbo per OpenVINO, voce Giovanni
#   5. configura l'avvio automatico del server con Chrome / Edge / Brave
#   6. apre la pagina delle estensioni per caricare Parla
param(
  [switch]$SkipModels,     # non scaricare i modelli
  [switch]$Piper           # installa anche Piper (GPL-3.0) e le voci di riserva Paola e Riccardo
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root
$env:OPENVINO_TELEMETRY_OPTOUT = "1"
$env:HF_HUB_DISABLE_TELEMETRY = "1"
$env:PYTHONIOENCODING = "utf-8"

function Step($text) {
  Write-Host ""
  Write-Host "==> $text" -ForegroundColor Cyan
}
function Fail($text) {
  Write-Host ""
  Write-Host "ERRORE: $text" -ForegroundColor Red
  Write-Host "Puoi rilanciare INSTALLA.bat dopo aver risolto: riprende da dove si era fermato."
  exit 1
}
function Run($exe, [string[]]$arguments, $what) {
  & $exe @arguments
  if ($LASTEXITCODE -ne 0) { Fail "$what non riuscito (codice $LASTEXITCODE)." }
}

Write-Host "Parla - installazione" -ForegroundColor White
Write-Host "Cartella: $root"

# ------------------------------------------------------------------ 0. server in uso
# Un server acceso tiene aperti i file delle librerie: Windows non li lascerebbe aggiornare.
$running = @(Get-CimInstance Win32_Process -Filter "Name like 'python%.exe'" -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -like "*run.py*" -and ($_.CommandLine -like "*$root*" -or $_.ExecutablePath -like "$root*") })
if ($running.Count -gt 0) {
  Step "Fermo il server di Parla in esecuzione"
  # /T chiude anche il processo figlio (in un .venv python.exe avvia l'interprete vero come figlio)
  foreach ($p in $running) { try { & taskkill /PID $p.ProcessId /T /F 2>$null | Out-Null } catch { } }
  Start-Sleep -Seconds 1
}
if (Get-Process chrome -ErrorAction SilentlyContinue) {
  Write-Host "Nota: Chrome e' aperto. Se l'installazione si ferma per 'file in uso', chiudi Chrome e rilancia." -ForegroundColor Yellow
}

# ------------------------------------------------------------------ 1. Python
Step "1/6  Cerco Python"
$py = $null
foreach ($v in @("3.12", "3.11", "3.10", "3.13")) {
  try {
    $out = & py "-$v" -c "import sys; print(sys.executable)" 2>$null
    if ($LASTEXITCODE -eq 0 -and $out) { $py = "$out".Trim(); break }
  } catch { }
}
if (-not $py) {
  try {
    $ver = & python -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
    if ($LASTEXITCODE -eq 0 -and @("3.10", "3.11", "3.12", "3.13") -contains "$ver".Trim()) {
      $py = "$(& python -c 'import sys; print(sys.executable)')".Trim()
    }
  } catch { }
}
if (-not $py) {
  Write-Host "Non ho trovato Python 3.10-3.13."
  $answer = Read-Host "Vuoi installare Python 3.12 ora con winget (pacchetto ufficiale python.org, solo per il tuo utente)? [S/n]"
  if ($answer -eq "" -or $answer -match "^[sSyY]") {
    & winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
    $py = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
    if (-not (Test-Path $py)) { Fail "installazione di Python non riuscita. Installalo da python.org (3.12) e rilancia." }
  } else {
    Fail "serve Python 3.10, 3.11, 3.12 o 3.13 (python.org)."
  }
}
Write-Host "Python: $py"

# ------------------------------------------------------------------ 2. ambiente
Step "2/6  Ambiente Python (.venv)"
$venvPy = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) {
  Run $py @("-m", "venv", ".venv") "Creazione dell'ambiente"
} else {
  Write-Host "Gia' presente."
}

# ------------------------------------------------------------------ 3. librerie
Step "3/6  Librerie (alcuni minuti la prima volta)"
Run $venvPy @("-m", "pip", "install", "--upgrade", "pip", "--quiet") "Aggiornamento di pip"
Run $venvPy @("-m", "pip", "install", "torch", "--index-url", "https://download.pytorch.org/whl/cpu") "Installazione di PyTorch"
Run $venvPy @("-m", "pip", "install", "-r", "requirements.txt") "Installazione delle librerie"
if ($Piper) {
  Write-Host "Voci Piper richieste: installo piper-tts (licenza GPL-3.0, vedi THIRD_PARTY_NOTICES.md)"
  Run $venvPy @("-m", "pip", "install", "-r", "requirements-piper.txt") "Installazione di Piper"
}

# ------------------------------------------------------------------ 4. modelli
Step "4/6  Modelli (circa 2 GB la prima volta)"
if ($SkipModels) {
  Write-Host "Saltato (-SkipModels)."
} else {
  $dl = @("scripts\download_models.py", "--tts", "pocket")
  if ($Piper) { $dl += @("piper", "--voices", "it_IT-paola-medium", "it_IT-riccardo-x_low") }
  Run $venvPy $dl "Download dei modelli"
}

# ------------------------------------------------------------------ 5. avvio automatico
Step "5/6  Avvio automatico del server con il browser"
& (Join-Path $root "install_windows.ps1")
if (-not $?) { Fail "Configurazione dell'avvio automatico non riuscita." }

# ------------------------------------------------------------------ 6. estensione
Step "6/6  Estensione del browser"
$extDir = Join-Path $root "extension"
try { Set-Clipboard -Value $extDir } catch { }
Write-Host "Se l'estensione non e' ancora installata (o va aggiornata):"
Write-Host "  1. si apre la pagina chrome://extensions: attiva 'Modalita' sviluppatore' in alto a destra"
Write-Host "  2. 'Carica estensione non pacchettizzata' e scegli questa cartella"
Write-Host "     (il percorso e' gia' copiato: incollalo con Ctrl+V nella barra della finestra):"
Write-Host "     $extDir" -ForegroundColor Yellow
Write-Host "  3. se era gia' installata, premi solo il pulsante di ricarica sulla sua scheda"
Write-Host "  4. chiudi e riapri il browser: il server partira' da solo"
try { Start-Process "chrome.exe" "chrome://extensions" } catch {
  Write-Host "(Apri tu chrome://extensions: non ho trovato chrome.exe)"
}

Write-Host ""
Write-Host "Installazione completata." -ForegroundColor Green
