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

# A Python rebuild cannot repair a missing system browser runtime.
function Test-WebViewRuntime {
 $client='Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'
 foreach ($root in @('HKCU:\Software','HKLM:\Software\WOW6432Node','HKLM:\Software')) {
  $entry=Get-ItemProperty -LiteralPath "$root\$client" -Name pv -ErrorAction SilentlyContinue
  if ($entry -and $entry.pv) {
   try { if ([version]$entry.pv -gt [version]'0.0.0.0') { return $true } } catch {}
  }
 }
 return $false
}
if ($Component -eq 'desktop' -and !(Test-WebViewRuntime)) {
 throw 'Install or repair Microsoft Edge WebView2 Evergreen Runtime and retry. The background worker can run independently.'
}

$folder = switch ($Component) {
 'voice' {'voice'}
 'kaggle' {'research'}
 default {'env'}
}
function Move-Aside([string]$Path) {
 Move-Item -LiteralPath $Path -Destination ($Path + '.old-' + [guid]::NewGuid())
}
$target="runtime/$folder"
try {
 $lockPath=Join-Path $PSScriptRoot 'runtime/python-setup.lock'
 $setupLock=[IO.File]::Open($lockPath,'OpenOrCreate','ReadWrite','None')
} catch {
 throw 'Private setup is already running or locked. Wait for the other installer or file scan to finish and retry.'
}
try {
$python="$target/Scripts/python.exe"
function Test-Ready {
 if (!(Test-Path -LiteralPath $python)) { return $false }
 try {
  & $python -I runtime_check.py $Component | Out-Host
  return ($LASTEXITCODE -eq 0)
 } catch { return $false }
}
# Restore the saved environment if power failed between folder moves.
$backup="$target.rollback"
if ((Test-Path -LiteralPath $backup) -and !(Test-Path -LiteralPath $target)) {
 Move-Item -LiteralPath $backup -Destination $target
}
# Validate even if a previous installer left a ready marker.
if (Test-Ready) {
 if (Test-Path -LiteralPath $backup) { Move-Aside $backup }
 if ($Component -in @('desktop','worker')) {
  New-Item runtime/env/ready092 -ItemType File -Force | Out-Null
 }
 exit 0
}
if (Test-Path -LiteralPath "$target/ready092") {
 Remove-Item -LiteralPath "$target/ready092" -Force
}
if (Test-Path runtime/uv.exe) {
 try { & .\runtime\uv.exe --version | Out-Null; $validUv = ($LASTEXITCODE -eq 0) } catch { $validUv = $false }
 if (!$validUv) { Move-Item runtime/uv.exe ("runtime/uv.old-" + [guid]::NewGuid()) }
}
if (!(Test-Path runtime/uv.exe)) {
 Write-Host 'Installing the private runtime...'
 $asset=(Get-Content -Raw assets.json | ConvertFrom-Json).uv
 try {
  Invoke-WebRequest -UseBasicParsing -Uri $asset[0] -OutFile runtime/uv.zip
 } catch {
  throw 'Private runtime download failed. Check connectivity and retry setup.'
 }
 if ((Get-FileHash runtime/uv.zip).Hash -ne $asset[1]) {throw 'Runtime checksum mismatch'}
 $stage="runtime/uv-stage-$([guid]::NewGuid())"
 try {
  Expand-Archive runtime/uv.zip $stage -Force
  Move-Item -LiteralPath "$stage/uv.exe" -Destination runtime/uv.exe
 } finally {
  if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
 }
 Remove-Item runtime/uv.zip
}

# Keep the last environment available until verification succeeds.
# Build at the final path because venv launchers can embed absolute paths.
try {
 if (Test-Path -LiteralPath $target) {
  if (Test-Path -LiteralPath $backup) {
   Move-Aside $target
  } else {
   Move-Item -LiteralPath $target -Destination $backup
  }
 }
} catch {
 throw "Cannot move $target. Close the app and worker, wait for file locks to clear, then retry."
}
try {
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
} catch {
 $reason=$_.Exception.Message
 if (Test-Path -LiteralPath $target) { Move-Aside $target }
 if (Test-Path -LiteralPath $backup) {
  Move-Item -LiteralPath $backup -Destination $target
 }
 throw "Repair failed for $Component. $reason. Check connectivity, disk space and file locks, then retry."
}
if (Test-Path -LiteralPath $backup) { Move-Aside $backup }
} finally {
 $setupLock.Dispose()
}
