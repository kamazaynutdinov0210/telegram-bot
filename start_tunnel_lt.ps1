# ChronoMate fallback: public HTTPS tunnel via localtunnel (no Cloudflare account).
# Use when `.\start_tunnel.ps1` (Cloudflare quick tunnel) can't register.
#
#   .\start_tunnel_lt.ps1
# Keep the window OPEN. Restart the bot + API afterwards so they pick up the URL.

param(
    [int]$Port = 8080
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$envFile = Join-Path $root ".env"
if (-not (Test-Path $envFile)) {
    Write-Error ".env not found at $envFile"
    exit 1
}

Write-Host "Starting localtunnel -> http://127.0.0.1:$Port" -ForegroundColor Cyan
Write-Host "(Make sure 'npm run serve:all' is running on 127.0.0.1:$Port.)" -ForegroundColor DarkGray

$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = "npx.cmd"
$psi.Arguments = "--yes localtunnel --port $Port"
$psi.RedirectStandardError = $true
$psi.RedirectStandardOutput = $true
$psi.UseShellExecute = $false
$psi.CreateNoWindow = $true

$proc = New-Object System.Diagnostics.Process
$proc.StartInfo = $psi
[void]$proc.Start()

# drain stderr
$null = $proc.StandardError.ReadToEndAsync()

$url = $null
while (-not $proc.HasExited -and -not $url) {
    $line = $proc.StandardOutput.ReadLine()
    if ($null -eq $line) { break }
    if ($line -match '(https://[a-zA-Z0-9-]+\.loca\.lt)') {
        $url = $Matches[1]
    }
}

if ($url) {
    $content = Get-Content $envFile -Raw
    $content = $content -replace 'TELEGRAM_MINI_APP_URL=.*', "TELEGRAM_MINI_APP_URL=$url"
    $content = $content -replace 'CORS_ORIGINS=.*', "CORS_ORIGINS=$url,https://web.telegram.org"
    Set-Content -Path $envFile -Value $content -NoNewline

    Write-Host ""
    Write-Host "==============================================" -ForegroundColor Green
    Write-Host "  Mini App URL: $url" -ForegroundColor Green
    Write-Host "  .env updated." -ForegroundColor Green
    Write-Host "  Next: restart the bot + API so they use this URL." -ForegroundColor Yellow
    Write-Host "==============================================" -ForegroundColor Green
    Write-Host ""
}

# keep alive + stream output
while (-not $proc.HasExited) {
    $line = $proc.StandardOutput.ReadLine()
    if ($null -eq $line) { break }
    Write-Host $line
}
