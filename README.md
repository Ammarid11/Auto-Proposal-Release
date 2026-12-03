# Auto-Proposal: Automated Client Intake & Dynamic Proposal Generator

Sistem otomasi *pre-sales* dan pembuatan proposal proyek berbasis **Hybrid AI Architecture**. Sistem ini menangkap data kebutuhan calon klien dari formulir web, menghitung estimasi biaya dan durasi pengerjaan secara deterministik, menyusun narasi *Scope of Work* (SoW) menggunakan LLM lokal (**Ollama**), mencetak dokumen penawaran berformat PDF, mengarsipkannya ke *cloud storage*, mengirimkannya ke email klien lengkap dengan **tombol persetujuan 1-klik** serta pengingat otomatis pada **H+3**, dan mengirimkan notifikasi *real-time* beserta kontrol *pipeline* melalui **Telegram Bot**.

---

## Masalah yang Diselesaikan (*Problem Solving*)

1. **Memangkas *Response Time* (*Speed-to-Lead*):** Mengubah proses penyusunan proposal dari hitungan jam/hari menjadi kurang dari 1 menit secara otomatis 24/7.
2. **Menghilangkan Halusinasi Harga (*Hybrid Architecture*):** Memisahkan kalkulasi finansial ke dalam mesin aturan Python murni (`engine/calculator.py`) agar 100% presisi, sementara LLM lokal fokus menyusun narasi teknis (*Scope of Work*).
3. **Mempercepat Konversi & Mencegah *Lost Leads*:** Menyediakan tombol **Setujui Penawaran Ini** langsung di dalam email klien (`GET /approve/{id}`), melacak status (`GENERATED` -> `SENT` -> `FOLLOWED_UP` / `APPROVED`), serta menjalankan *worker* pengingat otomatis pada **H+3**.
4. **Kontrol Mobile *Real-Time* via Telegram:** Memantau statistik *pipeline*, melihat penawaran tertunda, menerima notifikasi saat klien menyetujui proposal, serta mengirim ulang email langsung dari Telegram.
5. **One-Click Onboarding & Launcher (`start.bat`):** Dilengkapi *Setup Wizard* interaktif saat pertama kali dijalankan dan pengawas proses otomatis (*watchdog*) yang mematikan seluruh layanan latar belakang saat jendela server ditutup.

---

## Arsitektur & Alur Data

```text
[Client Web Form] ──(INSERT)──► [Supabase PostgreSQL: leads] ◄──(SELECT)── [Dashboard UI]
                                        │                                         ▲
                          (Database Webhook + Secret Header)                      │
                                        │                                    (SELECT)
                                        ▼                                         │
                             [Ngrok Static Tunnel (HTTPS)] ◄──(GET /approve/{id})─┼── [Client Email]
                                        │                                         │        ▲
                                        ▼                                         │        │
                        [FastAPI Server: server.py] ─────────(UPDATE APPROVED)────┘        │
                         ├── 1. Idempotency Check (Anti-Dobel)                             │
                         ├── 2. engine/calculator.py (Hitung Biaya & Hari)                 │
                         ├── 3. generator/ai_writer.py (Ollama Local LLM)                  │
                         ├── 4. generator/doc_builder.py (Cetak .md & .pdf ISO 8601)       │
                         ├── 5. Supabase Storage & DB (proposals)                          │
                         ├── 6. generator/mailer.py (Kirim Email HTML + PDF) ──────────────┤
                         └── 7. telegram_bot.py (Notifikasi & Kontrol /stats, /pending) ◄──┴── [Admin Telegram]

[Windows Task Scheduler] ──(Harian 09:00)──► [followup_worker.py] ──► [Email Pengingat H+3]
```

---

## Tech Stack

* **Backend & API:** Python 3.11+, FastAPI, Uvicorn, Pydantic
* **Database & Storage:** Supabase (PostgreSQL, Row Level Security, Database Webhooks, Private Storage Signed URLs)
* **Local AI Inference:** Ollama (`qwen2.5:1.5b`)
* **Document Generation:** `fpdf2` (PDF) & Markdown (penomoran dokumen `PROP/YYYY/MM/REF` & tanggal ISO 8601)
* **Email Delivery:** Python `smtplib` (Multipart HTML + Plain-Text fallback via Gmail SMTP SSL)
* **Notification & Control:** Telegram Bot API (Webhook, Inline Buttons dengan Cooldown 30 detik, `/stats`, `/pending`)
* **Frontend:** HTML5, Tailwind CSS, Supabase JS SDK v2 (`index.html` & `dashboard.html`)
* **Tunneling & Automation:** Ngrok Static Domain, Windows PowerShell Bootstrapper (`start.bat`), Windows Task Scheduler

