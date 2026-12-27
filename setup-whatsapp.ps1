$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$ProgressPreference='SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12
# Optional WhatsApp linked-device bridge setup (0.9.2, Astra #8).
# Run only when pairing WhatsApp. Failure here never blocks local
# chat, desktop, or worker startup.
New-Item runtime -ItemType Directory -Force | Out-Null
if (!(Test-Path runtime/node/node.exe)) {
 Write-Host 'Installing private Node for the WhatsApp bridge...'
 $asset=(Get-Content -Raw assets.json | ConvertFrom-Json).node
 Invoke-WebRequest -UseBasicParsing -Uri $asset[0] -OutFile runtime/node.zip
 if ((Get-FileHash runtime/node.zip).Hash -ne $asset[1]) {throw 'Node checksum mismatch'}
 Expand-Archive runtime/node.zip runtime/node-tmp -Force
 Move-Item runtime/node-tmp/node-v22.14.0-win-x64 runtime/node
 Remove-Item runtime/node-tmp -Recurse -Force
 Remove-Item runtime/node.zip
}
if (!(Test-Path bridge/whatsapp/node_modules/@whiskeysockets/baileys)) {
 Write-Host 'Installing WhatsApp bridge dependencies (pinned)...'
 Push-Location bridge/whatsapp
 try {
  & ..\..\runtime\node\npm.cmd ci --ignore-scripts --no-audit --no-fund
  if ($LASTEXITCODE) {throw 'WhatsApp bridge installation failed'}
 } finally { Pop-Location }
}
if (!(Test-Path bridge/whatsapp/node_modules/@whiskeysockets/baileys)) {
 throw 'WhatsApp bridge verification failed'
}
New-Item runtime/whatsapp-ready -ItemType File -Force | Out-Null
Write-Host 'WhatsApp bridge ready. Pair from Connections in the app.'
