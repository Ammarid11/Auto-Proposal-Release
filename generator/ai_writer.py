import os
import re
import requests
from dotenv import load_dotenv

load_dotenv()

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/api/generate")
MODEL_NAME = os.getenv("OLLAMA_MODEL", "qwen3:8b")


def clean_ai_output(text: str) -> str:
    """Menghapus blok <think>...</think> dari model reasoning seperti Qwen3."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    return text.strip()


def generate_scope_of_work(proposal_data: dict, client_notes: str | None) -> str:
    notes_clean = (client_notes or "").strip() or "Tidak ada catatan tambahan khusus."

    items_list = "\n".join(
        [f"- {item['item']} (Qty: {item['qty']})" for item in proposal_data["line_items"]]
    )

    prompt = f"""
Kamu adalah Senior Technical Consultant yang menyusun proposal proyek software untuk klien bisnis di Indonesia.
Buatkan bagian 'Ringkasan Solusi & Ruang Lingkup Pekerjaan (Scope of Work)' dalam bahasa Indonesia yang profesional, lugas, dan meyakinkan.

Data Proyek:
- Nama Klien: {proposal_data['client_name']}
- Judul Proyek: {proposal_data['project_title']}
- Paket & Fitur Terpilih:
{items_list}
- Catatan Tambahan Klien: {notes_clean}
- Estimasi Durasi: {proposal_data['estimated_days']} hari kerja ({proposal_data['urgency_label']})

Aturan Ketat:
1. Langsung tulis isi poin-poin teknis ruang lingkup pengerjaan dan deliverables (hasil akhir yang diterima klien) tanpa kalimat pembuka/penutup basa-basi.
2. JANGAN menyebutkan nominal harga atau uang sama sekali.
3. Gunakan format bullet points Markdown (- ) yang rapi, maksimal 250 kata.
"""

    payload = {
        "model": MODEL_NAME,
        "prompt": prompt,
        "stream": False,
        # "think": False,  # Matikan mode berpikir panjang Qwen3 agar respons cepat & bersih
        "options": {"temperature": 0.3}
    }

    try:
        response = requests.post(OLLAMA_URL, json=payload, timeout=90)
        response.raise_for_status()
        raw_response = response.json().get("response", "")
        cleaned = clean_ai_output(raw_response)

        if not cleaned:
            raise ValueError("Respons AI kosong setelah dibersihkan")
        return cleaned

    except Exception as e:
        print(f"[!] Peringatan Ollama ({e}), menggunakan teks fallback.")
        return (
            f"- Pengembangan dan konfigurasi {proposal_data['project_title']} sesuai paket dan fitur yang dipilih.\n"
            f"- Penyesuaian alur teknis berdasarkan catatan kebutuhan: {notes_clean}\n"
            f"- Pengujian sistem (UAT), deployment, serta serah terima dokumentasi penggunaan."
        )