# Supervised laptop trials. Never launches an external agent or signs an action.
param(
    [Parameter(Mandatory=$true)][ValidateSet('Init','Status','Run','Finish','Export')][string]$Action,
    [Parameter(Mandatory=$true)][string]$Directory,
    [string]$Cloud,
    [string]$Conditions,
    [string]$Weights,
    [string]$Evidence
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root 'runtime/env/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) { throw 'Install the worker runtime first.' }
$Directory = [IO.Path]::GetFullPath($Directory)
foreach ($name in @('Conditions','Weights','Evidence')) {
    $v = Get-Variable -Name $name -ValueOnly
    if ($v) { Set-Variable -Name $name -Value ([IO.Path]::GetFullPath($v)) }
}
$arguments = @('-m','node.head_to_head',$Action.ToLowerInvariant(),$Directory)
if ($Action -eq 'Init' -and (-not $Cloud -or -not $Conditions)) { throw 'Init requires -Cloud and a reviewed -Conditions file.' }
if ($Cloud) { $arguments += @('--cloud',$Cloud) }
if ($Conditions) { $arguments += @('--conditions',$Conditions) }
if ($Weights) { $arguments += @('--weights',$Weights) }
if ($Evidence) { $arguments += @('--evidence',$Evidence) }
Push-Location $Root
try {
    & $Python @arguments
    $code = $LASTEXITCODE
} finally { Pop-Location }
exit $code
