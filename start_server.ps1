$ErrorActionPreference = "Stop"
$ProjectDir = $PSScriptRoot
if (-not $ProjectDir) { $ProjectDir = Get-Location }
Set-Location $ProjectDir

$Host.UI.RawUI.WindowTitle = "Auto-Proposal Server"

function Refresh-EnvPath {
    $env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [System.Environment]::GetEnvironmentVariable("Path", "User")
}

function Stop-AllServices {
    Write-Host "`n[*] Menghentikan Ngrok dan Ollama..." -ForegroundColor Yellow
    cmd /c "taskkill /F /T /IM ngrok.exe >nul 2>&1"
    cmd /c "taskkill /F /T /IM ollama.exe >nul 2>&1"
    cmd /c "taskkill /F /T /IM `"ollama app.exe`" >nul 2>&1"
    Write-Host "[+] Seluruh proses latar belakang berhasil dihentikan." -ForegroundColor Green
}

function Read-SecretInput([string]$PromptText) {
    $sec = Read-Host $PromptText -AsSecureString
    $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
    try {
        return [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr).Trim()
    } finally {
        [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    }
}

function Get-EnvMap([string]$Path) {
    $map = @{}
    if (Test-Path $Path) {
        Get-Content $Path | ForEach-Object {
            if ($_ -match "^\s*([A-Za-z0-9_]+)\s*=\s*(.*)$") {
                $k = $matches[1].Trim()
                $v = $matches[2].Trim().Trim('"').Trim("'")
                $map[$k] = $v
            }
        }
    }
    return $map
}

function Test-NeedsOnboarding([string]$EnvPath) {
    if (-not (Test-Path $EnvPath)) { return $true }
    $cfg = Get-EnvMap $EnvPath
    $requiredKeys = @(
        "SUPABASE_URL",
        "SUPABASE_SERVICE_ROLE_KEY",
        "SMTP_USERNAME",
        "SMTP_PASSWORD",
        "PUBLIC_BASE_URL"
    )
    foreach ($key in $requiredKeys) {
        if (-not $cfg.ContainsKey($key)) { return $true }
        $val = $cfg[$key]
        if ([string]::IsNullOrWhiteSpace($val) -or $val -match "^(your-|https://your-|example@)") {
            return $true
        }
    }
    return $false
}

function Start-OnboardingWizard([string]$EnvPath) {
    Clear-Host
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host "   AUTO-PROPOSAL - SETUP WIZARD KONFIGURASI PERTAMA KALI   " -ForegroundColor Cyan
    Write-Host "============================================================" -ForegroundColor Cyan
    Write-Host "Panduan ini akan menyiapkan file .env secara otomatis." -ForegroundColor Gray
    Write-Host "Input rahasia (API Key & App Password) disembunyikan saat diketik.`n" -ForegroundColor Gray

    # --- 1. Profil Pengirim & Keamanan Webhook ---
    Write-Host "[1/6] PROFIL PENGIRIM & KEAMANAN" -ForegroundColor Yellow
    $SenderName = ""
    while ([string]::IsNullOrWhiteSpace($SenderName)) {
        $SenderName = (Read-Host "  Nama Pengirim Email (cth: Ammar Idris - Web & AI Solutions)").Trim()
    }

    $WebhookSecret = (Read-Host "  Webhook Secret (tekan Enter untuk generate otomatis)").Trim()
    if ([string]::IsNullOrWhiteSpace($WebhookSecret)) {
        $bytes = New-Object byte[] 24
        [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
        $WebhookSecret = ([System.BitConverter]::ToString($bytes) -replace "-", "").ToLower()
        Write-Host "  [+] WEBHOOK_SECRET dibuat otomatis: $WebhookSecret" -ForegroundColor Green
    }

    # --- 2. Konfigurasi Supabase ---
    Write-Host "`n[2/6] KONEKSI SUPABASE" -ForegroundColor Yellow
    $SupabaseUrl = ""
    while ($SupabaseUrl -notmatch "^https://.+") {
        $SupabaseUrl = (Read-Host "  Supabase Project URL (https://xxxx.supabase.co)").Trim().TrimEnd("/")
        if ($SupabaseUrl -notmatch "^https://.+") {
            Write-Host "  [!] URL harus diawali dengan https://" -ForegroundColor Red
        }
    }

    $SupabaseKey = ""
    while ([string]::IsNullOrWhiteSpace($SupabaseKey)) {
        $SupabaseKey = Read-SecretInput "  Supabase Service Role Key (eyJ...)"
    }

    # --- 3. Konfigurasi Email SMTP (Gmail) ---
    Write-Host "`n[3/6] EMAIL PENGIRIM (GMAIL SMTP)" -ForegroundColor Yellow
    $SmtpUser = ""
    while ($SmtpUser -notmatch "^[^@\s]+@[^@\s]+\.[^@\s]+$") {
        $SmtpUser = (Read-Host "  Alamat Gmail Pengirim").Trim()
        if ($SmtpUser -notmatch "^[^@\s]+@[^@\s]+\.[^@\s]+$") {
            Write-Host "  [!] Format email tidak valid." -ForegroundColor Red
        }
    }

    $SmtpPass = ""
    while ([string]::IsNullOrWhiteSpace($SmtpPass)) {
        $SmtpPass = (Read-SecretInput "  Google App Password (16 karakter)") -replace "\s+", ""
    }

    # --- 4. Konfigurasi Ngrok Tunnel ---
    Write-Host "`n[4/6] NGROK TUNNEL & URL PUBLIK" -ForegroundColor Yellow
    $NgrokToken = (Read-Host "  Ngrok Authtoken (kosongkan jika sudah terpasang di PC ini)").Trim()
    if (-not [string]::IsNullOrWhiteSpace($NgrokToken)) {
        ngrok config add-authtoken $NgrokToken | Out-Null
        Write-Host "  [+] Ngrok authtoken berhasil disimpan." -ForegroundColor Green
    }

    $PublicUrl = ""
    while ($PublicUrl -notmatch "^https://.+") {
        $PublicUrl = (Read-Host "  Public Base URL / Static Domain Ngrok (cth: https://nama-domain.ngrok-free.dev)").Trim().TrimEnd("/")
        if ($PublicUrl -notmatch "^https://.+") {
            Write-Host "  [!] Masukkan URL lengkap diawali https://" -ForegroundColor Red
        }
    }

    # --- 5. Konfigurasi Telegram Bot (Opsional + Auto-Detect Chat ID) ---
    Write-Host "`n[5/6] NOTIFIKASI TELEGRAM BOT (OPSIONAL)" -ForegroundColor Yellow
    $TgToken = (Read-Host "  Telegram Bot Token dari @BotFather (tekan Enter untuk lewati)").Trim()
    $TgChatId = ""

    if (-not [string]::IsNullOrWhiteSpace($TgToken)) {
        Write-Host "  [*] Buka bot kamu di Telegram, klik Start, lalu kirim pesan 'halo'." -ForegroundColor Cyan
        Read-Host "  [*] Setelah mengirim pesan ke bot, tekan Enter di sini untuk deteksi Chat ID otomatis"

        try {
            $tgRes = Invoke-RestMethod -Uri "https://api.telegram.org/bot$TgToken/getUpdates" -Method Get -TimeoutSec 10
            if ($tgRes.ok -and $tgRes.result.Count -gt 0) {
                $lastUpdate = $tgRes.result[-1]
                if ($lastUpdate.message.chat.id) {
                    $TgChatId = [string]$lastUpdate.message.chat.id
                } elseif ($lastUpdate.callback_query.from.id) {
                    $TgChatId = [string]$lastUpdate.callback_query.from.id
                }
            }
        } catch {
            $TgChatId = ""
        }

        if (-not [string]::IsNullOrWhiteSpace($TgChatId)) {
            Write-Host "  [+] Chat ID berhasil terdeteksi otomatis: $TgChatId" -ForegroundColor Green
        } else {
            Write-Host "  [!] Chat ID belum terdeteksi otomatis." -ForegroundColor Yellow
            $TgChatId = (Read-Host "  Masukkan Telegram Chat ID secara manual (angka)").Trim()
        }
    }

    # --- 6. Model AI Lokal (Ollama) ---
    Write-Host "`n[6/6] MODEL AI LOKAL (OLLAMA)" -ForegroundColor Yellow
    $OllamaModel = (Read-Host "  Nama Model Ollama (tekan Enter untuk default: qwen2.5:1.5b)").Trim()
    if ([string]::IsNullOrWhiteSpace($OllamaModel)) {
        $OllamaModel = "qwen2.5:1.5b"
    }

    # Simpan ke file .env
    $EnvContent = @"
# === AUTO-PROPOSAL CONFIGURATION ===
SENDER_NAME="$SenderName"
WEBHOOK_SECRET="$WebhookSecret"
PUBLIC_BASE_URL="$PublicUrl"

# === SUPABASE ===
SUPABASE_URL="$SupabaseUrl"
SUPABASE_SERVICE_ROLE_KEY="$SupabaseKey"

# === EMAIL SMTP ===
SMTP_HOST="smtp.gmail.com"
SMTP_PORT=465
SMTP_USERNAME="$SmtpUser"
SMTP_PASSWORD="$SmtpPass"

# === NGROK & OLLAMA ===
NGROK_AUTHTOKEN="$NgrokToken"
OLLAMA_MODEL="$OllamaModel"

# === TELEGRAM BOT ===
TELEGRAM_BOT_TOKEN="$TgToken"
TELEGRAM_CHAT_ID="$TgChatId"
"@
    Set-Content -Path $EnvPath -Value $EnvContent -Encoding UTF8
    Write-Host "`n[+] File .env berhasil disimpan!" -ForegroundColor Green

    # --- Verifikasi Koneksi Instan ---
    Write-Host "`n[*] Menguji koneksi ke Supabase dan Telegram..." -ForegroundColor Cyan
    try {
        $headers = @{
            "apikey"        = $SupabaseKey
            "Authorization" = "Bearer $SupabaseKey"
        }
        Invoke-RestMethod -Uri "$SupabaseUrl/rest/v1/leads?select=id&limit=1" -Headers $headers -TimeoutSec 10 | Out-Null
        Write-Host "  [+] Koneksi Supabase REST API: OK" -ForegroundColor Green
    } catch {
        Write-Host "  [!] Peringatan: Koneksi ke tabel 'leads' Supabase gagal ($($_.Exception.Message)). Pastikan tabel 'leads' sudah dibuat." -ForegroundColor Yellow
    }

    if (-not [string]::IsNullOrWhiteSpace($TgToken) -and -not [string]::IsNullOrWhiteSpace($TgChatId)) {
        try {
            $testBody = @{
                chat_id    = $TgChatId
                text       = "Sistem Auto-Proposal berhasil terhubung dan siap digunakan!"
                parse_mode = "HTML"
            } | ConvertTo-Json
            Invoke-RestMethod -Uri "https://api.telegram.org/bot$TgToken/sendMessage" -Method Post -ContentType "application/json" -Body $testBody -TimeoutSec 10 | Out-Null
            Write-Host "  [+] Pesan tes Telegram berhasil dikirim!" -ForegroundColor Green
        } catch {
            Write-Host "  [!] Gagal mengirim pesan tes Telegram. Periksa kembali Bot Token dan Chat ID." -ForegroundColor Yellow
        }
    }

    # --- Panduan Konfigurasi Cloud Sekali Saja ---
    Write-Host "`n============================================================" -ForegroundColor DarkGray
    Write-Host "  CHECKLIST KONFIGURASI SUPABASE (LAKUKAN SEKALI SAJA)        " -ForegroundColor Cyan
    Write-Host "============================================================" -ForegroundColor DarkGray
    Write-Host "  1. Storage Bucket : Pastikan bucket bernama 'proposals' sudah dibuat."
    Write-Host "  2. Database Webhook (Tabel 'leads' -> Event INSERT):"
    Write-Host "     - URL    : $PublicUrl/webhook/new-lead" -ForegroundColor White
    Write-Host "     - Header : x-webhook-secret = $WebhookSecret" -ForegroundColor White
    Write-Host "============================================================`n" -ForegroundColor DarkGray
    Read-Host "Tekan Enter untuk mulai menjalankan server sekarang"
}

Write-Host "====================================================" -ForegroundColor DarkGray
Write-Host "  AUTO-PROPOSAL - ALL-IN-ONE BOOTSTRAP & LAUNCHER   " -ForegroundColor Cyan
Write-Host "====================================================" -ForegroundColor DarkGray

# 1. Cek & Instal Runtime Dasar (Python, Ollama, Ngrok) sebelum Wizard
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "[*] Python belum terinstal. Mengunduh dan memasang Python 3.11..." -ForegroundColor Yellow
    winget install -e --id Python.Python.3.11 --accept-package-agreements --accept-source-agreements
    Refresh-EnvPath
} else {
    Write-Host "[+] Python sudah terpasang." -ForegroundColor Green
}

