$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$ProgressPreference='SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12
# Core setup only (0.9.2, Astra #8): local chat/desktop/worker must
# start without WhatsApp, Node, Git, or messaging access. WhatsApp
# bridge deps are optional and install separately via
# setup-whatsapp.ps1 when Jero pairs.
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
# Verify the runtime actually imports before marking ready (Astra
# #13): a stale marker must not hide a broken install.
& .\runtime\env\Scripts\python.exe -c "import cryptography, segno, webview; print('core runtime OK')"
if ($LASTEXITCODE) {throw 'Core runtime verification failed; delete runtime/env and retry'}
New-Item runtime/env/ready092 -ItemType File -Force | Out-Null
