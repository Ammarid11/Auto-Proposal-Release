import io
import os
import re
import struct
import zlib
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv
from fpdf import FPDF
from fpdf.enums import XPos, YPos
from fpdf.fonts import FontFace

load_dotenv()

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "output"
COMPANY_NAME = os.getenv("SENDER_NAME", "Tim Teknis & Solusi Digital")


def format_rp(amount: int) -> str:
    return f"Rp {amount:,.0f}".replace(",", ".")


def to_latin1(text: str) -> str:
    """Memastikan seluruh teks aman dirender oleh font standar fpdf2."""
    replacements = {
        "“": '"', "”": '"',
        "‘": "'", "’": "'",
        "—": "-", "–": "-",
        "•": "-", "…": "..."
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text.encode("latin-1", "ignore").decode("latin-1")


def _navy_banner_image() -> io.BytesIO:
    """Membuat gambar PNG 1x1 solid (RGB 15, 23, 42) agar bebas celah tile di browser PDF."""
    raw = b"\x00\x0f\x17\x2a"

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )
    return io.BytesIO(png)


class ProposalPDF(FPDF):
    def footer(self):
        self.set_y(-15)
        self.set_draw_color(203, 213, 225)
        self.line(15, self.get_y(), 195, self.get_y())
        self.ln(2)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(
            130, 5,
            "Dokumen ini sah secara elektronik dan berlaku 14 hari kalender sejak diterbitkan.",
            new_x=XPos.RIGHT, new_y=YPos.TOP
        )
        self.cell(
            50, 5,
            f"Halaman {self.page_no()} dari {{nb}}",
            align="R"
        )


