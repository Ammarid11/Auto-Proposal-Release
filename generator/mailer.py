import html
import os
import smtplib
from email.message import EmailMessage
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", 465))
SMTP_USER = os.getenv("SMTP_USERNAME")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
SENDER_NAME = os.getenv("SENDER_NAME", "Tim Teknis")
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://localhost:8080").rstrip("/")


def _clean_header(value: str) -> str:
    """Menghapus karakter baris baru agar header email tidak memicu HeaderWriteError."""
    return " ".join((value or "").split())


def _send_via_smtp(msg: EmailMessage):
    if not SMTP_USER or not SMTP_PASSWORD:
        raise ValueError("SMTP_USERNAME atau SMTP_PASSWORD di .env masih kosong!")

    if SMTP_PORT == 465:
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=30) as server:
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.send_message(msg)
    else:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.send_message(msg)


def send_proposal_email(
    to_email: str,
    client_name: str,
    project_title: str,
    pdf_path: Path,
    proposal_id: str | None = None,
):
    safe_title = _clean_header(project_title)
    safe_client = _clean_header(client_name)
    safe_sender = _clean_header(SENDER_NAME)

    approve_url = f"{PUBLIC_BASE_URL}/approve/{proposal_id}" if proposal_id else None

    msg = EmailMessage()
    msg["Subject"] = f"Proposal Penawaran: {safe_title} — {safe_client}"
    msg["From"] = f"{safe_sender} <{SMTP_USER}>"
    msg["To"] = to_email.strip()

    # 1. Versi Plain-Text (Cadangan untuk klien email non-HTML)
    approve_text = (
        f"\nJika sudah siap melanjutkan proyek, Anda dapat langsung menyetujui penawaran melalui tautan berikut:\n{approve_url}\n"
        if approve_url
        else ""
    )
    msg.set_content(f"""Halo {safe_client},

Terima kasih telah menghubungi kami terkait kebutuhan proyek "{safe_title}".

Terlampir kami kirimkan proposal penawaran yang mencakup ruang lingkup pekerjaan (Scope of Work), estimasi waktu pengerjaan, serta rincian investasi proyek. Silakan tinjau rincian tersebut terlebih dahulu.
{approve_text}
Apabila ada detail fitur atau penyesuaian yang ingin didiskusikan lebih lanjut, Anda dapat langsung membalas email ini.

Salam hangat,
{safe_sender}
""")

    # 2. Versi HTML Profesional dengan Tombol Approval 1-Klik
    esc_client = html.escape(safe_client)
    esc_title = html.escape(safe_title)
    esc_sender = html.escape(safe_sender)

    approve_html_block = ""
    if approve_url:
        approve_html_block = f"""
        <div style="margin: 24px 0; padding: 16px; background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px;">
          <a href="{html.escape(approve_url)}"
             style="display: inline-block; background-color: #2563eb; color: #ffffff; text-decoration: none; padding: 12px 22px; border-radius: 8px; font-weight: 600; font-size: 14px;">
            Setujui Penawaran Ini
          </a>
          <p style="font-size: 12px; color: #64748b; margin: 10px 0 0 0;">
            Klik tombol di atas jika Anda sudah siap melanjutkan proyek. Tim kami akan segera menghubungi Anda untuk tahap <em>kick-off</em>.
          </p>
        </div>
        """

    msg.add_alternative(f"""<!DOCTYPE html>
<html lang="id">
<body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #1e293b; line-height: 1.6; max-width: 600px; margin: 0 auto; padding: 20px;">
  <p>Halo <strong>{esc_client}</strong>,</p>
  <p>Terima kasih telah menghubungi kami terkait kebutuhan proyek <strong>"{esc_title}"</strong>.</p>
  <p>Terlampir kami kirimkan proposal penawaran yang mencakup ruang lingkup pekerjaan (<em>Scope of Work</em>), estimasi waktu pengerjaan, serta rincian investasi proyek. Silakan tinjau rincian tersebut terlebih dahulu.</p>
  {approve_html_block}
  <p>Apabila ada detail fitur atau penyesuaian yang ingin didiskusikan lebih lanjut, Anda dapat langsung membalas email ini.</p>
  <p style="margin-top: 24px;">Salam hangat,<br><strong>{esc_sender}</strong></p>
</body>
</html>""", subtype="html")

    # 3. Lampirkan File PDF
    with open(pdf_path, "rb") as f:
        msg.add_attachment(
            f.read(),
            maintype="application",
            subtype="pdf",
            filename=pdf_path.name
        )

    _send_via_smtp(msg)