---

## Struktur Direktori

```text
auto-proposal/
├── config/
│   └── pricing_rules.json      # Aturan harga paket dasar, add-ons, & faktor urgensi
├── engine/
│   └── calculator.py           # Kalkulator harga deterministik & skema DP 50:50
├── frontend/
│   ├── index.html              # Halaman formulir client intake + tombol isi data demo
│   └── dashboard.html          # Dashboard monitoring KPI, filter status, & pratinjau PDF
├── generator/
│   ├── ai_writer.py            # Integrasi Ollama API + sanitizer & graceful fallback
│   ├── doc_builder.py          # Generator dokumen Markdown & PDF (fpdf2)
│   └── mailer.py               # Pengirim email HTML (tombol Approve), lampiran PDF, & follow-up
├── output/                     # Arsip lokal hasil generate (.md & .pdf, di-ignore Git)
├── .env                        # Konfigurasi rahasia hasil Onboarding Wizard (di-ignore Git)
├── .env.example                # Template variabel environment
├── followup_worker.py          # Skrip pengecekan jatuh tempo follow-up H+3
├── main.py                     # Skrip uji coba pipeline lokal satu kali jalan
├── requirements.txt            # Daftar dependensi Python
├── server.py                   # FastAPI Webhook orchestrator, /approve, & /telegram/webhook
├── start.bat                   # Launcher utama All-in-One (klik ganda untuk menjalankan)
├── start_server.ps1            # Bootstrapper, Onboarding Wizard, & Watchdog proses
├── telegram_bot.py             # Modul notifikasi & perintah Telegram Bot
└── README.md                   # Dokumentasi proyek
```

---

## Panduan Persiapan Kredensial (Dari Nol)

Siapkan akun dan kredensial berikut sebelum menjalankan `start.bat` untuk pertama kali:

