import html
import math
import os
import time
import requests
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
ADMIN_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
API_BASE = f"https://api.telegram.org/bot{BOT_TOKEN}"

RESEND_COOLDOWN_SECONDS = 30
_RESEND_LAST_SENT: dict[str, float] = {}


def _format_rp(amount) -> str:
    try:
        return f"Rp {int(float(amount)):,}".replace(",", ".")
    except (ValueError, TypeError):
        return "Rp 0"


def send_telegram_message(text: str, reply_markup: dict | None = None, chat_id: str | None = None):
    target_chat = str(chat_id or ADMIN_CHAT_ID).strip()
    if not BOT_TOKEN or not target_chat:
        return None

    payload = {
        "chat_id": target_chat,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    if reply_markup:
        payload["reply_markup"] = reply_markup

    try:
        res = requests.post(f"{API_BASE}/sendMessage", json=payload, timeout=10)
        return res.json()
    except Exception as e:
        print(f"[Telegram Error] Gagal mengirim pesan: {e}")
        return None


def _answer_callback(callback_query_id: str, text: str = "", show_alert: bool = False):
    payload = {
        "callback_query_id": callback_query_id,
        "show_alert": show_alert,
    }
    if text:
        payload["text"] = text
    try:
        requests.post(f"{API_BASE}/answerCallbackQuery", json=payload, timeout=5)
    except Exception as e:
        print(f"[Telegram Error] Gagal answerCallbackQuery: {e}")


def set_telegram_webhook(public_base_url: str):
    if not BOT_TOKEN or not public_base_url:
        return
    webhook_url = f"{public_base_url.rstrip('/')}/telegram/webhook"
    try:
        res = requests.post(
            f"{API_BASE}/setWebhook",
            json={"url": webhook_url, "allowed_updates": ["message", "callback_query"]},
            timeout=10,
        ).json()
        if res.get("ok"):
            print(f"[+] Telegram Webhook aktif: {webhook_url}")
        else:
            print(f"[!] Gagal set Telegram Webhook: {res}")
    except Exception as e:
        print(f"[Telegram Error] {e}")


def notify_new_lead(lead: dict, proposal: dict):
    client = html.escape(str(lead.get("client_name", "-")))
    email = html.escape(str(lead.get("client_email", "-")))
    project = html.escape(str(lead.get("project_title", "-")))
    pkg = html.escape(str(lead.get("package_type", "-")))
    price = _format_rp(proposal.get("total_price", 0))
    days = proposal.get("estimated_days", "-")
    pdf_url = proposal.get("pdf_url", "")
    prop_id = proposal.get("id", "")

    text = (
        f"📥 <b>PROSPEK BARU MASUK</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"<b>Klien:</b> {client}\n"
        f"<b>Email:</b> <code>{email}</code>\n"
        f"<b>Proyek:</b> {project}\n"
        f"<b>Paket:</b> {pkg}\n"
        f"<b>Estimasi:</b> {days} hari kerja\n"
        f"<b>Nilai:</b> <b>{price}</b>\n"
        f"<b>Status:</b> {html.escape(str(proposal.get('status', 'SENT')))}"
    )

    buttons = []
    if pdf_url:
        buttons.append([{"text": "📄 Buka PDF Proposal", "url": pdf_url}])
    if prop_id:
        buttons.append([{"text": "🔁 Kirim Ulang Email", "callback_data": f"resend:{prop_id}"}])

    markup = {"inline_keyboard": buttons} if buttons else None
    send_telegram_message(text, reply_markup=markup)


def notify_proposal_approved(lead: dict, proposal: dict):
    client = html.escape(str(lead.get("client_name", "-")))
    project = html.escape(str(lead.get("project_title", "-")))
    price = _format_rp(proposal.get("total_price", 0))

    text = (
        f"🎉 <b>PROPOSAL DISETUJUI KLIEN!</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"<b>Klien:</b> {client}\n"
        f"<b>Proyek:</b> {project}\n"
        f"<b>Nilai Deal:</b> <b>{price}</b>\n\n"
        f"Segera hubungi klien untuk menjadwalkan <i>kick-off</i> proyek."
    )
    send_telegram_message(text)


def handle_telegram_update(update: dict, db, resend_fn=None):
    """Memproses perintah chat (/stats, /pending) dan tombol inline Telegram."""
    # 1. Tangani klik tombol inline (Kirim Ulang Email dengan Cooldown 30 detik)
    if "callback_query" in update:
        cb = update["callback_query"]
        cb_id = cb["id"]
        sender_id = str(cb.get("from", {}).get("id", ""))
        if ADMIN_CHAT_ID and sender_id != ADMIN_CHAT_ID:
            return

        data = cb.get("data", "")
        if data.startswith("resend:") and resend_fn:
            prop_id = data.split(":", 1)[1]
            now = time.time()
            elapsed = now - _RESEND_LAST_SENT.get(prop_id, 0.0)

            if elapsed < RESEND_COOLDOWN_SECONDS:
                remaining = math.ceil(RESEND_COOLDOWN_SECONDS - elapsed)
                _answer_callback(
                    cb_id,
                    text=f"⏳ Tunggu {remaining} detik sebelum mengirim ulang email ini.",
                    show_alert=True,
                )
                return

            # Kunci timestamp sebelum eksekusi SMTP untuk mencegah spam klik beruntun
            _RESEND_LAST_SENT[prop_id] = now
            _answer_callback(cb_id, text="⏳ Sedang mengirim ulang email...")

            ok, msg = resend_fn(prop_id)
            if not ok:
                # Reset cooldown jika pengiriman gagal agar bisa langsung dicoba ulang
                _RESEND_LAST_SENT.pop(prop_id, None)

            prefix = "✅" if ok else "❌"
            send_telegram_message(f"{prefix} {html.escape(msg)}", chat_id=sender_id)
        else:
            _answer_callback(cb_id)
        return

    # 2. Tangani pesan perintah teks
    msg = update.get("message")
    if not msg or "text" not in msg:
        return

    sender_id = str(msg.get("chat", {}).get("id", ""))
    if ADMIN_CHAT_ID and sender_id != ADMIN_CHAT_ID:
        return

    cmd = msg["text"].strip().split()[0].lower()

    if cmd in ("/start", "/help"):
        send_telegram_message(
            "🤖 <b>Auto-Proposal Bot</b>\n\n"
            "Perintah tersedia:\n"
            "• /stats — Ringkasan metrik & nilai pipeline\n"
            "• /pending — Daftar proposal menunggu respons klien",
            chat_id=sender_id,
        )

    elif cmd == "/stats":
        leads = db.table("leads").select("id").execute().data or []
        proposals = db.table("proposals").select("status,total_price").execute().data or []

        approved = [p for p in proposals if p.get("status") == "APPROVED"]
        active = [p for p in proposals if p.get("status") in ("SENT", "FOLLOWED_UP")]
        total_val = sum(float(p.get("total_price") or 0) for p in proposals)
        deal_val = sum(float(p.get("total_price") or 0) for p in approved)

        dispatched = len(approved) + len(active)
        conv = round((len(approved) / dispatched) * 100) if dispatched > 0 else 0

        send_telegram_message(
            f"📊 <b>STATISTIK PIPELINE</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"• Total Prospek: <b>{len(leads)}</b>\n"
            f"• Proposal Disetujui: <b>{len(approved)}</b> ({conv}% conv)\n"
            f"• Menunggu Respons: <b>{len(active)}</b>\n"
            f"• Nilai Deal Approved: <b>{_format_rp(deal_val)}</b>\n"
            f"• Total Nilai Pipeline: <b>{_format_rp(total_val)}</b>",
            chat_id=sender_id,
        )

    elif cmd == "/pending":
        res = (
            db.table("proposals")
            .select("id, total_price, status, created_at, leads(client_name, project_title)")
            .in_("status", ["SENT", "FOLLOWED_UP"])
            .order("created_at", desc=True)
            .limit(10)
            .execute()
        )
        items = res.data or []
        if not items:
            send_telegram_message("✅ Tidak ada proposal yang tertunda saat ini.", chat_id=sender_id)
            return

        lines = ["⏳ <b>PROPOSAL MENUNGGU RESPONS</b>\n━━━━━━━━━━━━━━━━━━━━"]
        for i, item in enumerate(items, 1):
            lead_info = item.get("leads") or {}
            c_name = html.escape(str(lead_info.get("client_name", "-")))
            p_title = html.escape(str(lead_info.get("project_title", "-")))
            price = _format_rp(item.get("total_price", 0))
            st = item.get("status", "SENT")
            lines.append(f"{i}. <b>{c_name}</b> — {p_title}\n    💰 {price} | Status: <code>{st}</code>")

        send_telegram_message("\n".join(lines), chat_id=sender_id)