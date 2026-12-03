"""
HAL-Prescribed Excel Comparative Statement Generator.
Produces an .xlsx workbook matching the HAL Technical Evaluation Statement format,
including an extra Remarks column next to each vendor, final technical acceptability
verdict, Section B Technical Recommendation, and TEC sign-off footer.
"""

from __future__ import annotations

import io
from dataclasses import asdict, is_dataclass
from typing import Any
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from evaluator import ComparativeStatement


THIN_SIDE = Side(border_style="thin", color="334155")
MED_SIDE = Side(border_style="medium", color="1E293B")
CELL_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)
HEADER_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=MED_SIDE, bottom=MED_SIDE)

FILL_TITLE = PatternFill("solid", fgColor="1E3A5F")
FILL_META = PatternFill("solid", fgColor="E2E8F0")
FILL_SUBHEADER = PatternFill("solid", fgColor="CBD5E1")
FILL_COL_HEADER = PatternFill("solid", fgColor="F1F5F9")
FILL_ZEBRA = PatternFill("solid", fgColor="F8FAFC")

FILL_GREEN = PatternFill("solid", fgColor="DCFCE7")
FONT_GREEN = Font(name="Calibri", size=10, bold=True, color="166534")

FILL_RED = PatternFill("solid", fgColor="FEE2E2")
FONT_RED = Font(name="Calibri", size=10, bold=True, color="991B1B")

FILL_AMBER = PatternFill("solid", fgColor="FEF3C7")
FONT_AMBER = Font(name="Calibri", size=10, bold=True, color="92400E")

FONT_TITLE = Font(name="Calibri", size=13, bold=True, color="FFFFFF")
FONT_BOLD = Font(name="Calibri", size=10, bold=True, color="0F172A")
FONT_REG = Font(name="Calibri", size=10, bold=False, color="0F172A")


def _style_range(ws, min_col: int, min_row: int, max_col: int, max_row: int,
                 font=None, fill=None, border=None, alignment=None):
    for row in ws.iter_rows(min_row=min_row, max_row=max_row, min_col=min_col, max_col=max_col):
        for cell in row:
            if font:
                cell.font = font
            if fill:
                cell.fill = fill
            if border:
                cell.border = border
            if alignment:
                cell.alignment = alignment