if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "[*] Ollama belum terinstal. Mengunduh dan memasang Ollama..." -ForegroundColor Yellow
    winget install -e --id Ollama.Ollama --accept-package-agreements --accept-source-agreements
    Refresh-EnvPath
} else {
    Write-Host "[+] Ollama CLI sudah terpasang." -ForegroundColor Green
}

if (-not (Get-Command ngrok -ErrorAction SilentlyContinue)) {
    Write-Host "[*] ngrok belum terinstal. Mengunduh dan memasang ngrok..." -ForegroundColor Yellow
    winget install -e --id Ngrok.Ngrok --accept-package-agreements --accept-source-agreements
    Refresh-EnvPath
} else {
    Write-Host "[+] ngrok sudah terpasang." -ForegroundColor Green
}

# 2. Jalankan Setup Wizard jika .env belum ada atau belum lengkap
$EnvFile = "$ProjectDir\.env"
if (Test-NeedsOnboarding $EnvFile) {
    Start-OnboardingWizard $EnvFile
}

# Baca konfigurasi dari .env
$EnvCfg = Get-EnvMap $EnvFile
$OllamaModel = if ($EnvCfg["OLLAMA_MODEL"]) { $EnvCfg["OLLAMA_MODEL"] } else { "qwen2.5:1.5b" }
$PublicBaseUrl = $EnvCfg["PUBLIC_BASE_URL"]
$NgrokDomainArg = ""
if ($PublicBaseUrl -match "^https://([^/]+)") {
    $NgrokDomainArg = "--url=$($matches[1])"
}

