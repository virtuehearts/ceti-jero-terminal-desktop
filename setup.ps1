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
& .\runtime\uv.exe pip install --python runtime/env/Scripts/python.exe pywebview==6.2.1 cryptography==46.0.5
if ($LASTEXITCODE) {throw 'Desktop installation failed'}
New-Item runtime/env/ready03 -ItemType File -Force | Out-Null
