"""
PDF Form Extractor for HAL Technical Specification & Vendor Compliance fillable PDFs.
Supports AcroForm fillable fields (text, dropdown/combobox, checkbox) with spatial
table matching, plus fallback text/table parsing for flattened PDFs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import pymupdf as fitz


@dataclass
class SpecResponse:
    sl_no: str
    technical_spec: str
    essential_desirable: str
    compliance: str
    remarks: str


@dataclass
class VendorFormData:
    filename: str
    tender_no: str = ""
    part_number: str = ""
    product_description: str = ""
    quantity: str = ""
    spec_revision: str = ""
    vendor_name: str = ""
    specs: list[SpecResponse] = field(default_factory=list)
    extraction_notes: list[str] = field(default_factory=list)


def _clean(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", str(text)).strip()


def _normalize_compliance(raw: str) -> str:
    val = _clean(raw).lower()
    if not val:
        return "Not Specified"
    if "not complied" in val or "not_complied" in val or "non-complied" in val or val in {"no", "nc", "n"}:
        return "Not Complied"
    if "complied" in val or "comply" in val or val in {"yes", "c", "y"}:
        return "Complied"
    return _clean(raw)


def _get_visual_lines(doc: fitz.Document) -> list[str]:
    """Group PDF text spans by vertical y-coordinate so two-column label/value rows stay on the same line."""
    visual_lines: list[str] = []
    for page in doc:
        words = page.get_text("words")  # (x0, y0, x1, y1, word, block_no, line_no, word_no)
        if not words:
            continue
        # Bucket words by rounded y0 (tolerance ~4pt)
        words.sort(key=lambda w: (round(w[1] / 4.0) * 4, w[0]))
        current_y = round(words[0][1] / 4.0) * 4
        current_row: list[tuple[float, str]] = []
        for w in words:
            wy = round(w[1] / 4.0) * 4
            if abs(wy - current_y) > 4:
                current_row.sort(key=lambda item: item[0])
                line_str = " ".join(item[1] for item in current_row).strip()
                if line_str:
                    visual_lines.append(line_str)
                current_y = wy
                current_row = [(w[0], w[4])]
            else:
                current_row.append((w[0], w[4]))
        if current_row:
            current_row.sort(key=lambda item: item[0])
            line_str = " ".join(item[1] for item in current_row).strip()
            if line_str:
                visual_lines.append(line_str)
    return visual_lines


def _extract_header_metadata(lines: list[str]) -> dict[str, str]:
    """Extract Tender/Enquiry No., Part number, Product description, Quantity, Spec revision, Vendor name from visual lines."""
    meta: dict[str, str] = {}

    patterns = {
        "tender_no": [
            r"Tender\s*/?\s*Enquiry\s*No\.?\s*[:\-]?\s*(.+)",
            r"Tender\s*No\.?\s*[:\-]?\s*(.+)",
            r"Enquiry\s*No\.?\s*[:\-]?\s*(.+)",
            r"RFQ\s*No\.?\s*[:\-]?\s*(.+)",
        ],
        "part_number": [
            r"Part\s*[Nn]umber\s*[:\-]?\s*(.+)",
            r"Part\s*No\.?\s*[:\-]?\s*(.+)",
        ],
        "product_description": [
            r"Product\s*[Dd]escription\s*[:\-]?\s*(.+)",
            r"Item\s*[Dd]escription\s*[:\-]?\s*(.+)",
        ],
        "quantity": [
            r"Quantity\s*[:\-]?\s*(.+)",
            r"Qty\.?\s*[:\-]?\s*(.+)",
        ],
        "spec_revision": [
            r"Specification\s*[Rr]evision\s*[:\-]?\s*(.+)",
            r"Spec\.?\s*Rev\.?\s*[:\-]?\s*(.+)",
        ],
        "vendor_name": [
            r"Vendor\s*/?\s*company\s*name\s*[:\-]\s*(.+)",
            r"Vendor\s*[Nn]ame\s*[:\-]\s*(.+)",
            r"Company\s*[Nn]ame\s*[:\-]\s*(.+)",
        ],
    }

    for i, line in enumerate(lines):
        for key, regex_list in patterns.items():
            if meta.get(key):
                continue
            for pat in regex_list:
                m = re.match(pat, line, flags=re.IGNORECASE)
                if m:
                    val = _clean(m.group(1))
                    # Sometimes PDF text extraction puts the label on one line and value on the next
                    if not val and i + 1 < len(lines):
                        val = _clean(lines[i + 1])
                    if val and not any(
                        re.match(p, val, flags=re.IGNORECASE)
                        for plist in patterns.values()
                        for p in plist
                    ):
                        meta[key] = val
                    break

    return meta


def _extract_widgets_by_page(doc: fitz.Document) -> list[dict[str, Any]]:
    """Collect all AcroForm widgets with their coordinates, field names, and values."""
    widgets: list[dict[str, Any]] = []
    for page_idx, page in enumerate(doc):
        for w in page.widgets():
            rect = w.rect
            val = w.field_value
            if isinstance(val, list):
                val = ", ".join(str(v) for v in val)
            widgets.append(
                {
                    "page": page_idx,
                    "name": _clean(w.field_name),
                    "label": _clean(getattr(w, "field_label", "")),
                    "type": w.field_type_string,
                    "value": _clean(val),
                    "x0": rect.x0,
                    "y0": rect.y0,
                    "x1": rect.x1,
                    "y1": rect.y1,
                    "yc": (rect.y0 + rect.y1) / 2.0,
                    "xc": (rect.x0 + rect.x1) / 2.0,
                }
            )
    widgets.sort(key=lambda w: (w["page"], round(w["yc"], 1), w["x0"]))
    return widgets


def _extract_spec_rows_from_tables(doc: fitz.Document) -> list[dict[str, Any]]:
    """
    Use PyMuPDF's table finder to locate specification rows and their vertical bounding boxes.
    Returns list of dicts with page, y0, y1, sl_no, technical_spec, essential_desirable, compliance_text, remarks_text.
    """
    rows: list[dict[str, Any]] = []
    for page_idx, page in enumerate(doc):
        try:
            tables = page.find_tables()
        except Exception:
            tables = []

        for table in tables:
            extracted = table.extract()
            if not extracted or len(extracted) < 2:
                continue

            # Identify if this is the Technical Specification table
            header_cells = [_clean(c).lower() for c in extracted[0]]
            header_joined = " | ".join(header_cells)
            if "technical specification" not in header_joined and "sl" not in header_joined:
                continue

            # Map column indices
            col_map: dict[str, int] = {}
            for idx, h in enumerate(header_cells):
                if "sl" in h:
                    col_map["sl_no"] = idx
                elif "technical" in h or "specification" in h or "description" in h:
                    col_map["spec"] = idx
                elif "essential" in h or "desirable" in h:
                    col_map["ed"] = idx
                elif "compliance" in h:
                    col_map["compliance"] = idx
                elif "remark" in h or "deviation" in h or "query" in h:
                    col_map["remarks"] = idx

            if "spec" not in col_map:
                continue

            table_rows_objs = getattr(table, "rows", [])
            for r_idx, row_cells in enumerate(extracted[1:], start=1):
                sl_no = _clean(row_cells[col_map["sl_no"]]) if "sl_no" in col_map and col_map["sl_no"] < len(row_cells) else str(r_idx)
                spec_text = _clean(row_cells[col_map["spec"]]) if col_map["spec"] < len(row_cells) else ""
                ed_text = _clean(row_cells[col_map["ed"]]) if "ed" in col_map and col_map["ed"] < len(row_cells) else ""
                comp_text = _clean(row_cells[col_map["compliance"]]) if "compliance" in col_map and col_map["compliance"] < len(row_cells) else ""
                rem_text = _clean(row_cells[col_map["remarks"]]) if "remarks" in col_map and col_map["remarks"] < len(row_cells) else ""

                if not spec_text and not sl_no:
                    continue

                y0, y1 = 0.0, 0.0
                if r_idx < len(table_rows_objs):
                    bbox = table_rows_objs[r_idx].bbox
                    y0, y1 = bbox[1], bbox[3]

                rows.append(
                    {
                        "page": page_idx,
                        "y0": y0,
                        "y1": y1,
                        "sl_no": sl_no or str(len(rows) + 1),
                        "technical_spec": spec_text,
                        "essential_desirable": ed_text or "Essential",
                        "compliance_text": comp_text,
                        "remarks_text": rem_text,
                    }
                )
    return rows


def extract_vendor_pdf(pdf_bytes: bytes, filename: str) -> VendorFormData:
    """Extract all relevant tender, vendor, compliance, and remark fields from a fillable PDF."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    visual_lines = _get_visual_lines(doc)
    meta = _extract_header_metadata(visual_lines)
    widgets = _extract_widgets_by_page(doc)
    table_rows = _extract_spec_rows_from_tables(doc)

    data = VendorFormData(
        filename=filename,
        tender_no=meta.get("tender_no", ""),
        part_number=meta.get("part_number", ""),
        product_description=meta.get("product_description", ""),
        quantity=meta.get("quantity", ""),
        spec_revision=meta.get("spec_revision", ""),
        vendor_name=meta.get("vendor_name", ""),
    )

    # 1. Check named widgets for header metadata if missing or overridden by form input
    for w in widgets:
        fname = w["name"].lower()
        val = w["value"]
        if not val:
            continue
        if any(k in fname for k in ("vendor", "company")):
            data.vendor_name = val
        elif any(k in fname for k in ("tender", "enquiry", "rfq")):
            data.tender_no = val
        elif "part" in fname:
            data.part_number = val
        elif "desc" in fname or "product" in fname:
            data.product_description = val
        elif "qty" in fname or "quantity" in fname:
            data.quantity = val
        elif "rev" in fname:
            data.spec_revision = val

    # 2. Spatial fallback for Vendor Name if still empty: find widget near "Vendor / company name" text
    if not data.vendor_name and widgets:
        for page_idx, page in enumerate(doc):
            hits = page.search_for("Vendor / company name") or page.search_for("Vendor name") or page.search_for("company name")
            if hits:
                anchor = hits[0]
                # Find widget on same page with closest vertical center and to the right
                candidates = [
                    w for w in widgets
                    if w["page"] == page_idx and abs(w["yc"] - (anchor.y0 + anchor.y1) / 2) < 25 and w["x0"] >= anchor.x0
                ]
                if candidates:
                    candidates.sort(key=lambda w: w["x0"])
                    if candidates[0]["value"]:
                        data.vendor_name = candidates[0]["value"]
                        break

    # 3. Match widgets to specification table rows
    if table_rows:
        for row in table_rows:
            row_widgets = [
                w for w in widgets
                if w["page"] == row["page"] and (row["y0"] - 8) <= w["yc"] <= (row["y1"] + 8)
            ]
            # Sort left to right: compliance column is left of remarks column
            row_widgets.sort(key=lambda w: w["x0"])

            comp_val = ""
            rem_val = ""

            # Prefer explicit field names if present
            for w in row_widgets:
                fname = w["name"].lower()
                if "comp" in fname or "status" in fname:
                    comp_val = w["value"]
                elif "rem" in fname or "dev" in fname or "query" in fname:
                    rem_val = w["value"]

            # Otherwise use left-to-right spatial order inside the row
            if not comp_val and len(row_widgets) >= 1:
                comp_val = row_widgets[0]["value"]
            if not rem_val and len(row_widgets) >= 2:
                rem_val = row_widgets[1]["value"]

            # Fallback to text inside table cells (for flattened PDFs)
            if not comp_val:
                comp_val = row["compliance_text"]
            if not rem_val:
                rem_val = row["remarks_text"]

            data.specs.append(
                SpecResponse(
                    sl_no=row["sl_no"],
                    technical_spec=row["technical_spec"],
                    essential_desirable=row["essential_desirable"],
                    compliance=_normalize_compliance(comp_val),
                    remarks=_clean(rem_val),
                )
            )
    else:
        # Fallback if PyMuPDF table detection didn't find a table: group widgets by y-coordinate
        data.extraction_notes.append("Table structure not detected via borders; used widget grouping.")
        comp_widgets = [w for w in widgets if "comp" in w["name"].lower()]
        rem_widgets = [w for w in widgets if any(k in w["name"].lower() for k in ("rem", "dev", "query"))]
        for idx, cw in enumerate(comp_widgets, start=1):
            rem = rem_widgets[idx - 1]["value"] if idx - 1 < len(rem_widgets) else ""
            data.specs.append(
                SpecResponse(
                    sl_no=str(idx),
                    technical_spec=f"Specification {idx}",
                    essential_desirable="Essential",
                    compliance=_normalize_compliance(cw["value"]),
                    remarks=_clean(rem),
                )
            )

    if not data.vendor_name:
        # Derive readable fallback from filename
        base = re.sub(r"\.pdf$", "", filename, flags=re.IGNORECASE)
        data.vendor_name = base.replace("_", " ").strip()
        data.extraction_notes.append("Vendor name not found in form; derived from filename.")

    if not data.tender_no:
        data.tender_no = "UNKNOWN-TENDER"
        data.extraction_notes.append("Tender / Enquiry No. not found in form.")

    doc.close()
    return data
