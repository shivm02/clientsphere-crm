import csv
import io
import re
from collections import defaultdict
from difflib import SequenceMatcher
from pydantic import BaseModel, Field

EMAIL_RE = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$")
FREE_EMAIL_DOMAINS = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com"}


class LeadScoringConfig(BaseModel):
    work_email_points: int = 25
    valid_phone_points: int = 15
    company_provided_points: int = 15
    high_intent_sources: dict[str, int] = Field(
        default_factory=lambda: {"demo_request": 30, "pricing_page": 25, "webinar": 15, "csv_import": 5}
    )
    senior_title_keywords: list[str] = Field(
        default_factory=lambda: ["vp", "director", "head", "chief", "cxo", "cto", "ceo", "founder"]
    )
    senior_title_points: int = 15


class ScoreFactor(BaseModel):
    factor: str
    points: int
    reason: str


class DuplicateCandidate(BaseModel):
    row_number: int
    match_source: str
    matched_id: str
    confidence: float
    match_reasons: list[str]


class NormalizedLead(BaseModel):
    row_number: int
    first_name: str
    last_name: str
    email: str | None
    phone_e164: str | None
    company_name: str | None
    job_title: str | None
    source: str
    score: int
    score_breakdown: list[ScoreFactor]
    duplicate_candidates: list[DuplicateCandidate]


class RowValidationError(BaseModel):
    row_number: int
    field: str
    message: str


class LeadImportReport(BaseModel):
    total_rows: int
    valid_rows: int
    invalid_rows: int
    duplicate_rows: int
    leads: list[NormalizedLead]
    errors: list[RowValidationError]


def normalize_phone_e164(raw: str | None, default_cc: str = "+1") -> str | None:
    if not raw or not raw.strip():
        return None
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 10:
        return f"{default_cc}{digits}"
    if 11 <= len(digits) <= 15:
        return f"+{digits}"
    return None


def _company_block_key(company_name: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (company_name or "").lower())


class DuplicateIndex:
    def __init__(self, source_label: str, records: list[dict] | None = None):
        self.source_label = source_label
        self.by_email: dict[str, list[dict]] = defaultdict(list)
        self.by_phone: dict[str, list[dict]] = defaultdict(list)
        self.by_company: dict[str, list[dict]] = defaultdict(list)
        for rec in records or []:
            self.add(rec)

    def add(self, rec: dict) -> None:
        email = (rec.get("email") or "").lower().strip()
        phone = rec.get("phone_e164") or ""
        comp_key = _company_block_key(rec.get("company_name"))
        if email:
            self.by_email[email].append(rec)
        if phone:
            self.by_phone[phone].append(rec)
        if comp_key:
            self.by_company[comp_key].append(rec)

    def find(self, row_number, full_name, email, phone_e164, company_name) -> list[DuplicateCandidate]:
        matched_ids: set[str] = set()
        candidates: list[DuplicateCandidate] = []
        exact_pool = []
        if email and email in self.by_email:
            exact_pool.extend(self.by_email[email])
        if phone_e164 and phone_e164 in self.by_phone:
            exact_pool.extend(self.by_phone[phone_e164])
        for rec in exact_pool:
            rid = str(rec["id"])
            if rid in matched_ids:
                continue
            reasons, conf = [], 0.0
            if email and (rec.get("email") or "").lower().strip() == email:
                reasons.append("exact_email")
                conf = max(conf, 0.99)
            if phone_e164 and (rec.get("phone_e164") or "") == phone_e164:
                reasons.append("exact_phone")
                conf = max(conf, 0.95)
            if reasons:
                matched_ids.add(rid)
                candidates.append(DuplicateCandidate(row_number=row_number, match_source=self.source_label, matched_id=rid, confidence=conf, match_reasons=reasons))

        comp_key = _company_block_key(company_name)
        name_norm = full_name.lower().strip()
        if comp_key and name_norm and comp_key in self.by_company:
            for rec in self.by_company[comp_key]:
                rid = str(rec["id"])
                if rid in matched_ids:
                    continue
                rec_name = f"{rec.get('first_name', '')} {rec.get('last_name', '')}".lower().strip()
                name_sim = SequenceMatcher(None, name_norm, rec_name).ratio()
                if name_sim >= 0.88:
                    matched_ids.add(rid)
                    candidates.append(DuplicateCandidate(row_number=row_number, match_source=self.source_label, matched_id=rid, confidence=round(0.7 * name_sim + 0.3, 2), match_reasons=[f"fuzzy_name({name_sim:.2f})", "normalized_company"]))
        return candidates


