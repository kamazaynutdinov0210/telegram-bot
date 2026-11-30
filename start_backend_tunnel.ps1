# ChronoMate helper: tunnel the FastAPI backend on port 8000, then rebuild
# the Mini App with VITE_API_URL pointing at that public HTTPS URL.
#
# Run from the project root:  .\start_backend_tunnel.ps1
# Keep this window OPEN. Make sure the API (uvicorn) is running on :8000 first.

$ErrorActionPreference = "Stop"

$exe = "$env:USERPROFILE\Downloads\cloudflared.exe"
if (-not (Test-Path $exe)) {
    Write-Error "cloudflared.exe not found at $exe"
    exit 1
}

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$frontend = Join-Path $root "frontend"

Write-Host "Starting backend tunnel -> http://127.0.0.1:8000" -ForegroundColor Cyan
Write-Host "(Make sure uvicorn is running on port 8000.)" -ForegroundColor DarkGray

$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = $exe
$psi.Arguments = "tunnel --url http://127.0.0.1:8000"
$psi.RedirectStandardError = $true
$psi.RedirectStandardOutput = $true
$psi.UseShellExecute = $false
$psi.CreateNoWindow = $false

$proc = New-Object System.Diagnostics.Process
$proc.StartInfo = $psi
[void]$proc.Start()
$null = $proc.StandardOutput.ReadToEndAsync()

$url = $null
while (-not $proc.HasExited -and -not $url) {
    $line = $proc.StandardError.ReadLine()
    if ($null -eq $line) { break }
    if ($line -match '(https://[a-zA-Z0-9-]+\.trycloudflare\.com)') {
        $url = $Matches[1]
    }
}

if ($url) {
    Write-Host ""
    Write-Host "Backend API URL: $url" -ForegroundColor Green
    Write-Host "Rebuilding Mini App with this API URL..." -ForegroundColor Yellow

    $env:VITE_API_URL = $url
    Push-Location $frontend
    npm run build
    Pop-Location

    Set-Content -Path (Join-Path $root "backend_url.txt") -Value $url -NoNewline
    Write-Host ""
    Write-Host "==============================================" -ForegroundColor Green
    Write-Host "  Done. Now CLOSE and REOPEN the Mini App in" -ForegroundColor Green
    Write-Host "  Telegram (send /app again) to load the new build." -ForegroundColor Green
    Write-Host "==============================================" -ForegroundColor Green
    Write-Host ""
}

while (-not $proc.HasExited) {
    $line = $proc.StandardError.ReadLine()
    if ($null -eq $line) { break }
    if ($line -match 'ERR|error=') { Write-Host $line -ForegroundColor Red }
}