### 1. Pembuatan Project & Database Supabase
1. Buka [supabase.com](https://supabase.com/), login, lalu klik **New Project** dan simpan *Database Password* kamu.
2. Masuk ke menu **Project Settings** -> **API**, lalu salin:
   * **Project URL** (`SUPABASE_URL`, format: `https://xxxx.supabase.co`)
   * **`service_role` secret key** (`SUPABASE_SERVICE_ROLE_KEY`, diawali `eyJ...`)
   * **`anon` public key** (untuk dipasang di `frontend/index.html` dan `frontend/dashboard.html`)
3. Buka menu **SQL Editor** -> **New Query**, lalu jalankan perintah SQL berikut untuk membuat tabel dan aturan akses (*Row Level Security*):
   ```sql
   -- 1. Tabel Leads
   CREATE TABLE IF NOT EXISTS public.leads (
       id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
       created_at TIMESTAMPTZ DEFAULT now(),
       client_name TEXT NOT NULL,
       client_email TEXT NOT NULL,
       company_name TEXT,
       project_title TEXT NOT NULL,
       package_type TEXT NOT NULL,
       extra_pages INT DEFAULT 0,
       addons JSONB DEFAULT '[]'::jsonb,
       urgency TEXT DEFAULT 'normal',
       notes TEXT
   );

   -- 2. Tabel Proposals
   CREATE TABLE IF NOT EXISTS public.proposals (
       id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
       created_at TIMESTAMPTZ DEFAULT now(),
       lead_id UUID REFERENCES public.leads(id) ON DELETE CASCADE,
       total_price NUMERIC NOT NULL,
       estimated_days INT NOT NULL,
       pdf_url TEXT,
       status TEXT DEFAULT 'GENERATED',
       sent_at TIMESTAMPTZ
   );

   -- 3. Aktifkan RLS & Kebijakan Akses
   ALTER TABLE public.leads ENABLE ROW LEVEL SECURITY;
   ALTER TABLE public.proposals ENABLE ROW LEVEL SECURITY;

   CREATE POLICY "Allow public insert leads"
   ON public.leads FOR INSERT TO anon WITH CHECK (true);
   GRANT INSERT ON TABLE public.leads TO anon;

   CREATE POLICY "Allow read leads for dashboard"
   ON public.leads FOR SELECT TO anon USING (true);
   GRANT SELECT ON TABLE public.leads TO anon;

   CREATE POLICY "Allow read proposals for dashboard"
   ON public.proposals FOR SELECT TO anon USING (true);
   GRANT SELECT ON TABLE public.proposals TO anon;
   ```
4. Buka menu **Storage** -> **New Bucket**, buat bucket bernama **`proposals`** dengan mode **Private** (biarkan opsi *Public bucket* tidak dicentang).

### 2. Konfigurasi Email Pengirim (Gmail SMTP & Google App Password)
Sistem menggunakan protokol SMTP SSL (`smtp.gmail.com` port `465`) dan wajib memakai **App Password** (bukan kata sandi login Gmail biasa):
1. Buka [myaccount.google.com/security](https://myaccount.google.com/security).
2. Pastikan **Verifikasi 2 Langkah (*2-Step Verification*)** sudah berstatus **Aktif**.
3. Pada kolom pencarian di bagian atas halaman Akun Google, ketik **`App Passwords`** (Sandi Aplikasi), lalu buka menunya.
4. Masukkan nama aplikasi (misalnya `Auto-Proposal`), lalu klik **Create**.
5. Salin **16 karakter sandi aplikasi** yang muncul (abaikan spasinya saat dimasukkan ke wizard).

### 3. Pembuatan Token & Chat ID Telegram Bot (Manual & Otomatis)
1. **Membuat Bot & Mengambil Token (`TELEGRAM_BOT_TOKEN`):**
   * Buka aplikasi Telegram, cari **`@BotFather`** (bercentang biru resmi), lalu klik **Start**.
   * Kirim perintah **`/newbot`**, lalu masukkan **Nama Tampilan Bot** (mis. `Auto-Proposal Monitor`) dan **Username Bot** yang wajib diakhiri kata `bot` (mis. `autoproposal_ammar_bot`).
   * Salin token API yang diberikan BotFather (format: `789123456:AAFxxxxxxxxxxxxxxxxxxxxxx`).
2. **Mengambil Chat ID (`TELEGRAM_CHAT_ID`) Secara Manual:**
   * Buka ruang chat bot yang baru kamu buat, klik **Start**, lalu kirim satu pesan teks apa saja (misalnya: `halo`).
   * Buka tautan berikut di browser (ganti `<TOKEN_KAMU>` dengan token dari BotFather):
     ```text
     https://api.telegram.org/bot<TOKEN_KAMU>/getUpdates
     ```
   * Pada teks JSON yang muncul, cari objek `"chat"` dan salin deretan angka pada bagian **`"id"`** (contoh: `987654321`).
   *(Catatan: Saat menjalankan Onboarding Wizard di `start.bat`, Chat ID ini juga bisa terdeteksi secara otomatis).*

### 4. Akun Ngrok & Static Domain
1. Daftar atau login di [dashboard.ngrok.com](https://dashboard.ngrok.com/).
2. Salin **Your Authtoken** dari menu **Getting Started** -> **Your Authtoken**.
3. Buka menu **Cloud Edge** -> **Domains**, klik **Create Domain** untuk mendapatkan 1 domain statis gratis (misalnya `https://nama-domain-kamu.ngrok-free.dev`).

---

## Instalasi & Onboarding Pertama Kali (`start.bat`)

Kamu tidak perlu menginstal library Python, Ollama, atau membuat file `.env` secara manual.

1. **Clone Repositori:**
   ```powershell
   git clone https://github.com/ammaridris20/auto-proposal.git
   cd auto-proposal
   ```
2. **Jalankan Launcher Utama:**
   Klik ganda file **`start.bat`** di folder proyek.
3. **Proses Bootstrap Otomatis:**
   Skrip otomatis memeriksa dan memasang **Python 3.11**, **Ollama**, **Ngrok**, membuat `venv`, serta menginstal seluruh paket pada `requirements.txt`.
4. **Interactive Setup Wizard (Muncul Otomatis Jika `.env` Belum Ada):**
   Ikuti 6 langkah input di jendela terminal:
   * **[1/6] Profil & Keamanan:** Isi `SENDER_NAME` dan tekan `Enter` untuk membuat `WEBHOOK_SECRET` acak secara otomatis.
   * **[2/6] Koneksi Supabase:** Masukkan `SUPABASE_URL` dan `SUPABASE_SERVICE_ROLE_KEY`.
   * **[3/6] Email SMTP:** Masukkan alamat Gmail pengirim dan 16 karakter *Google App Password*.
   * **[4/6] Ngrok Tunnel:** Masukkan `NGROK_AUTHTOKEN` dan URL domain statis ngrok (`PUBLIC_BASE_URL`).
   * **[5/6] Telegram Bot (Opsional):** Masukkan `TELEGRAM_BOT_TOKEN`, kirim pesan `halo` ke bot kamu, lalu tekan `Enter` agar skrip mendeteksi `TELEGRAM_CHAT_ID` secara otomatis.
   * **[6/6] Model AI Lokal:** Tekan `Enter` untuk menggunakan model default `qwen2.5:1.5b`.
5. **Verifikasi Otomatis:**
   Wizard akan menguji koneksi ke Supabase, mengirim pesan konfirmasi tes ke Telegram kamu, lalu menampilkan URL dan *header* rahasia untuk dipasang pada **Database Webhook Supabase**.

---

## Mengaktifkan Database Webhook di Supabase (Langkah Terakhir)

Setelah wizard menampilkan URL publik dan `WEBHOOK_SECRET`:
1. Buka **Supabase Dashboard** -> **Database** -> **Webhooks** -> **Create a new hook**.
2. Isi konfigurasi berikut:
   * **Name:** `trigger_auto_proposal`
   * **Table:** `leads`
   * **Events:** Centang **`INSERT`**
   * **Type:** `HTTP Request`
   * **Method:** `POST`
   * **URL:** `https://<domain-ngrok-kamu>.ngrok-free.dev/webhook/new-lead`
   * **HTTP Headers:** Tambahkan header baru:
     * Key: `x-webhook-secret`
     * Value: *(tempelkan nilai `WEBHOOK_SECRET` dari file `.env`)*
3. Klik **Create webhook**.

---

## Penggunaan Sehari-hari & Perintah Telegram

### Menjalankan & Mematikan Sistem
* **Menyalakan:** Klik ganda **`start.bat`**. Server FastAPI menyala di jendela utama, Ngrok berjalan *minimized* di *taskbar*, Ollama berjalan *headless* di latar belakang, dan *webhook* Telegram terdaftar otomatis.
* **Mematikan:** Cukup tutup jendela **`Auto-Proposal Server`** (klik tombol **`X`** atau tekan `Ctrl + C`). *Watchdog* otomatis menghentikan proses `ngrok.exe` dan `ollama.exe` tanpa menyisakan proses latar belakang.
* **Mengulang Onboarding:** Hapus atau ubah nama file `.env`, lalu jalankan kembali `start.bat`.

### Perintah Admin di Telegram Bot
* `/stats` — Menampilkan total prospek, tingkat konversi (*conversion rate*), nilai proyek *Approved*, dan total nilai *pipeline*.
* `/pending` — Menampilkan hingga 10 proposal terbaru yang masih berstatus `SENT` atau `FOLLOWED_UP`.
* **Tombol `🔁 Kirim Ulang Email`:** Muncul di bawah setiap notifikasi prospek baru untuk mengirim ulang email penawaran ke klien (dilengkapi anti-spam *cooldown* **30 detik**).

### Menjalankan Frontend & Penjadwalan Follow-Up H+3
1. **Frontend:** Masukkan `SUPABASE_URL` dan `SUPABASE_ANON_KEY` ke dalam `frontend/index.html` dan `frontend/dashboard.html`, lalu deploy ke **Vercel** atau **Netlify**.
2. **Auto Follow-Up H+3 (Windows Task Scheduler):**
   ```powershell
   $action = New-ScheduledTaskAction -Execute "python" -Argument '"E:\Project AI 2026\auto-proposal\followup_worker.py"' -WorkingDirectory "E:\Project AI 2026\auto-proposal"
   $trigger = New-ScheduledTaskTrigger -Daily -At 9:00AM
   Register-ScheduledTask -TaskName "AutoProposalFollowUp" -Action $action -Trigger $trigger -Description "Cek dan kirim follow-up proposal H+3"
   ```

---

## Mekanisme Keandalan (*System Hardening*)

* **Idempotency Guard:** Mencegah pengiriman proposal ganda apabila Supabase mengirim ulang payload *webhook* untuk `lead_id` yang sudah berstatus `SENT`, `FOLLOWED_UP`, atau `APPROVED`.
* **Null-Safe Calculation:** Menangani nilai `NULL` dari kolom opsional database (`addons`, `extra_pages`, `urgency`) secara aman tanpa `TypeError`.
* **Graceful AI Fallback:** Jika layanan Ollama sedang tidak aktif atau mengalami *timeout*, sistem otomatis menggunakan templat *Scope of Work* standar agar dokumen PDF tetap terkirim.
* **Latin-1 Text Sanitization:** Membersihkan karakter Unicode, emoji, dan blok `<think>` model AI sebelum proses rendering `fpdf2` untuk mencegah *crash* dokumen.
* **Resend Cooldown Protection:** Membatasi pengiriman ulang email dari tombol inline Telegram maksimal 1 kali per 30 detik untuk mencegah spam email ke klien.
* **Error State Tracking:** Mencatat status `FAILED` pada tabel `proposals` apabila terjadi kegagalan pada proses pengiriman SMTP maupun unggah penyimpanan.