def score_lead(email, phone_e164, company_name, job_title, source, cfg: LeadScoringConfig):
    factors: list[ScoreFactor] = []
    if email:
        domain = email.split("@", 1)[1]
        if domain not in FREE_EMAIL_DOMAINS:
            factors.append(ScoreFactor(factor="work_email", points=cfg.work_email_points, reason=f"Corporate domain ({domain})"))
    if phone_e164:
        factors.append(ScoreFactor(factor="valid_phone", points=cfg.valid_phone_points, reason="Normalized E.164 phone present"))
    if company_name:
        factors.append(ScoreFactor(factor="company_provided", points=cfg.company_provided_points, reason="Company name specified"))
    src_pts = cfg.high_intent_sources.get(source.lower(), 0)
    if src_pts > 0:
        factors.append(ScoreFactor(factor="lead_source", points=src_pts, reason=f"Source intent: {source}"))
    if job_title:
        lowered = job_title.lower()
        if any(re.search(rf"\b{re.escape(k)}\b", lowered) for k in cfg.senior_title_keywords):
            factors.append(ScoreFactor(factor="seniority", points=cfg.senior_title_points, reason=f"Decision-maker title ({job_title})"))
    return min(100, sum(f.points for f in factors)), factors


def process_csv_leads(raw_bytes: bytes, existing_records: list[dict], cfg: LeadScoringConfig) -> LeadImportReport:
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    leads, errors = [], []
    duplicate_row_count = 0
    db_index = DuplicateIndex("database", existing_records)
    batch_index = DuplicateIndex("csv_batch")

    for idx, row in enumerate(reader, start=2):
        first_name = (row.get("first_name") or "").strip().title()
        last_name = (row.get("last_name") or "").strip().title()
        raw_email = (row.get("email") or "").strip().lower()
        raw_phone = (row.get("phone") or "").strip()
        company_name = (row.get("company_name") or "").strip() or None
        job_title = (row.get("job_title") or "").strip() or None
        source = (row.get("source") or "csv_import").strip().lower()

        row_has_error = False
        if not first_name or not last_name:
            errors.append(RowValidationError(row_number=idx, field="name", message="first_name and last_name are required."))
            row_has_error = True
        email = raw_email if raw_email else None
        if email and not EMAIL_RE.match(email):
            errors.append(RowValidationError(row_number=idx, field="email", message=f"Invalid email format: {raw_email}"))
            row_has_error = True
        phone_e164 = normalize_phone_e164(raw_phone) if raw_phone else None
        if raw_phone and not phone_e164:
            errors.append(RowValidationError(row_number=idx, field="phone", message=f"Unparseable phone number: {raw_phone}"))
            row_has_error = True
        if not email and not phone_e164:
            errors.append(RowValidationError(row_number=idx, field="contact", message="At least one of email or phone is required."))
            row_has_error = True
        if row_has_error:
            continue

        full_name = f"{first_name} {last_name}"
        dups = db_index.find(idx, full_name, email, phone_e164, company_name)
        dups.extend(batch_index.find(idx, full_name, email, phone_e164, company_name))
        if dups:
            duplicate_row_count += 1
        score, breakdown = score_lead(email, phone_e164, company_name, job_title, source, cfg)
        leads.append(NormalizedLead(row_number=idx, first_name=first_name, last_name=last_name, email=email, phone_e164=phone_e164, company_name=company_name, job_title=job_title, source=source, score=score, score_breakdown=breakdown, duplicate_candidates=dups))
        batch_index.add({"id": f"csv_row_{idx}", "first_name": first_name, "last_name": last_name, "email": email, "phone_e164": phone_e164, "company_name": company_name})

    total_rows = len(leads) + len({e.row_number for e in errors})
    return LeadImportReport(total_rows=total_rows, valid_rows=len(leads), invalid_rows=len({e.row_number for e in errors}), duplicate_rows=duplicate_row_count, leads=leads, errors=errors)
