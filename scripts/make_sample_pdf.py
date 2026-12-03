"""Generate sample_case/D05_bank_transfer_note.pdf (reproducible, synthetic).

Run: uv run python scripts/make_sample_pdf.py

reportlab embeds a creation timestamp by default; `invariant=1` fixes it so the bytes are
reproducible. All parties are fictional.
"""

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

OUT = Path(__file__).resolve().parent.parent / "sample_case" / "D05_bank_transfer_note.pdf"

LINES = [
    ("Harbourline Bank plc", 16),
    ("PAYMENT ADVICE - CHAPS", 12),
    ("", 10),
    ("Status: EXECUTED", 10),
    ("Execution date: 14/03/2024", 10),
    ("Value date: 14/03/2024", 10),
    ("", 10),
    ("Debit account: Brightwater Holdings Ltd - Operating account", 10),
    ("Beneficiary: Kestrel Trading Ltd (BVI)", 10),
    ("Beneficiary bank: offshore correspondent, details held on file", 10),
    ("Amount: GBP 2,400,000.00", 10),
    ("Payment reference: Kestrel project fee - milestone per agreement", 10),
    ("", 10),
    ("Authorised by: two signatories on the Brightwater mandate.", 10),
    ("Instruction received by the bank in writing prior to execution.", 10),
    ("", 10),
    ("Charges: GBP 35.00 (CHAPS fee), debited separately to the operating account.", 10),
    ("Screening: the payment passed the bank's routine sanctions and fraud checks.", 10),
    ("Account position: the operating account remained within its agreed limits.", 10),
    ("Settlement: funds were released to the beneficiary's correspondent bank on the", 10),
    ("execution date shown above; onward credit times depend on the receiving bank.", 10),
    ("Record: a copy of the signed instruction is retained by Harbourline Bank plc.", 10),
    ("Queries: contact your relationship manager at Harbourline Bank plc within 30 days.", 10),
    ("", 10),
    ("This advice is issued for the account holder's records. Please retain it.", 9),
    ("Harbourline Bank plc is a fictional institution used for testing.", 9),
]


def build(out: Path = OUT) -> Path:
    """Write the PDF and return its path."""
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas = Canvas(str(out), pagesize=A4, invariant=1)
    canvas.setTitle("Payment advice D05")
    y = 800
    for text, size in LINES:
        canvas.setFont("Helvetica", size)
        canvas.drawString(60, y, text)
        y -= size + 8
    canvas.save()
    return out


if __name__ == "__main__":
    build()
