"""
Evaluation Engine for HAL Technical Evaluation Committee (TEC) Comparative Statement.
Applies compliance rules across all uploaded vendor forms and builds a unified
comparative statement dataset.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pdf_extractor import VendorFormData


@dataclass
class VendorEvaluation:
    vendor_code: str          # S1, S2, S3...
    vendor_name: str
    filename: str
    final_status: str         # "Acceptable" | "Not Acceptable" | "Review Required"
    summary_reason: str
    non_complied_specs: list[str] = field(default_factory=list)
    query_specs: list[str] = field(default_factory=list)
    extraction_notes: list[str] = field(default_factory=list)


@dataclass
class ComparativeRow:
    sl_no: str
    part_number: str
    technical_spec: str
    essential_desirable: str
    # Keyed by vendor_code -> {"compliance": str, "remarks": str}
    vendor_responses: dict[str, dict[str, str]] = field(default_factory=dict)


@dataclass
class ComparativeStatement:
    tender_no: str
    part_number: str
    product_description: str
    quantity: str
    spec_revision: str
    vendors: list[VendorEvaluation]
    rows: list[ComparativeRow]
    rejected_offers: list[dict[str, str]]       # [{"vendor": ..., "reason": ...}]
    accepted_offers: list[str]
    review_required_offers: list[dict[str, str]]
    single_offer_case: str                      # "NIL" or "YES (<vendor>)"


def evaluate_vendor(vendor: VendorFormData, vendor_code: str) -> VendorEvaluation:
    """
    Evaluate a single vendor against the 3 HAL TEC conditions:
    1. All complied & no queries -> Acceptable
    2. At least one Not Complied -> Not Acceptable
    3. Any query/remark against a tech spec (with no Not Complied) -> Review Required
    """
    non_complied: list[str] = []
    query_specs: list[str] = []
    has_unspecified = False

    for spec in vendor.specs:
        comp = spec.compliance.strip().lower()
        if comp == "not complied":
            non_complied.append(f"Sl. No. {spec.sl_no}")
        elif comp != "complied":
            has_unspecified = True

        if spec.remarks.strip():
            query_specs.append(f"Sl. No. {spec.sl_no}")

    if non_complied:
        final_status = "Not Acceptable"
        reason = f"Not Complied on {', '.join(non_complied)}"
        if query_specs:
            reason += f"; Query/Remark on {', '.join(query_specs)}"
    elif query_specs:
        final_status = "Review Required"
        reason = f"Query/Remark on {', '.join(query_specs)}"
    elif has_unspecified or not vendor.specs:
        final_status = "Review Required"
        reason = "Incomplete compliance data"
    else:
        final_status = "Acceptable"
        reason = "All technical specifications complied"

    return VendorEvaluation(
        vendor_code=vendor_code,
        vendor_name=vendor.vendor_name,
        filename=vendor.filename,
        final_status=final_status,
        summary_reason=reason,
        non_complied_specs=non_complied,
        query_specs=query_specs,
        extraction_notes=vendor.extraction_notes,
    )


def build_comparative_statement(vendor_forms: list[VendorFormData]) -> ComparativeStatement:
    """Merge multiple vendor form extractions into a single HAL Comparative Statement."""
    if not vendor_forms:
        raise ValueError("No vendor forms provided.")

    # Pick tender metadata from the first form that has non-empty values
    tender_no = next((v.tender_no for v in vendor_forms if v.tender_no and v.tender_no != "UNKNOWN-TENDER"), "UNKNOWN-TENDER")
    part_number = next((v.part_number for v in vendor_forms if v.part_number), "-")
    product_description = next((v.product_description for v in vendor_forms if v.product_description), "-")
    quantity = next((v.quantity for v in vendor_forms if v.quantity), "-")
    spec_revision = next((v.spec_revision for v in vendor_forms if v.spec_revision), "-")

    vendors: list[VendorEvaluation] = []
    for idx, vf in enumerate(vendor_forms, start=1):
        code = f"S{idx}"
        vendors.append(evaluate_vendor(vf, code))

    # Build unified list of spec rows (preserving order from first vendor, adding any extra sl_no if present)
    spec_order: list[tuple[str, str, str]] = []
    seen_sl: set[str] = set()
    for vf in vendor_forms:
        for sp in vf.specs:
            if sp.sl_no not in seen_sl:
                seen_sl.add(sp.sl_no)
                spec_order.append((sp.sl_no, sp.technical_spec, sp.essential_desirable))

    rows: list[ComparativeRow] = []
    for sl_no, tech_spec, ed in spec_order:
        row = ComparativeRow(
            sl_no=sl_no,
            part_number=part_number,
            technical_spec=tech_spec,
            essential_desirable=ed,
        )
        for idx, vf in enumerate(vendor_forms, start=1):
            code = f"S{idx}"
            match = next((s for s in vf.specs if s.sl_no == sl_no), None)
            if match:
                row.vendor_responses[code] = {
                    "compliance": match.compliance,
                    "remarks": match.remarks,
                }
            else:
                row.vendor_responses[code] = {
                    "compliance": "Not Specified",
                    "remarks": "",
                }
        rows.append(row)

    rejected_offers = [
        {"vendor": f"{v.vendor_name} ({v.vendor_code})", "reason": v.summary_reason}
        for v in vendors
        if v.final_status == "Not Acceptable"
    ]
    accepted_offers = [
        f"{v.vendor_name} ({v.vendor_code})"
        for v in vendors
        if v.final_status == "Acceptable"
    ]
    review_required_offers = [
        {"vendor": f"{v.vendor_name} ({v.vendor_code})", "reason": v.summary_reason}
        for v in vendors
        if v.final_status == "Review Required"
    ]

    single_offer_case = f"YES ({accepted_offers[0]})" if len(accepted_offers) == 1 and len(vendors) > 1 else "NIL"

    return ComparativeStatement(
        tender_no=tender_no,
        part_number=part_number,
        product_description=product_description,
        quantity=quantity,
        spec_revision=spec_revision,
        vendors=vendors,
        rows=rows,
        rejected_offers=rejected_offers,
        accepted_offers=accepted_offers,
        review_required_offers=review_required_offers,
        single_offer_case=single_offer_case,
    )