def send_followup_email(
    to_email: str,
    client_name: str,
    project_title: str,
    proposal_id: str | None = None,
):
    safe_title = _clean_header(project_title)
    safe_client = _clean_header(client_name)
    safe_sender = _clean_header(SENDER_NAME)

    approve_url = f"{PUBLIC_BASE_URL}/approve/{proposal_id}" if proposal_id else None

    msg = EmailMessage()
    msg["Subject"] = f"Tindak Lanjut Proposal: {safe_title}"
    msg["From"] = f"{safe_sender} <{SMTP_USER}>"
    msg["To"] = to_email.strip()

    # 1. Versi Plain-Text
    approve_text = (
        f"\nJika seluruh rincian sudah sesuai, Anda dapat langsung menyetujui penawaran melalui tautan berikut:\n{approve_url}\n"
        if approve_url
        else ""
    )
    msg.set_content(f"""Halo {safe_client},

Menindaklanjuti proposal proyek "{safe_title}" yang kami kirimkan sebelumnya, apakah ada bagian dari ruang lingkup teknis atau estimasi jadwal yang ingin didiskusikan bersama tim Anda?
{approve_text}
Kami siap menyesuaikan jadwal kick-off maupun ruang lingkup pengerjaan sesuai kebutuhan Anda. Silakan balas email ini kapan saja jika memerlukan penjelasan tambahan.

Salam hangat,
{safe_sender}
""")

    # 2. Versi HTML agar tampilan Follow-Up konsisten dengan email utama
    esc_client = html.escape(safe_client)
    esc_title = html.escape(safe_title)
    esc_sender = html.escape(safe_sender)

    approve_html_block = ""
    if approve_url:
        approve_html_block = f"""
        <div style="margin: 24px 0; padding: 16px; background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 10px;">
          <a href="{html.escape(approve_url)}"
             style="display: inline-block; background-color: #2563eb; color: #ffffff; text-decoration: none; padding: 12px 22px; border-radius: 8px; font-weight: 600; font-size: 14px;">
            Setujui Penawaran Ini
          </a>
          <p style="font-size: 12px; color: #64748b; margin: 10px 0 0 0;">
            Klik tombol di atas apabila seluruh rincian sudah sesuai dan siap dimulai.
          </p>
        </div>
        """

    msg.add_alternative(f"""<!DOCTYPE html>
<html lang="id">
<body style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; color: #1e293b; line-height: 1.6; max-width: 600px; margin: 0 auto; padding: 20px;">
  <p>Halo <strong>{esc_client}</strong>,</p>
  <p>Menindaklanjuti proposal proyek <strong>"{esc_title}"</strong> yang kami kirimkan sebelumnya, apakah ada bagian dari ruang lingkup teknis atau estimasi jadwal yang ingin didiskusikan bersama tim Anda?</p>
  {approve_html_block}
  <p>Kami siap menyesuaikan jadwal <em>kick-off</em> maupun ruang lingkup pengerjaan sesuai kebutuhan Anda. Silakan balas email ini kapan saja jika memerlukan penjelasan tambahan.</p>
  <p style="margin-top: 24px;">Salam hangat,<br><strong>{esc_sender}</strong></p>
</body>
</html>""", subtype="html")

    _send_via_smtp(msg)