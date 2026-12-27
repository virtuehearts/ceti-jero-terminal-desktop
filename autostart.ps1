# CETI Jero Terminal autostart (0.9.7) — OFF by default.
# Jero enables explicitly:  .\autostart.ps1 -Enable
# Disable:                  .\autostart.ps1 -Disable
# Registers a per-user Task Scheduler job that starts the background
# worker at logon, with bounded restart-on-crash (3 tries, 5 min apart).
param([switch]$Enable, [switch]$Disable, [switch]$Status)
$ErrorActionPreference = "Stop"
$TaskName = "CETI-Jero-Terminal-Worker"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Worker = Join-Path $Root "Background worker.cmd"

if ($Status) {
  $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  if ($t) { Write-Host "Autostart: enabled ($($t.State))" }
  else { Write-Host "Autostart: off (default). Enable with .\autostart.ps1 -Enable" }
  exit 0
}
if ($Disable) {
  Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
  Write-Host "Autostart disabled."
  exit 0
}
if (-not $Enable) {
  Write-Host "Autostart is off by default. Use -Enable, -Disable, or -Status."
  exit 0
}
$action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$Worker`"" -WorkingDirectory $Root
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 5) `
  -ExecutionTimeLimit (New-TimeSpan -Hours 0) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Write-Host "Autostart enabled: worker starts at logon, restarts up to 3x on crash."
