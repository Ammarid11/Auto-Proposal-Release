import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI, BackgroundTasks, Header, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from supabase import create_client, Client

from engine.calculator import calculate_proposal
from generator.ai_writer import generate_scope_of_work
from generator.doc_builder import build_documents
from generator.mailer import send_proposal_email
from telegram_bot import (
    set_telegram_webhook,
    notify_new_lead,
    notify_proposal_approved,
    handle_telegram_update,
)

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET")
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Daftarkan webhook Telegram otomatis saat server menyala
    set_telegram_webhook(PUBLIC_BASE_URL)
    yield


app = FastAPI(title="Auto-Proposal Webhook Service", lifespan=lifespan)


def sanitize_for_pdf(text: str) -> str:
    """Membersihkan karakter Unicode/emoji dari output AI agar fpdf2 tidak crash."""
    replacements = {
        "“": '"', "”": '"',
        "‘": "'", "’": "'",
        "—": "-", "–": "-",
        "•": "-", "…": "..."
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text.encode("latin-1", "ignore").decode("latin-1")


def process_lead_pipeline(lead: dict):
    lead_id = lead["id"]
    print(f"[*] Memproses lead baru: {lead.get('client_name')} ({lead_id})")

    # PENGAMAN 1: Cek apakah lead_id ini sudah pernah berhasil diproses (Idempotency)
    existing = (
        supabase.table("proposals")
        .select("id, status")
        .eq("lead_id", lead_id)
        .in_("status", ["SENT", "FOLLOWED_UP", "APPROVED"])
        .execute()
    )
    if existing.data:
        print(f"[!] Skip: Proposal untuk lead {lead_id} sudah berstatus {existing.data[0]['status']}.")
        return

    proposal_id = None

    try:
        # 1. Hitung biaya & jadwal
        proposal_data = calculate_proposal(lead)

        # 2. Susun Scope of Work via Ollama & bersihkan karakternya
        raw_sow = generate_scope_of_work(proposal_data, lead.get("notes", ""))
        sow_text = sanitize_for_pdf(raw_sow)

        # 3. Render file lokal .md & .pdf
        _, pdf_path = build_documents(proposal_data, sow_text)

        # 4. Upload PDF ke Supabase Storage
        storage_path = f"{lead_id}/{pdf_path.name}"
        with open(pdf_path, "rb") as f:
            supabase.storage.from_("proposals").upload(
                path=storage_path,
                file=f,
                file_options={
                    "content-type": "application/pdf",
                    "upsert": "true"
                }
            )

        signed = supabase.storage.from_("proposals").create_signed_url(storage_path, 1209600)
        pdf_url = signed.get("signedURL", "")

        # 5. Simpan record ke tabel proposals
        res = supabase.table("proposals").insert({
            "lead_id": lead_id,
            "total_price": proposal_data["total_price"],
            "estimated_days": proposal_data["estimated_days"],
            "pdf_url": pdf_url,
            "status": "GENERATED"
        }).execute()

        saved_proposal = res.data[0]
        proposal_id = saved_proposal["id"]

        # 6. Kirim email ke klien & update status menjadi SENT
        if lead.get("client_email"):
            send_proposal_email(
                to_email=lead["client_email"],
                client_name=lead["client_name"],
                project_title=lead["project_title"],
                pdf_path=pdf_path,
                proposal_id=proposal_id,
            )
            supabase.table("proposals").update({
                "status": "SENT",
                "sent_at": datetime.now(timezone.utc).isoformat()
            }).eq("id", proposal_id).execute()
            saved_proposal["status"] = "SENT"

        # 7. Kirim notifikasi real-time + tombol aksi ke Telegram
        notify_new_lead(lead, saved_proposal)

        print(f"[+] Proposal terkirim ke {lead.get('client_email')} & status = SENT")

    except Exception as e:
        print(f"[!] Gagal memproses lead {lead_id}: {e}")
        # PENGAMAN 2: Tandai status FAILED di database jika gagal setelah record dibuat
        if proposal_id:
            supabase.table("proposals").update({
                "status": "FAILED"
            }).eq("id", proposal_id).execute()


@app.get("/")
def home():
    return {"status": "online", "service": "Auto-Proposal Webhook"}


class WebhookPayload(BaseModel):
    type: str = "INSERT"
    table: str = "leads"
    record: dict


@app.post("/webhook/new-lead")
async def handle_new_lead(
    payload: WebhookPayload,
    background_tasks: BackgroundTasks,
    x_webhook_secret: str = Header(None)
):
    if WEBHOOK_SECRET and x_webhook_secret != WEBHOOK_SECRET:
        raise HTTPException(status_code=401, detail="Invalid webhook secret")

    record = payload.record
    if not record or "id" not in record:
        raise HTTPException(status_code=400, detail="Payload tidak valid")

    background_tasks.add_task(process_lead_pipeline, record)
    return {"status": "accepted", "lead_id": record["id"]}


@app.get("/approve/{proposal_id}", response_class=HTMLResponse)
def approve_proposal(proposal_id: str):
    """Endpoint 1-klik bagi klien untuk menyetujui penawaran dari email."""
    res = supabase.table("proposals").select("*, leads(*)").eq("id", proposal_id).execute()
    if not res.data:
        return HTMLResponse(
            content="<h2>Dokumen penawaran tidak ditemukan.</h2>",
            status_code=404
        )

    proposal = res.data[0]
    if proposal.get("status") != "APPROVED":
        supabase.table("proposals").update({"status": "APPROVED"}).eq("id", proposal_id).execute()
        lead_info = proposal.get("leads") or {}
        notify_proposal_approved(lead_info, proposal)

    return HTMLResponse(
        content="""
        <!DOCTYPE html>
        <html lang="id">
        <head>
          <meta charset="UTF-8" />
          <meta name="viewport" content="width=device-width, initial-scale=1.0" />
          <title>Penawaran Disetujui</title>
          <style>
            body { font-family: system-ui, sans-serif; background: #0f172a; color: #f8fafc; display: flex; align-items: center; justify-content: center; height: 100vh; margin: 0; }
            .card { background: #1e293b; border: 1px solid #334155; border-radius: 16px; padding: 36px; max-width: 440px; text-align: center; box-shadow: 0 20px 25px -5px rgba(0,0,0,0.4); }
            .badge { display: inline-block; background: rgba(16, 185, 129, 0.15); color: #34d399; padding: 6px 14px; border-radius: 999px; font-size: 13px; font-weight: 600; margin-bottom: 16px; }
            h1 { font-size: 22px; margin: 0 0 12px; }
            p { color: #94a3b8; font-size: 14px; line-height: 1.6; margin: 0; }
          </style>
        </head>
        <body>
          <div class="card">
            <div class="badge">&#10003; Penawaran Disetujui</div>
            <h1>Terima Kasih!</h1>
            <p>Konfirmasi persetujuan proposal Anda telah tercatat di sistem kami. Tim kami akan segera menghubungi Anda untuk penjadwalan <strong>Kickoff</strong> dan administrasi termin pertama.</p>
          </div>
        </body>
        </html>
        """,
        status_code=200
    )


@app.post("/telegram/webhook")
async def telegram_webhook(request: Request):
    """Menerima perintah (/stats, /pending) dan tombol aksi dari Telegram Bot."""
    update = await request.json()

    def resend_proposal(prop_id: str):
        prop_res = supabase.table("proposals").select("*, leads(*)").eq("id", prop_id).execute()
        if not prop_res.data:
            return False, "Data proposal tidak ditemukan."

        prop = prop_res.data[0]
        lead = prop.get("leads")
        if not lead:
            return False, "Data klien tidak ditemukan."

        # Cari file PDF lokal di folder output berdasarkan proposal_id atau lead_id
        output_dir = Path("output")
        pdf_matches = list(output_dir.glob(f"*{prop_id}*.pdf")) or list(output_dir.glob(f"*{lead['id']}*.pdf"))
        if not pdf_matches:
            # Fallback: regenerate PDF bila file lokal tidak ada
            p_data = calculate_proposal(lead)
            sow = sanitize_for_pdf(generate_scope_of_work(p_data, lead.get("notes", "")))
            _, pdf_local = build_documents(p_data, sow)
        else:
            pdf_local = pdf_matches[0]

        send_proposal_email(
            to_email=lead["client_email"],
            client_name=lead["client_name"],
            project_title=lead["project_title"],
            pdf_path=pdf_local,
            proposal_id=prop_id,
        )
        return True, f"Email penawaran berhasil dikirim ulang ke {lead['client_email']}."

    handle_telegram_update(update, supabase, resend_fn=resend_proposal)
    return {"ok": True}