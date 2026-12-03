import os
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
from supabase import create_client
from generator.mailer import send_followup_email

load_dotenv()

supabase = create_client(
    os.getenv("SUPABASE_URL"),
    os.getenv("SUPABASE_SERVICE_ROLE_KEY")
)


def run_followup_check():
    three_days_ago = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()

    response = (
        supabase.table("proposals")
        .select("id, sent_at, leads(client_name, client_email, project_title)")
        .eq("status", "SENT")
        .lte("sent_at", three_days_ago)
        .execute()
    )

    due_proposals = response.data or []
    print(f"[*] Ditemukan {len(due_proposals)} proposal jatuh tempo untuk follow-up.")

    for item in due_proposals:
        lead = item.get("leads")
        if isinstance(lead, list):
            lead = lead[0] if lead else None

        if not lead or not lead.get("client_email"):
            continue

        try:
            send_followup_email(
                to_email=lead["client_email"],
                client_name=lead.get("client_name") or "Klien",
                project_title=lead.get("project_title") or "Pengembangan Sistem"
            )
            supabase.table("proposals").update({"status": "FOLLOWED_UP"}).eq("id", item["id"]).execute()
            print(f"[+] Follow-up terkirim ke {lead.get('client_name')} ({lead['client_email']})")
        except Exception as e:
            print(f"[!] Gagal follow-up proposal {item['id']}: {e}")


if __name__ == "__main__":
    run_followup_check()