# Optional Cloudflare Tunnel for the authenticated remote UI (0.9.8).
# Jero supplies hostname + token ON THE LAPTOP. Token via environment
# only, never argv/repo:
#   $env:CF_TUNNEL_TOKEN = "..."   (from Cloudflare dashboard)
#   .\tunnel.ps1 -Hostname mya.example.ca
# The worker still requires pairing-code auth; tunnel URL is never
# public unauthenticated. ceti-node signed jobs need no tunnel.
param([Parameter(Mandatory=$true)][string]$Hostname, [int]$Port = 8765)
$ErrorActionPreference = "Stop"
if (-not $env:CF_TUNNEL_TOKEN) { throw "Set CF_TUNNEL_TOKEN in the environment first (never commit it)." }
if (-not (Get-Command cloudflared -ErrorAction SilentlyContinue)) {
  throw "cloudflared not found. Install it, then re-run."
}
Write-Host "Tunnel: https://$Hostname -> http://127.0.0.1:$Port (pairing auth required)"
cloudflared tunnel --no-autoupdate run --token $env:CF_TUNNEL_TOKEN --url "http://127.0.0.1:$Port"
