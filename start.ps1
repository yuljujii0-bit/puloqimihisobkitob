# Pul oqimi nazorati: bitta buyruq bilan ishga tushirish (Windows).
# 1) eski bot/tunnelni to'xtatadi  2) cloudflared tunnelini ochadi
# 3) yangi manzilni .env dagi WEBAPP_URL ga yozadi  4) botni ishga tushiradi.
$ErrorActionPreference = "Continue"
Set-Location -Path $PSScriptRoot
$envFile = Join-Path $PSScriptRoot ".env"
$utf8 = New-Object System.Text.UTF8Encoding($false)

function Say($text, $color = "Cyan") { Write-Host $text -ForegroundColor $color }

# --- Python ---
$python = "python"
if (Test-Path ".venv\Scripts\python.exe") { $python = (Resolve-Path ".venv\Scripts\python.exe").Path }
& $python --version *> $null
if ($LASTEXITCODE -ne 0) { Say "Python topilmadi. python.org dan Python 3.11+ o'rnating." Red; exit 1 }

# --- .env ---
if (-not (Test-Path $envFile)) {
    Copy-Item ".env.example" $envFile
    Say ".env yaratildi. Ichiga BOT_TOKEN=... yozib saqlang, keyin start.bat ni qayta ishga tushiring." Yellow
    notepad $envFile
    exit 1
}
$lines = [System.Collections.Generic.List[string]]([System.IO.File]::ReadAllLines($envFile, $utf8))
$tokenLine = $lines | Where-Object { $_ -match '^\s*BOT_TOKEN\s*=\s*\S+' -and $_ -notmatch 'sizning|your' }
if (-not $tokenLine) { Say ".env da BOT_TOKEN yozilmagan. Tokenni yozib saqlang va qayta ishga tushiring." Red; notepad $envFile; exit 1 }
$port = 8080
foreach ($l in $lines) { if ($l -match '^\s*WEBAPP_PORT\s*=\s*(\d+)') { $port = [int]$Matches[1] } }

# --- Kutubxonalar (yetishmasa o'rnatadi) ---
& $python -c "import aiogram, aiohttp, openpyxl, reportlab, tzdata, psycopg" *> $null
if ($LASTEXITCODE -ne 0) {
    Say "Kutubxonalar o'rnatilmoqda..."
    & $python -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { Say "pip install xato berdi." Red; exit 1 }
}

# --- ADMIN_ID (botdan foydalanadigan Telegram ID) ---
$adminLine = $lines | Where-Object { $_ -match '^\s*ADMIN_ID\s*=\s*\d+' }
if (-not $adminLine) { Say "ADMIN_ID yozilmagan. Bot ishga tushgach, Telegram'da botga /start yozing: u ID ingizni ko'rsatadi. Uni .env ga ADMIN_ID=... deb yozib, start.bat ni qayta ishga tushiring." Yellow }

# --- Eski bot va tunnelni to'xtatish ---
Get-Process cloudflared -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
$busy = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
foreach ($c in $busy) { Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 1

# --- cloudflared ---
if (-not (Test-Path "cloudflared.exe")) {
    Say "cloudflared yuklab olinmoqda (bir marta)..."
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest -Uri "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe" -OutFile "cloudflared.exe"
}
$log = Join-Path $PSScriptRoot "cloudflared.log"
$outLog = Join-Path $PSScriptRoot "cloudflared.out.log"
Remove-Item $log, $outLog -ErrorAction SilentlyContinue
Say "Tunnel ochilmoqda..."
$tunnel = Start-Process -FilePath ".\cloudflared.exe" -ArgumentList "tunnel", "--url", "http://localhost:$port" `
    -RedirectStandardError $log -RedirectStandardOutput $outLog -NoNewWindow -PassThru

$url = $null
for ($i = 0; $i -lt 60 -and -not $url; $i++) {
    Start-Sleep -Seconds 1
    if ($tunnel.HasExited) { break }
    if (Test-Path $log) {
        $m = Select-String -Path $log -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($m) { $url = $m.Matches[0].Value }
    }
}
if (-not $url) {
    Say "Tunnel manzili olinmadi. Internetni tekshiring. Bot ilovasiz ishga tushadi." Yellow
} else {
    $found = $false
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match '^\s*WEBAPP_URL\s*=') { $lines[$i] = "WEBAPP_URL=$url"; $found = $true }
    }
    if (-not $found) { $lines.Add("WEBAPP_URL=$url") }
    [System.IO.File]::WriteAllLines($envFile, $lines, $utf8)
    Say "Ilova manzili: $url (.env ga yozildi)" Green
}

# --- Bot ---
Say "Bot ishga tushdi. To'xtatish uchun shu oynada Ctrl+C bosing yoki oynani yoping." Green
try {
    & $python -m bot.main
} finally {
    if ($tunnel -and -not $tunnel.HasExited) { Stop-Process -Id $tunnel.Id -Force -ErrorAction SilentlyContinue }
}
