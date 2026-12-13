# Parla: fa avviare il server automaticamente da Chrome / Edge / Brave.
# Esegui una volta, dalla cartella parla:
#   powershell -ExecutionPolicy Bypass -File install_windows.ps1
# Per annullare:
#   powershell -ExecutionPolicy Bypass -File install_windows.ps1 -Uninstall
param([switch]$Uninstall)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$hostName = "com.parla.server"
$keys = @(
  "HKCU:\Software\Google\Chrome\NativeMessagingHosts\$hostName",
  "HKCU:\Software\Microsoft\Edge\NativeMessagingHosts\$hostName",
  "HKCU:\Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\$hostName"
)

# nome usato fino alla versione 2.x: lo rimuoviamo
foreach ($old in @("HKCU:\Software\Google\Chrome\NativeMessagingHosts\com.lumovoice.server",
                   "HKCU:\Software\Microsoft\Edge\NativeMessagingHosts\com.lumovoice.server",
                   "HKCU:\Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\com.lumovoice.server")) {
  if (Test-Path $old) { Remove-Item $old -Force }
}

if ($Uninstall) {
  foreach ($k in $keys) { if (Test-Path $k) { Remove-Item $k -Force } }
  Write-Host "Avvio automatico rimosso. Da ora avvia il server con: python run.py"
  exit 0
}

$bat = Join-Path $root "native\parla-host.bat"
$manifestPath = Join-Path $root "native\$hostName.json"
# extension-id.txt: un ID per riga (versione caricata a mano + eventuale versione del Chrome Web Store)
$extIds = @(Get-Content (Join-Path $root "extension\extension-id.txt") | ForEach-Object { $_.Trim() } | Where-Object { $_ -and -not $_.StartsWith("#") })
$extId = $extIds[0]

$manifest = [ordered]@{
  name            = $hostName
  description     = "Parla - server vocale locale"
  path            = $bat
  type            = "stdio"
  allowed_origins = @($extIds | ForEach-Object { "chrome-extension://$_/" })
} | ConvertTo-Json
# UTF-8 senza BOM: Chrome non accetta il BOM nel file JSON
[IO.File]::WriteAllText($manifestPath, $manifest, (New-Object Text.UTF8Encoding $false))

foreach ($k in $keys) {
  New-Item -Path $k -Force -Value $manifestPath | Out-Null
}

Write-Host ""
Write-Host "Fatto. Il server partira' da solo all'apertura di Chrome (o Edge/Brave)."
Write-Host "1. In chrome://extensions premi il pulsante di ricarica su Parla"
Write-Host "   (l'estensione deve avere ID $extId)."
Write-Host "2. Chiudi eventuali finestre con 'python run.py' aperte e riavvia Chrome."
Write-Host "I messaggi del server sono in: $root\logs\parla.log"
