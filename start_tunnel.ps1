# ChronoMate helper: start a Cloudflare quick tunnel for the Mini App and
# automatically write the generated HTTPS URL into .env.
#
# Run in PowerShell from the project root:
#   .\start_tunnel.ps1
#
# Keep the window OPEN. If you close it, just run it again — it handles the new URL.

param(
    [int]$Port = 8080
)

$ErrorActionPreference = "Stop"

$exe = "$env:USERPROFILE\Downloads\cloudflared.exe"
if (-not (Test-Path $exe)) {
    Write-Error "cloudflared.exe not found at $exe. Download it first (see README)."
    exit 1
}

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$envFile = Join-Path $root ".env"
if (-not (Test-Path $envFile)) {
    Write-Error ".env not found at $envFile"
    exit 1
}

Write-Host "Starting Cloudflare tunnel -> http://127.0.0.1:$Port" -ForegroundColor Cyan
Write-Host "(Make sure 'npm run serve:all' is running in another terminal.)" -ForegroundColor DarkGray

$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = $exe
# QUIC (UDP) quick tunnels fail in restricted networks; force HTTP/2 over TCP.
$psi.Arguments = "tunnel --url http://127.0.0.1:$Port --protocol http2"
$psi.RedirectStandardError = $true
$psi.RedirectStandardOutput = $true
$psi.UseShellExecute = $false
$psi.CreateNoWindow = $false

$proc = New-Object System.Diagnostics.Process
$proc.StartInfo = $psi
[void]$proc.Start()

# Drain stdout in the background so the pipe cannot fill up.
$null = $proc.StandardOutput.ReadToEndAsync()

# Read stderr until the quick-tunnel URL appears AND registration succeeds.
# (The "quick Tunnel has been created" banner can appear before registration.)
$url = $null
$registered = $false
while (-not $proc.HasExited -and -not ($url -and $registered)) {
    $line = $proc.StandardError.ReadLine()
    if ($null -eq $line) { break }
    if (-not $url -and $line -match '(https://[a-zA-Z0-9-]+\.trycloudflare\.com)') {
        $url = $Matches[1]
    }
    if ($line -match 'Registered tunnel connection') { $registered = $true }
}

if ($url -and $registered) {
    $content = Get-Content $envFile -Raw
    $content = $content -replace 'TELEGRAM_MINI_APP_URL=.*', "TELEGRAM_MINI_APP_URL=$url"
    $content = $content -replace 'CORS_ORIGINS=.*', "CORS_ORIGINS=$url,https://web.telegram.org"
    Set-Content -Path $envFile -Value $content -NoNewline

    Write-Host ""
    Write-Host "==============================================" -ForegroundColor Green
    Write-Host "  Mini App URL: $url" -ForegroundColor Green
    Write-Host "  .env updated." -ForegroundColor Green
    Write-Host "  Next: restart the bot so it uses this URL." -ForegroundColor Yellow
    Write-Host "==============================================" -ForegroundColor Green
    Write-Host ""
} else {
    Write-Host ""
    Write-Host "Tunnel did not register (Unauthorized: Tunnel not found / network)." -ForegroundColor Red
    Write-Host ".env NOT updated. Try again, or use 'npx localtunnel --port $Port'." -ForegroundColor Red
    Write-Host ""
}

# Keep the tunnel alive and stream the rest of the log.
while (-not $proc.HasExited) {
    $line = $proc.StandardError.ReadLine()
    if ($null -eq $line) { break }
    if ($line -match 'ERR|error=') { Write-Host $line -ForegroundColor Red }
}