def generate_hal_excel(stmt: ComparativeStatement | dict[str, Any]) -> bytes:
    """Generate the HAL-prescribed Comparative Statement Excel file and return raw bytes."""
    data = asdict(stmt) if is_dataclass(stmt) else stmt
    vendors = data.get("vendors", [])
    rows = data.get("rows", [])

    wb = Workbook()
    ws = wb.active
    ws.title = "Comparative Statement"
    ws.views.sheetView[0].showGridLines = True

    num_vendors = len(vendors)
    # Fixed columns: 1=Sl. No., 2=PART NUMBER, 3=DESCRIPTION, 4=ESSENTIAL/DESIRABLE
    fixed_cols = 4
    total_cols = fixed_cols + (num_vendors * 2)

    # Row 1: Main Title
    tender_no = data.get("tender_no", "UNKNOWN-TENDER")
    tender_name = data.get("tender_name", "")
    title_suffix = f"{tender_no} — {tender_name}" if tender_name else tender_no
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=total_cols)
    ws.cell(1, 1, f"TECHNICAL EVALUATION STATEMENT AND RECOMMENDATION FOR {title_suffix}")
    _style_range(
        ws, 1, 1, total_cols, 1,
        font=FONT_TITLE, fill=FILL_TITLE, border=CELL_BORDER,
        alignment=Alignment(horizontal="center", vertical="center", wrap_text=True),
    )
    ws.row_dimensions[1].height = 28

    # Row 2: Tender / Part Metadata
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=total_cols)
    meta_parts = [
        f"Tender / Enquiry No.: {tender_no}",
        f"Part Number: {data.get('part_number', '-')}",
        f"Description: {data.get('product_description', '-')}",
        f"Quantity: {data.get('quantity', '-')}",
        f"Spec Rev: {data.get('spec_revision', '-')}",
    ]
    if data.get("department"):
        meta_parts.append(f"Dept: {data['department']}")
    if data.get("evaluation_date"):
        meta_parts.append(f"Date: {data['evaluation_date']}")
    if data.get("evaluated_by"):
        meta_parts.append(f"TEC Member: {data['evaluated_by']}")
    meta_text = "   |   ".join(meta_parts)
    ws.cell(2, 1, meta_text)
    _style_range(
        ws, 1, 2, total_cols, 2,
        font=FONT_BOLD, fill=FILL_META, border=CELL_BORDER,
        alignment=Alignment(horizontal="left", vertical="center", wrap_text=True),
    )
    ws.row_dimensions[2].height = 22

    # Row 3: Section A Header ("A) AS PER RFQ" | "VENDORS RESPONSE")
    ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=fixed_cols)
    ws.cell(3, 1, "A) AS PER RFQ")
    _style_range(
        ws, 1, 3, fixed_cols, 3,
        font=FONT_BOLD, fill=FILL_SUBHEADER, border=HEADER_BORDER,
        alignment=Alignment(horizontal="left", vertical="center"),
    )

    if num_vendors > 0:
        ws.merge_cells(start_row=3, start_column=fixed_cols + 1, end_row=3, end_column=total_cols)
        ws.cell(3, fixed_cols + 1, "VENDORS RESPONSE")
        _style_range(
            ws, fixed_cols + 1, 3, total_cols, 3,
            font=FONT_BOLD, fill=FILL_SUBHEADER, border=HEADER_BORDER,
            alignment=Alignment(horizontal="center", vertical="center"),
        )
    ws.row_dimensions[3].height = 22

    # Row 4: Column Headers
    headers = ["Sl. No.", "PART NUMBER", "DESCRIPTION / TECHNICAL SPECIFICATION", "ESSENTIAL / DESIRABLE"]
    for idx, text in enumerate(headers, start=1):
        ws.cell(4, idx, text)

    for v_idx, v in enumerate(vendors):
        c_col = fixed_cols + 1 + (v_idx * 2)
        r_col = c_col + 1
        ws.cell(4, c_col, f"{v['vendor_name']}\n({v['vendor_code']})")
        ws.cell(4, r_col, "Remarks")

    _style_range(
        ws, 1, 4, total_cols, 4,
        font=FONT_BOLD, fill=FILL_COL_HEADER, border=HEADER_BORDER,
        alignment=Alignment(horizontal="center", vertical="center", wrap_text=True),
    )
    ws.row_dimensions[4].height = 34

    # Rows 5..N: Specification Rows
    cur_row = 5
    for idx, spec_row in enumerate(rows):
        row_fill = FILL_ZEBRA if idx % 2 == 1 else None
        ws.cell(cur_row, 1, spec_row["sl_no"])
        ws.cell(cur_row, 2, spec_row["part_number"])
        ws.cell(cur_row, 3, spec_row["technical_spec"])
        ws.cell(cur_row, 4, spec_row["essential_desirable"])

        _style_range(
            ws, 1, cur_row, 4, cur_row,
            font=FONT_REG, fill=row_fill, border=CELL_BORDER,
            alignment=Alignment(horizontal="center", vertical="center", wrap_text=True),
        )
        ws.cell(cur_row, 3).alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

        max_lines = max(1, len(spec_row["technical_spec"]) // 48 + 1)

        for v_idx, v in enumerate(vendors):
            c_col = fixed_cols + 1 + (v_idx * 2)
            r_col = c_col + 1
            resp = spec_row["vendor_responses"].get(v["vendor_code"], {"compliance": "Not Specified", "remarks": ""})
            comp = resp["compliance"]
            rem = resp["remarks"]

            c_cell = ws.cell(cur_row, c_col, comp)
            r_cell = ws.cell(cur_row, r_col, rem if rem else "-")

            c_cell.border = CELL_BORDER
            r_cell.border = CELL_BORDER
            c_cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            r_cell.alignment = Alignment(horizontal="left" if rem else "center", vertical="center", wrap_text=True)

            comp_l = comp.lower()
            if comp_l in ("complied", "will provide"):
                c_cell.fill = FILL_GREEN
                c_cell.font = FONT_GREEN
            elif comp_l in ("not complied", "will not provide"):
                c_cell.fill = FILL_RED
                c_cell.font = FONT_RED
            else:
                c_cell.fill = FILL_AMBER
                c_cell.font = FONT_AMBER

            if rem:
                r_cell.fill = FILL_AMBER
                r_cell.font = FONT_REG
                max_lines = max(max_lines, len(rem) // 26 + 1)
            else:
                if row_fill:
                    r_cell.fill = row_fill
                r_cell.font = FONT_REG

        ws.row_dimensions[cur_row].height = max(24, min(110, max_lines * 15))
        cur_row += 1

    # Summary Row: OFFER IS TECHNICALLY
    ws.merge_cells(start_row=cur_row, start_column=1, end_row=cur_row, end_column=fixed_cols)
    ws.cell(cur_row, 1, "OFFER IS TECHNICALLY")
    _style_range(
        ws, 1, cur_row, fixed_cols, cur_row,
        font=FONT_BOLD, fill=FILL_SUBHEADER, border=HEADER_BORDER,
        alignment=Alignment(horizontal="right", vertical="center"),
    )

    for v_idx, v in enumerate(vendors):
        c_col = fixed_cols + 1 + (v_idx * 2)
        r_col = c_col + 1
        c_cell = ws.cell(cur_row, c_col, v["final_status"])
        reason = v["summary_reason"]
        if v.get("automatic_status") == "Review Required" and v["final_status"] != "Review Required":
            reason += f"\nTEC decision: {v['final_status']}"
        r_cell = ws.cell(cur_row, r_col, reason)

        c_cell.border = HEADER_BORDER
        r_cell.border = HEADER_BORDER
        c_cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        r_cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

        if v["final_status"] == "Acceptable":
            c_cell.fill = FILL_GREEN
            c_cell.font = FONT_GREEN
            r_cell.fill = FILL_GREEN
            r_cell.font = FONT_REG
        elif v["final_status"] == "Not Acceptable":
            c_cell.fill = FILL_RED
            c_cell.font = FONT_RED
            r_cell.fill = FILL_RED
            r_cell.font = FONT_REG
        else:
            c_cell.fill = FILL_AMBER
            c_cell.font = FONT_AMBER
            r_cell.fill = FILL_AMBER
            r_cell.font = FONT_REG

    ws.row_dimensions[cur_row].height = 30
    cur_row += 2  # Spacer row

    # Section B: TECHNICAL RECOMMENDATION
    ws.merge_cells(start_row=cur_row, start_column=1, end_row=cur_row, end_column=total_cols)
    ws.cell(cur_row, 1, "B) TECHNICAL RECOMMENDATION:")
    _style_range(
        ws, 1, cur_row, total_cols, cur_row,
        font=FONT_BOLD, fill=FILL_SUBHEADER, border=HEADER_BORDER,
        alignment=Alignment(horizontal="left", vertical="center"),
    )
    ws.row_dimensions[cur_row].height = 22
    cur_row += 1

    def _add_rec_row(label: str, value: str):
        nonlocal cur_row
        ws.merge_cells(start_row=cur_row, start_column=1, end_row=cur_row, end_column=3)
        ws.cell(cur_row, 1, label)
        _style_range(
            ws, 1, cur_row, 3, cur_row,
            font=FONT_BOLD, fill=FILL_COL_HEADER, border=CELL_BORDER,
            alignment=Alignment(horizontal="left", vertical="center", wrap_text=True),
        )
        ws.merge_cells(start_row=cur_row, start_column=4, end_row=cur_row, end_column=total_cols)
        ws.cell(cur_row, 4, value)
        _style_range(
            ws, 4, cur_row, total_cols, cur_row,
            font=FONT_REG, border=CELL_BORDER,
            alignment=Alignment(horizontal="left", vertical="center", wrap_text=True),
        )
        ws.row_dimensions[cur_row].height = max(20, (len(value) // 70 + 1) * 15)
        cur_row += 1

    rejected_offers = data.get("rejected_offers", [])
    accepted_offers = data.get("accepted_offers", [])
    review_required_offers = data.get("review_required_offers", [])
    single_offer_case = data.get("single_offer_case", "NIL")

    rej_vendors = ", ".join(r["vendor"] for r in rejected_offers) if rejected_offers else "NIL"
    rej_reasons = "; ".join(f"{r['vendor']}: {r['reason']}" for r in rejected_offers) if rejected_offers else "NIL"
    acc_vendors = ", ".join(accepted_offers) if accepted_offers else "NIL"
    rev_vendors = "; ".join(f"{r['vendor']}: {r['reason']}" for r in review_required_offers) if review_required_offers else "NIL"

    _add_rec_row("i.   REJECTED OFFERS - VENDOR :", rej_vendors)
    _add_rec_row("     REASONS :", rej_reasons)
    _add_rec_row("ii.  ACCEPTED OFFERS - VENDOR :", acc_vendors)
    _add_rec_row("iii. REVIEW REQUIRED - VENDOR :", rev_vendors)
    _add_rec_row("iv.  SINGLE OFFER CASE :", single_offer_case)
    if data.get("tec_notes"):
        _add_rec_row("v.   TEC REMARKS / NOTES :", data["tec_notes"])

    cur_row += 1

    # Sign-off Footer (matching Page 2 of HAL PDF)
    sign_labels = [
        "Signature of Members of Technical Evaluation Committee",
        "USER DEPARTMENT",
        "DGM(PROJECTS)",
        "DGM(Q)",
        "AGM(LCA)",
    ]
    # Distribute sign-off columns evenly across total_cols
    col_span = max(1, total_cols // len(sign_labels))
    start_c = 1
    for i, lbl in enumerate(sign_labels):
        end_c = total_cols if i == len(sign_labels) - 1 else min(total_cols, start_c + col_span - 1)
        if start_c <= total_cols:
            if end_c > start_c:
                ws.merge_cells(start_row=cur_row, start_column=start_c, end_row=cur_row, end_column=end_c)
            ws.cell(cur_row, start_c, lbl)
            _style_range(
                ws, start_c, cur_row, end_c, cur_row,
                font=FONT_BOLD, fill=FILL_COL_HEADER, border=CELL_BORDER,
                alignment=Alignment(horizontal="center", vertical="bottom", wrap_text=True),
            )
            start_c = end_c + 1
    ws.row_dimensions[cur_row].height = 48

    # Column widths
    ws.column_dimensions["A"].width = 8
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["C"].width = 46
    ws.column_dimensions["D"].width = 18
    for v_idx in range(num_vendors):
        c_letter = get_column_letter(fixed_cols + 1 + (v_idx * 2))
        r_letter = get_column_letter(fixed_cols + 2 + (v_idx * 2))
        ws.column_dimensions[c_letter].width = 20
        ws.column_dimensions[r_letter].width = 30

    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    # All cells in this layout contain labels or submitted text, including vendor remarks.
    for row in ws.iter_rows():
        for cell in row:
            if cell.data_type in ("f", "e"):
                cell.data_type = "s"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()
