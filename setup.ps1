param([ValidateSet('desktop','worker','voice','kaggle','whatsapp')][string]$Component='desktop')
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$ProgressPreference='SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12
New-Item runtime -ItemType Directory -Force | Out-Null
# Component setup (Astra PR #14, folded into 0.9.2): desktop/worker
# core needs no WhatsApp, Node, Git, or messaging access. WhatsApp
# bridge deps install only for -Component whatsapp (Install
# WhatsApp.cmd), so a messaging failure cannot block local chat.
if ($Component -eq 'whatsapp') {
function Test-Node {
 if (!(Test-Path runtime/node/node.exe) -or !(Test-Path runtime/node/npm.cmd)) { return $false }
 try { return ((& .\runtime\node\node.exe --version) -eq 'v22.14.0') } catch { return $false }
}
if (!(Test-Node)) {
 Write-Host 'Installing private Node for the WhatsApp bridge...'
 $asset=(Get-Content -Raw assets.json | ConvertFrom-Json).node
 Invoke-WebRequest -UseBasicParsing -Uri $asset[0] -OutFile runtime/node.zip
 if ((Get-FileHash runtime/node.zip).Hash -ne $asset[1]) {throw 'Node checksum mismatch'}
 Expand-Archive runtime/node.zip runtime/node-tmp -Force
 if (Test-Path runtime/node) { Move-Item runtime/node ("runtime/node.old-" + [guid]::NewGuid()) }
 Move-Item runtime/node-tmp/node-v22.14.0-win-x64 runtime/node
 Remove-Item runtime/node-tmp -Recurse -Force
 Remove-Item runtime/node.zip
}
if (!(Test-Node)) {throw 'Node did not start'}
$env:PATH="$PSScriptRoot\runtime\node;$env:PATH"
Push-Location bridge/whatsapp
try {
 & ..\..\runtime\node\npm.cmd ci --ignore-scripts --no-audit --no-fund
 if ($LASTEXITCODE) { throw 'Messaging install failed. Check Git transport and network access.' }
 & ..\..\runtime\node\node.exe --input-type=module -e "import '@whiskeysockets/baileys'"
 if ($LASTEXITCODE) { throw 'Messaging import failed' }
} finally { Pop-Location }
exit 0
}

$folder = switch ($Component) {
 'voice' {'voice'}
 'kaggle' {'research'}
 default {'env'}
}
$target="runtime/$folder"
$python="$target/Scripts/python.exe"
function Test-Ready {
 if (!(Test-Path -LiteralPath $python)) { return $false }
 try {
  & $python -I runtime_check.py $Component
  return ($LASTEXITCODE -eq 0)
 } catch { return $false }
}
# Validate even if a previous installer left a ready marker.
if (Test-Ready) {
 if ($Component -in @('desktop','worker')) {
  New-Item runtime/env/ready092 -ItemType File -Force | Out-Null
 }
 exit 0
}
if (Test-Path runtime/uv.exe) {
 try { & .\runtime\uv.exe --version | Out-Null; $validUv = ($LASTEXITCODE -eq 0) } catch { $validUv = $false }
 if (!$validUv) { Move-Item runtime/uv.exe ("runtime/uv.old-" + [guid]::NewGuid()) }
}
if (!(Test-Path runtime/uv.exe)) {
 Write-Host 'Installing the private runtime...'
 $asset=(Get-Content -Raw assets.json | ConvertFrom-Json).uv
 Invoke-WebRequest -UseBasicParsing -Uri $asset[0] -OutFile runtime/uv.zip
 if ((Get-FileHash runtime/uv.zip).Hash -ne $asset[1]) {throw 'Runtime checksum mismatch'}
 Expand-Archive runtime/uv.zip runtime -Force
 Remove-Item runtime/uv.zip
}

# Preserve broken environments for inspection. Never touch application state.
if (Test-Path $target) {
 Move-Item -LiteralPath $target -Destination ($target + '.old-' + [guid]::NewGuid())
}
& .\runtime\uv.exe venv --python 3.12 --managed-python $target
if ($LASTEXITCODE) {throw 'Python installation failed'}
function Install-Packages([string[]]$Packages) {
 & .\runtime\uv.exe pip install --python $python @Packages
 if ($LASTEXITCODE) {throw "Install failed for $Component"}
}
switch ($Component) {
 'voice' {
  Install-Packages -Packages @('torch==2.16.0+cpu','--index-url','https://download.pytorch.org/whl/cpu')
  Install-Packages -Packages @('pocket-tts==4.0.1','numpy==2.5.5')
 }
 'kaggle' { Install-Packages -Packages @('kaggle==2.2.6') }
 default { Install-Packages -Packages @('-r','requirements.txt') }
}
if (!(Test-Ready)) { throw "Verification failed for $Component" }
if ($Component -in @('desktop','worker')) {
 New-Item runtime/env/ready092 -ItemType File -Force | Out-Null
}
