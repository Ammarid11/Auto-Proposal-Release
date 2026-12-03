from engine.calculator import calculate_proposal
from generator.ai_writer import generate_scope_of_work
from generator.doc_builder import build_documents

sample_lead = {
    "client_name": "PT Maju Logistik",
    "project_title": "Portal Tracking Pengiriman & Admin",
    "package_type": "web_app",
    "addons": ["auth_role", "custom_dashboard"],
    "extra_pages": 2,
    "urgency": "express",
    "notes": "Butuh integrasi dengan data resi internal dan tampilan mobile-friendly."
}

print("1. Menghitung rincian biaya & jadwal...")
proposal_data = calculate_proposal(sample_lead)

print("2. Menyusun Scope of Work via Ollama...")
sow_text = generate_scope_of_work(proposal_data, sample_lead["notes"])

print("3. Merakit dokumen Markdown & PDF...")
md_file, pdf_file = build_documents(proposal_data, sow_text)

print(f"\nSelesai!\n- Markdown: {md_file}\n- PDF     : {pdf_file}")