# 3. Cek & Buat Virtual Environment (venv) + Instal Dependensi
$VenvPython = "$ProjectDir\venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "[*] Membuat virtual environment (venv)..." -ForegroundColor Yellow
    python -m venv "$ProjectDir\venv"
}

Write-Host "[*] Mengecek dependensi Python (requirements.txt)..." -ForegroundColor Cyan
$CheckCode = "import importlib.util, sys; pkgs=['fastapi','uvicorn','supabase','dotenv','pydantic','requests','fpdf','pytest']; missing=[p for p in pkgs if importlib.util.find_spec(p) is None]; sys.exit(1 if missing else 0)"
& $VenvPython -c $CheckCode
if ($LASTEXITCODE -ne 0) {
    Write-Host "[*] Menginstal paket Python dari requirements.txt..." -ForegroundColor Yellow
    & $VenvPython -m pip install --upgrade pip --quiet
    & $VenvPython -m pip install -r "$ProjectDir\requirements.txt"
} else {
    Write-Host "[+] Semua dependensi Python sudah lengkap (skip instalasi)." -ForegroundColor Green
}

# 4. Nyalakan Ollama Server secara headless
$ollamaReady = $false
try {
    $res = Invoke-WebRequest -Uri "http://127.0.0.1:11434" -TimeoutSec 2 -UseBasicParsing
    if ($res.StatusCode -eq 200) { $ollamaReady = $true }
} catch {
    $ollamaReady = $false
}

