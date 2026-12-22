"""Generate realistic messy Northstar MedSupply documents (PDF contract, email thread, clinical field notes)."""
from pathlib import Path
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def build_supplier_contract_pdf() -> Path:
    pdf_path = DATA_DIR / "supplier_contract_ns2026.pdf"
    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=letter,
        leftMargin=54,
        rightMargin=54,
        topMargin=54,
        bottomMargin=54,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TitleCustom", parent=styles["Title"], fontSize=15, spaceAfter=12)
    body_style = ParagraphStyle("BodyCustom", parent=styles["Normal"], fontSize=10.5, leading=15, spaceAfter=10)

    paragraphs = [
        ("MASTER MEDICAL SUPPLY AGREEMENT — REF NS-MSA-2026-041", title_style),
        (
            "This Master Supply Agreement is executed on 2026-07-01 between Northstar MedSupply Inc. "
            "(Buyer, regional depot in Duluth) and Boreal Surgical Instruments Ltd. (Supplier). "
            "Unless terminated earlier under Section 9, the initial term runs through 2028-06-30 with "
            "an automatic 12-month renewal unless written notice is delivered at least 60 days prior.",
            body_style,
        ),
        (
            "SECTION 2 — PRICING AND MINIMUM COMMITMENTS. Supplier shall furnish Model V4 Portable "
            "Infusion Pumps at a unit price of $1,420.00 USD for quarterly orders of 20 units or more, "
            "and Cold-Chain Sensor Kits (SKU CSK-900) at $185.00 USD per kit. Buyer commits to an annual "
            "minimum spend of $240,000.00 USD. Invoices are due Net 45 days from verified dock receipt "
            "(superseding the draft Net 30 language discussed in May).",
            body_style,
        ),
        (
            "SECTION 4 — COLD-CHAIN SLA AND PENALTIES. All temperature-sensitive reagents and sensor "
            "calibration cartridges must remain between 2C and 8C during transit. Any excursion outside "
            "this band exceeding 30 minutes triggers an automatic 15% invoice credit and mandatory "
            "replacement within 48 hours at Supplier expense. Repeated breaches (more than 2 per quarter) "
            "allow Buyer to terminate without penalty.",
            body_style,
        ),
        (
            "SECTION 7 — QUALITY AUDIT AND LIABILITY CAP. Supplier maintains ISO 13485 certification "
            "and grants Northstar MedSupply audit rights on 10 business days notice. Aggregate liability "
            "is capped at $500,000.00 USD except for willful misconduct or regulatory recall costs. "
            "Amendment A-1 (2026-07-12): emergency air-freight surcharge is waived for clinic outages.",
            body_style,
        ),
    ]

    story = []
    for text, st in paragraphs:
        story.append(Paragraph(text, st))
        story.append(Spacer(1, 6))
    doc.build(story)
    return pdf_path


def build_procurement_email_thread() -> Path:
    path = DATA_DIR / "procurement_email_thread.txt"
    text = """Subject: RE: FW: Q3 Infusion Pump Reorder — URGENT adjustment
Date: 2026-08-03 09:14
From: procurement-ops@northstar-med.example
To: orders@boreal-surgical.example

Hi team,
Quick update before you cut the packing slip for PO-2026-8841.
Cedarview Clinic just opened two extra bays, so please bump the Model V4 Portable Infusion Pumps
order from 18 units to 24 units at our contracted $1,420.00 USD rate (total $34,080.00 USD).
Also confirm Net 45 payment terms — finance flagged that the last draft still showed Net 30.
Please HOLD shipment until 2026-08-14 because our Duluth receiving dock is under floor resurfacing.

--- Forwarded message ---
Date: 2026-08-02 16:40
From: depot-lead@northstar-med.example
To: procurement-ops@northstar-med.example

Also tack on 30 Cold-Chain Sensor Kits (SKU CSK-900) at $185.00 USD ($5,550.00 USD) under PO-2026-8842.
Status is APPROVED for immediate release to Harborline Outpatient on 2026-08-09.
Contact receiving desk at 555-0148 if the carrier arrives after 17:00.
"""
    path.write_text(text.strip() + "\n", encoding="utf-8")
    return path


def build_clinical_field_notes() -> Path:
    path = DATA_DIR / "clinical_field_notes.txt"
    text = """BIOMEDICAL FIELD INSPECTION LOG — WEEK 32 (2026-08-05)

[Entry 1] Cedarview Clinic — Exam Wing B
Checked Infusion Pump serial IP-44109 on 2026-08-04. Flow-rate test showed +0.4% variance (within +/-2.0% tolerance).
Battery health 94%. Status: PASS. Next routine inspection scheduled for 2027-02-04.

[Entry 2] Harborline Outpatient — Cold Storage Room 2
Inspected Cold-Chain Logger serial CC-77215 on 2026-08-04. Probe drifted +1.9C above reference bath at 4.0C
(exceeds +/-0.5C threshold). Status: CALIBRATION_DUE. Technician note: swap cartridge before Friday reagent delivery.

[Entry 3] Pinecrest Diagnostics — Urgent Care Bay 4
Evaluated Portable Ventilator serial PV-90312 on 2026-08-05. Pressure relief valve stuck during 40 cmH2O stress test;
alarm speaker intermittent. Status: OUT_OF_SERVICE. Tagged red and pulled from floor; escalate to Boreal Surgical RMA desk
(555-0192) for priority replacement by 2026-08-08.
"""
    path.write_text(text.strip() + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    p1 = build_supplier_contract_pdf()
    p2 = build_procurement_email_thread()
    p3 = build_clinical_field_notes()
    print(f"Generated corpus:\n  - {p1}\n  - {p2}\n  - {p3}")
