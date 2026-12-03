"""Read TEC PDF submissions and prepare the reviewed HAL workbook dataset."""
import base64
import io
import re
from dataclasses import asdict
from datetime import date

from pypdf import PdfReader
from evaluator import build_comparative_statement
from pdf_extractor import SpecResponse, VendorFormData, extract_vendor_pdf

REVIEW = "Review Required"
ACCEPT = "Acceptable"
REJECT = "Not Acceptable"


def read_submission(upload):
    if not isinstance(upload, dict) or not isinstance(upload.get("name"), str):
        raise ValueError("Each upload must include a PDF filename.")
    filename = upload["name"]
    try:
        content = base64.b64decode(upload["pdf"], validate=True)
        fields = PdfReader(io.BytesIO(content)).get_fields() or {}
    except Exception as error:
        raise ValueError(f"{filename}: could not read the fillable PDF.") from error

    def value(name):
        return str(fields.get(name, {}).get("/V") or "").strip()

    ids = sorted({match[1] for key in fields if (match := re.fullmatch(r"(req_\d+)_.*", key))})
    if ids:
        form = VendorFormData(filename, tender_no=value("tender"), part_number=value("part"),
                              product_description=value("product"), quantity=value("qty"))
        for key in ids:
            serial = value(key+"_serial")
            description = value(key+"_description")
            if not serial.isdigit() or not description:
                raise ValueError(f"{filename}: incomplete specification metadata.")
            form.specs.append(SpecResponse(serial, description, value(key+"_classification"),
                                           value(key+"_compliance") or "Not Specified", value(key+"_remarks")))
        form.specs.sort(key=lambda spec: int(spec.sl_no))
    elif any(re.fullmatch(r"compliance_\d+", key) for key in fields):
        form = extract_vendor_pdf(content, filename)
        for spec in form.specs:
            spec.compliance = value("compliance_"+spec.sl_no) or "Not Specified"
            spec.remarks = value("remarks_"+spec.sl_no)
    else:
        raise ValueError(f"{filename}: upload the completed fillable TEC PDF.")
    form.vendor_name = value("vendor_name")
    if not form.vendor_name or not form.tender_no or form.tender_no == "UNKNOWN-TENDER" or not form.specs:
        raise ValueError(f"{filename}: vendor name, tender number and specifications are required.")
    docs = {}
    for key in fields:
        if re.fullmatch(r"doc_\d+_description", key):
            doc_id = key.removesuffix("_description")
            answer = value(doc_id+"_response").lstrip("/")
            docs[doc_id] = (value(key), {"AgreeToProvide":"Will provide",
                                         "WillNotAgreeToProvide":"Will not provide"}.get(answer,"Unanswered"))
    return form, docs, value("tender_name")


def analyze(uploads):
    if not isinstance(uploads, list) or not uploads:
        raise ValueError("Select at least one completed PDF.")
    submissions = [read_submission(upload) for upload in uploads]
    forms = [form for form, docs, title in submissions]
    first = forms[0]
    def layout(form):
        return (form.tender_no.casefold(), form.part_number.casefold(), form.product_description.casefold(),
                form.quantity, [(s.sl_no,s.technical_spec,s.essential_desirable) for s in form.specs])
    if any(layout(form) != layout(first) for form in forms[1:]):
        raise ValueError("Compare submissions for the same tender, item and specifications.")
    if len({form.vendor_name.casefold() for form in forms}) != len(forms):
        raise ValueError("Upload one submission per vendor.")
    names = {title for _,_,title in submissions if title}
    if len(names)>1:
        raise ValueError("The uploaded forms have different tender names.")
    statement = asdict(build_comparative_statement(forms))
    statement.update(tender_name=next(iter(names),first.product_description or first.tender_no),
                     evaluation_date=date.today().isoformat())
    documents = {}
    for _, docs, _ in submissions:
        for key,(label,_) in docs.items():
            if key in documents and documents[key] != label:
                raise ValueError("The uploaded forms have conflicting required document lists.")
            documents[key] = label
    for number,(key,label) in enumerate(documents.items(),1):
        responses = {}
        for vendor,(_,docs,_) in zip(statement["vendors"],submissions):
            answer = docs.get(key,(label,"Unanswered"))[1]
            remark = "" if answer=="Will provide" else f"{label} — {answer}"
            responses[vendor["vendor_code"]] = dict(compliance=answer, remarks=remark)
            if remark:
                if vendor["final_status"]==ACCEPT:
                    vendor["final_status"]=REVIEW
                vendor["summary_reason"] += ". "+remark
        statement["rows"].append(dict(sl_no=f"D{number}", part_number=first.part_number,
            technical_spec=label, essential_desirable="Required document", vendor_responses=responses))
    for vendor in statement["vendors"]:
        vendor["automatic_status"]=vendor["final_status"]
    return reviewed(statement, statement["tender_name"], {})


def reviewed(statement, tender_name, decisions):
    if not isinstance(decisions, dict):
        raise ValueError("Invalid TEC decisions.")
    if not isinstance(tender_name,str) or not tender_name.strip():
        raise ValueError("Enter the tender name.")
    statement["tender_name"]=tender_name.strip()
    accepted, rejected, pending = [], [], []
    for vendor in statement["vendors"]:
        automatic=vendor["automatic_status"]
        decision=decisions.get(vendor["vendor_code"], vendor["final_status"])
        if decision not in (ACCEPT, REJECT, REVIEW) or (automatic!=REVIEW and decision!=automatic):
            raise ValueError("Only offers requiring review can receive a TEC decision.")
        vendor["final_status"]=decision
        name=f"{vendor['vendor_name']} ({vendor['vendor_code']})"
        if decision==ACCEPT:
            accepted.append(name)
        else:
            destination=rejected if decision==REJECT else pending
            destination.append(dict(vendor=name,reason=vendor["summary_reason"]))
    statement.update(accepted_offers=accepted,rejected_offers=rejected,review_required_offers=pending,
                     single_offer_case=f"YES ({accepted[0]})" if len(accepted)==1 and len(statement["vendors"])>1 else "NIL")
    return statement