if (-not $ollamaReady) {
    Write-Host "[*] Menyalakan Ollama server di latar belakang..." -ForegroundColor Yellow
    $OllamaExe = (Get-Command ollama).Source
    Start-Process -FilePath "conhost.exe" -ArgumentList "--headless", "`"$OllamaExe`" serve" -WindowStyle Hidden
    for ($i = 0; $i -lt 15; $i++) {
        Start-Sleep -Seconds 1
        try {
            $check = Invoke-WebRequest -Uri "http://127.0.0.1:11434" -TimeoutSec 1 -UseBasicParsing
            if ($check.StatusCode -eq 200) { $ollamaReady = $true; break }
        } catch {}
    }
} else {
    Write-Host "[+] Ollama server sudah aktif." -ForegroundColor Green
}

# 5. Cek & Unduh Model AI jika belum tersedia
$InstalledModels = (ollama list | Out-String)
if ($InstalledModels -notmatch [regex]::Escape($OllamaModel)) {
    Write-Host "[*] Mengunduh model AI ($OllamaModel)..." -ForegroundColor Yellow
    ollama pull $OllamaModel
} else {
    Write-Host "[+] Model AI ($OllamaModel) sudah tersedia (skip download)." -ForegroundColor Green
}

# 6. Jalankan Ngrok (Minimized) sesuai domain dari .env
Write-Host "[*] Menyalakan Ngrok Tunnel (Minimized) dan FastAPI Server..." -ForegroundColor Cyan
$NgrokCmd = if ($NgrokDomainArg) {
    "ngrok http $NgrokDomainArg 8080"
} else {
    "ngrok http 8080"
}
Start-Process -FilePath "conhost.exe" -WindowStyle Minimized -ArgumentList "cmd.exe /c `"title Auto-Proposal Ngrok & $NgrokCmd & exit /b 0`""

# 7. Watchdog headless: memantau jendela Server; saat ditutup, otomatis kill Ngrok & Ollama
$WatchdogScript = "Wait-Process -Id $PID -ErrorAction SilentlyContinue; cmd /c 'taskkill /F /T /IM ngrok.exe >nul 2>&1 & taskkill /F /T /IM ollama.exe >nul 2>&1 & taskkill /F /T /IM `"ollama app.exe`" >nul 2>&1'"
Start-Process -FilePath "conhost.exe" -ArgumentList "--headless", "powershell -NoProfile -Command `"$WatchdogScript`"" -WindowStyle Hidden

Write-Host "[+] Sistem aktif! Menutup jendela ini (Ctrl+C atau tombol X) akan otomatis menutup Ngrok dan Ollama." -ForegroundColor Green
Write-Host "----------------------------------------------------" -ForegroundColor DarkGray

try {
    & $VenvPython -m uvicorn server:app --host 0.0.0.0 --port 8080
} finally {
    Stop-AllServices
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[!] Server berhenti dengan error (Exit Code: $LASTEXITCODE)." -ForegroundColor Red
        pause
    }
    exit 0
}