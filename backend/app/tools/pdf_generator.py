"""
Kisan Voice — PDF generator using reportlab.
Generates a scheme application preparation sheet + doc checklist.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.models.farmer import ToolResult
from app.ws.event_bus import event_bus

logger = logging.getLogger(__name__)


async def generate_scheme_pdf(
    scheme: str,
    profile: dict[str, Any],
    answers: dict[str, Any],
) -> ToolResult:
    """
    Generate a scheme application preparation PDF using reportlab.
    Returns {file_path, checklist, size_bytes}.
    """
    settings = get_settings()
    now_str = datetime.now(timezone.utc).isoformat()

    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import cm
        from reportlab.lib import colors
        from reportlab.platypus import (
            SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
        )

        # Ensure output dir exists
        os.makedirs(settings.PDF_OUTPUT_DIR, exist_ok=True)

        phone = profile.get("phone", "unknown").replace("+", "").replace(" ", "")
        date_str = datetime.now().strftime("%Y%m%d")
        filename = f"{scheme.replace('-','_')}_{phone}_{date_str}.pdf"
        file_path = str(Path(settings.PDF_OUTPUT_DIR) / filename)

        doc = SimpleDocTemplate(
            file_path,
            pagesize=A4,
            rightMargin=2 * cm,
            leftMargin=2 * cm,
            topMargin=2 * cm,
            bottomMargin=2 * cm,
        )
        styles = getSampleStyleSheet()
        story = []

        # Header
        story.append(Paragraph("🌾 Kisan Voice — Scheme Application Helper", styles["Title"]))
        story.append(Paragraph("This is a preparation sheet, NOT an official application.", styles["Italic"]))
        story.append(Paragraph("Please take this to your nearest CSC or bank to apply.", styles["Normal"]))
        story.append(HRFlowable(width="100%", thickness=1, color=colors.grey))
        story.append(Spacer(1, 0.3 * cm))

        # Scheme info
        story.append(Paragraph(f"<b>Scheme: {scheme}</b>", styles["Heading2"]))
        story.append(Spacer(1, 0.2 * cm))

        # Farmer profile table
        farmer_data = [
            ["Field", "Value"],
            ["Name", profile.get("name", "—")],
            ["Phone", profile.get("phone", "—")],
            ["Village", profile.get("village", "—")],
            ["District", profile.get("district", "—")],
            ["State", profile.get("state", "—")],
            ["Land Size", f"{answers.get('land_size', profile.get('land_size', '—'))} {answers.get('land_unit', profile.get('land_unit', 'acre'))}"],
            ["Crop", answers.get("crop", "—")],
            ["Bank-Aadhaar Linked", "Yes" if answers.get("bank_aadhaar_linked") else "No"],
        ]

        farmer_table = Table(farmer_data, colWidths=[5 * cm, 10 * cm])
        farmer_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2d5a27")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 10),
            ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#f9f9f9")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f0f8e8")]),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("PADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(farmer_table)
        story.append(Spacer(1, 0.4 * cm))

        # Benefit summary
        benefit_map = {
            "PM-KISAN": "₹6,000 per year in 3 installments of ₹2,000",
            "PMFBY": "Crop insurance — premium 2% (kharif) / 1.5% (rabi)",
            "KCC": "Revolving credit up to ₹3,00,000 at 4% interest p.a.",
            "RythuSiri": "₹5,000 per year in 2 installments (Karnataka only)",
        }
        benefit = benefit_map.get(scheme, "See scheme website for benefit details")
        story.append(Paragraph(f"<b>Benefit:</b> {benefit}", styles["Normal"]))
        story.append(Spacer(1, 0.3 * cm))

        # Document checklist
        doc_map = {
            "PM-KISAN": [
                "☐ Aadhaar card (photocopy + original for verification)",
                "☐ Land ownership document (Pahani/RTC/Khasra)",
                "☐ Bank passbook (Aadhaar-linked account)",
                "☐ Passport-size photograph (2 copies)",
            ],
            "PMFBY": [
                "☐ Aadhaar card",
                "☐ Land records (Pahani/Khasra/RTC)",
                "☐ Sowing certificate (from Patwari/Gram Panchayat)",
                "☐ Bank passbook",
            ],
            "KCC": [
                "☐ Aadhaar card",
                "☐ Land ownership or tenancy document",
                "☐ Passport-size photograph (2 copies)",
                "☐ KCC application form (available at bank)",
            ],
            "RythuSiri": [
                "☐ Aadhaar card",
                "☐ RTC (Record of Rights, Tenancy and Crops)",
                "☐ Bank passbook (Aadhaar-linked)",
                "☐ Farmer registration certificate (Raita Samparka Kendra)",
            ],
        }
        checklist = doc_map.get(scheme, ["☐ Check scheme website for required documents"])
        story.append(Paragraph("<b>Required Documents Checklist:</b>", styles["Heading3"]))
        for item in checklist:
            story.append(Paragraph(item, styles["Normal"]))
        story.append(Spacer(1, 0.3 * cm))

        # Where to apply
        apply_map = {
            "PM-KISAN": "Nearest Common Service Centre (CSC) or pmkisan.gov.in",
            "PMFBY": "Nearest bank branch or insurance company office",
            "KCC": "Nearest bank branch (SBI, cooperative bank, or any NABARD-approved bank)",
            "RythuSiri": "Raita Samparka Kendra (RSK) in your taluk",
        }
        story.append(Paragraph(f"<b>Where to Apply:</b> {apply_map.get(scheme,'')}", styles["Normal"]))
        story.append(Spacer(1, 0.3 * cm))

        # Footer
        story.append(HRFlowable(width="100%", thickness=0.5, color=colors.grey))
        story.append(Paragraph(
            f"Generated by Kisan Voice on {datetime.now().strftime('%d-%m-%Y')} | "
            "This is a preparation aid, not an official document.",
            styles["Italic"],
        ))

        doc.build(story)

        file_size = Path(file_path).stat().st_size

        result_data = {
            "file_path": file_path,
            "filename": filename,
            "checklist": [item.lstrip("☐ ") for item in checklist],
            "size_bytes": file_size,
        }

        await event_bus.broadcast(
            "tool_called",
            {
                "tool": "generate_scheme_pdf",
                "params": {"scheme": scheme, "farmer": profile.get("name")},
                "source": "reportlab PDF generator",
                "as_of": now_str,
                "result": {"filename": filename, "size_bytes": file_size},
                "ok": True,
            },
        )

        return ToolResult(ok=True, data=result_data, source="reportlab PDF generator", as_of=now_str)

    except Exception as exc:
        logger.exception("PDF generation failed for scheme=%s", scheme)
        return ToolResult(ok=False, data={"error": str(exc)}, source="reportlab PDF generator", as_of=now_str)