def _render_sow_markdown(pdf: ProposalPDF, raw_sow: str):
    """Merender poin-poin Scope of Work dengan hanging indent sejajar dan jarak antar-poin."""
    clean_text = to_latin1(raw_sow)
    for line in clean_text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue

        if stripped.startswith("#"):
            heading = stripped.lstrip("#").strip().replace("**", "")
            pdf.ln(3)
            pdf.set_font("Helvetica", "B", 10)
            pdf.set_text_color(30, 41, 59)
            pdf.multi_cell(0, 5.5, heading, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.ln(1)
            continue

        if stripped.startswith(("- ", "* ")):
            bullet_body = stripped[2:].strip()
            # Cetak simbol bullet di kolom kiri (x=17, lebar 5mm)
            pdf.set_x(17)
            pdf.set_font("Helvetica", "B", 10)
            pdf.set_text_color(37, 99, 235)
            pdf.cell(5, 5.5, "-", new_x=XPos.RIGHT, new_y=YPos.TOP)

            # Cetak isi poin di kolom kanan (x=22) agar multi-line sejajar lurus
            pdf.set_x(22)
            pdf.set_font("Helvetica", "", 9.5)
            pdf.set_text_color(51, 65, 85)
            pdf.multi_cell(
                173, 5.5, bullet_body,
                markdown=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT
            )
            pdf.ln(2)  # Jarak napas antar-poin
            continue

        pdf.set_font("Helvetica", "", 9.5)
        pdf.set_text_color(51, 65, 85)
        pdf.multi_cell(
            0, 5.5, stripped,
            markdown=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT
        )
        pdf.ln(2)


def build_documents(proposal_data: dict, sow_text: str) -> tuple[Path, Path]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    now = datetime.now()
    iso_date = now.strftime("%Y-%m-%d")
    short_ref = re.sub(r"[^a-zA-Z0-9]", "", str(proposal_data.get("lead_id", "")))[:6].upper() or now.strftime("%H%M%S")
    doc_number = f"PROP/{now.strftime('%Y/%m')}/{short_ref}"

    safe_name = re.sub(r"[^a-zA-Z0-9_-]", "_", proposal_data["client_name"].lower()).strip("_") or "klien"
    timestamp = now.strftime("%Y%m%d_%H%M")
    base_filename = f"Proposal_{safe_name}_{timestamp}"

    # 1. Susun Arsip Markdown (.md)
    rows = "\n".join([
        f"| {i['item']} | {i['qty']} | {i['days']} hari | {format_rp(i['subtotal'])} |"
        for i in proposal_data["line_items"]
    ])

    md_content = f"""# PROPOSAL PENAWARAN PENGEMBANGAN SISTEM

**No. Dokumen:** {doc_number}  
**Tanggal:** {iso_date}  
**Kepada:** {proposal_data['client_name']}  
**Proyek:** {proposal_data['project_title']}  
**Tipe Pengerjaan:** {proposal_data['urgency_label']}  

---

## 1. Ruang Lingkup Pekerjaan (Scope of Work)

{sow_text}

---

## 2. Rincian Biaya & Estimasi Waktu

| Komponen Layanan | Qty | Estimasi | Biaya |
| :--- | :---: | :---: | ---: |
{rows}

* **Total Estimasi Waktu:** {proposal_data['estimated_days']} Hari Kerja
* **Total Investasi Proyek:** **{format_rp(proposal_data['total_price'])}**
* **Termin 1 (DP 50% - Kickoff):** {format_rp(proposal_data['dp_amount'])}
* **Termin 2 (Pelunasan 50% - Serah Terima):** {format_rp(proposal_data['final_payment'])}

---
*Penawaran ini berlaku selama 14 hari kalender sejak tanggal diterbitkan.*
"""

    md_path = OUTPUT_DIR / f"{base_filename}.md"
    md_path.write_text(md_content, encoding="utf-8")

    # 2. Render PDF Profesional dengan fpdf2
    pdf = ProposalPDF()
    pdf.alias_nb_pages()
    pdf.set_margins(15, 15, 15)
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_page()

    client_clean = to_latin1(proposal_data["client_name"])
    title_clean = to_latin1(proposal_data["project_title"])
    urgency_clean = to_latin1(proposal_data["urgency_label"])
    sender_clean = to_latin1(COMPANY_NAME)

    # --- HEADER BANNER (Navy Slate - Bebas Tile Seam) ---
    pdf.image(_navy_banner_image(), x=0, y=0, w=210, h=38)

    pdf.set_xy(15, 10)
    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(125, 8, "PROPOSAL PENAWARAN PROYEK", border=0, fill=False, new_x=XPos.RIGHT, new_y=YPos.TOP)

    # Badge Nomor Dokumen di pojok kanan atas banner
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_text_color(147, 197, 253)
    pdf.cell(55, 8, doc_number, border=0, fill=False, align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(148, 163, 184)
    pdf.cell(0, 6, f"Disiapkan oleh: {sender_clean}", border=0, fill=False, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # --- KARTU INFORMASI KLIEN & PROYEK ---
    pdf.set_y(45)
    pdf.set_fill_color(248, 250, 252)
    pdf.set_draw_color(226, 232, 240)
    pdf.rect(15, 45, 180, 29, style="DF")

    pdf.set_fill_color(37, 99, 235)
    pdf.rect(15, 45, 2.5, 29, style="F")

    pdf.set_xy(21, 48)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_text_color(100, 116, 139)
    pdf.cell(90, 5, "DITUJUKAN KEPADA")
    pdf.cell(80, 5, "IDENTITAS DOKUMEN", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.set_x(21)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(90, 5.5, client_clean)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_text_color(37, 99, 235)
    pdf.cell(80, 5.5, f"No. Dokumen: {doc_number}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.set_x(21)
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_text_color(51, 65, 85)
    pdf.cell(90, 5.5, f"Proyek: {title_clean}")
    pdf.cell(80, 5.5, f"Tanggal: {iso_date}  |  {urgency_clean}", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.set_y(81)

    # --- BAGIAN 1: SCOPE OF WORK ---
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(0, 7, "1. Ruang Lingkup Pekerjaan (Scope of Work)", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_draw_color(37, 99, 235)
    pdf.set_line_width(0.6)
    pdf.line(15, pdf.get_y(), 65, pdf.get_y())
    pdf.set_line_width(0.2)
    pdf.ln(4)

    _render_sow_markdown(pdf, sow_text)
    pdf.ln(6)

    # --- BAGIAN 2: TABEL RINCIAN BIAYA (AUTO-WRAP) ---
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(0, 7, "2. Rincian Biaya & Estimasi Jadwal", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_draw_color(37, 99, 235)
    pdf.set_line_width(0.6)
    pdf.line(15, pdf.get_y(), 65, pdf.get_y())
    pdf.set_line_width(0.2)
    pdf.ln(4)

    headings_style = FontFace(emphasis="BOLD", color=(255, 255, 255), fill_color=(30, 41, 59))
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_text_color(30, 41, 59)
    pdf.set_draw_color(203, 213, 225)
    pdf.set_fill_color(255, 255, 255)

    with pdf.table(
        col_widths=(92, 18, 28, 42),
        text_align=("LEFT", "CENTER", "CENTER", "RIGHT"),
        headings_style=headings_style,
        cell_fill_color=(248, 250, 252),
        cell_fill_mode="ROWS",
        padding=2.5
    ) as table:
        header = table.row()
        header.cell("Komponen Layanan")
        header.cell("Qty")
        header.cell("Estimasi")
        header.cell("Biaya")

        for item in proposal_data["line_items"]:
            row = table.row()
            row.cell(to_latin1(item["item"]))
            row.cell(str(item["qty"]))
            row.cell(f"{item['days']} hari")
            row.cell(format_rp(item["subtotal"]))

    pdf.ln(6)

    # --- KOTAK RINGKASAN INVESTASI & TERMIN ---
    if pdf.get_y() > 235:
        pdf.add_page()

    box_y = pdf.get_y()
    pdf.set_fill_color(241, 245, 249)
    pdf.set_draw_color(203, 213, 225)
    pdf.rect(15, box_y, 180, 34, style="DF")

    pdf.set_xy(20, box_y + 4)
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_text_color(71, 85, 105)
    pdf.cell(95, 6, "Total Estimasi Waktu Pengerjaan")
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(75, 6, f"{proposal_data['estimated_days']} Hari Kerja", align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.set_x(20)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(95, 7, "Total Investasi Proyek")
    pdf.set_text_color(37, 99, 235)
    pdf.cell(75, 7, format_rp(proposal_data["total_price"]), align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.set_draw_color(203, 213, 225)
    pdf.line(20, pdf.get_y() + 1, 190, pdf.get_y() + 1)
    pdf.ln(2.5)

    pdf.set_x(20)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(71, 85, 105)
    pdf.cell(95, 5, "Termin 1 - Uang Muka (DP 50% saat Kickoff)")
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(75, 5, format_rp(proposal_data["dp_amount"]), align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.set_x(20)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(71, 85, 105)
    pdf.cell(95, 5, "Termin 2 - Pelunasan (50% saat Serah Terima)")
    pdf.set_font("Helvetica", "B", 9)
    pdf.cell(75, 5, format_rp(proposal_data["final_payment"]), align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf_path = OUTPUT_DIR / f"{base_filename}.pdf"
    pdf.output(str(pdf_path))

    return md_path, pdf_path