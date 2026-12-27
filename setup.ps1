$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$ProgressPreference='SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12
New-Item runtime -ItemType Directory -Force | Out-Null
if (!(Test-Path runtime/uv.exe)) {
 Write-Host 'Installing the private runtime...'
 $asset=(Get-Content -Raw assets.json | ConvertFrom-Json).uv
 Invoke-WebRequest -UseBasicParsing -Uri $asset[0] -OutFile runtime/uv.zip
 if ((Get-FileHash runtime/uv.zip).Hash -ne $asset[1]) {throw 'Runtime checksum mismatch'}
 Expand-Archive runtime/uv.zip runtime -Force
 Remove-Item runtime/uv.zip
}
if (!(Test-Path runtime/env/Scripts/python.exe)) {
 & .\runtime\uv.exe venv --python 3.12 --managed-python runtime/env
 if ($LASTEXITCODE) {throw 'Python installation failed'}
}
& .\runtime\uv.exe pip install --python runtime/env/Scripts/python.exe -r requirements.txt
if ($LASTEXITCODE) {throw 'Desktop installation failed'}
# WhatsApp linked-device bridge (0.5.1): private Node + pinned deps,
# everything under runtime/ and bridge/whatsapp/node_modules — no
# global installs, nothing on PATH.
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
New-Item runtime/env/ready03 -ItemType File -Force | Out-Null
New-Item runtime/env/ready051 -ItemType File -Force | Out-Null
New-Item runtime/env/ready091 -ItemType File -Force | Out-Null
