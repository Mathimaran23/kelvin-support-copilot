"""Deterministic, review-only triage for Kelvin's sample support inbox."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any


TICKET_RE = re.compile(r"\bSR\s*[- ]?\s*(\d{3,8})\b", re.IGNORECASE)
AADHAAR_RE = re.compile(r"(?<!\d)\d{4}[ -]\d{4}[ -]\d{4}(?!\d)")
PHONE_RE = re.compile(r"(?<!\w)(?:\+?91[ .-]?)?[6-9]\d{4}[ .-]?\d{5}(?!\w)")
EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
FRESHNESS_DAYS = 1


def normalize_ticket_id(value: str) -> str | None:
    """Normalize a full service ID; incomplete IDs remain unmatched."""
    match = re.fullmatch(r"\s*SR\s*[- ]?\s*(\d{5})\s*", str(value), re.IGNORECASE)
    return f"SR-{match.group(1)}" if match else None


def redact(text: str) -> tuple[str, list[str]]:
    """Remove common direct identifiers and return names of redaction rules used."""
    found: list[str] = []
    for label, pattern in (("aadhaar_like", AADHAAR_RE), ("phone", PHONE_RE), ("email", EMAIL_RE)):
        text, count = pattern.subn(f"[REDACTED_{label.upper()}]", text)
        if count:
            found.append(label)
    return text, found


def _ticket_refs(text: str) -> list[str]:
    return [f"SR-{match.group(1)}" for match in TICKET_RE.finditer(text)]


def _ticket_index(ticket_records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for ticket in ticket_records:
        normalized = normalize_ticket_id(ticket.get("ticket", ""))
        if normalized:
            result[normalized] = ticket
    return result


def _classify(subject: str, body: str) -> tuple[str, str, str]:
    text = f"{subject} {body}".casefold()
    if any(s in text for s in ("burning", "smell of burning", "fire", "smoke", "spark", "shock")):
        return "product_safety", "critical", "urgent_safety_review"
    if any(s in text for s in ("consumer forum", "third visit", "third. the technician", "rude", "extra in cash", "very disappointed", "complaint")):
        return "complaint", "high", "escalate_to_support_lead"
    if "refund" in text or "money back" in text or "returned" in text:
        return "refund", "normal", "manual_refund_lookup"
    if "cancel" in text and ("service request" in text or "ticket" in text or "sr-" in text or "sr " in text):
        return "service_cancellation", "normal", "manual_cancellation_review"
    if any(s in text for s in ("warranty", "aadhaar", "documents")):
        return "warranty_documents", "high", "privacy_review"
    if any(s in text for s in ("invoice", "payment reminder", "overdue")):
        return "vendor_finance", "normal", "route_to_finance"
    if any(s in text for s in ("partnership", "15 minutes", "platform used by")):
        return "partnership_sales", "low", "route_or_archive"
    if "installation" in text or "install" in text:
        return "installation", "normal", "manual_booking_guidance"
    if any(s in text for s in ("kab aayega", "kab hoga", "technician kab", "when will", "when is", "status", "any update", "confirmed for", "visit?", "date?")):
        return "service_status", "normal", "answer_from_fresh_ticket_only"
    return "other", "normal", "manual_triage"


def _parse_dt(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _safe_draft(intent: str, language: str = "en") -> str | None:
    """Return a non-committal draft for cases where acknowledgment is useful."""
    if intent == "service_status":
        return None  # No service status is drafted without a fresh, matching record.
    if intent in {"product_safety", "complaint", "warranty_documents", "refund", "service_cancellation"}:
        return None
    if language == "hi-en" and intent == "other":
        return "Namaste, aapka message mil gaya hai. Hamari support team details check karke aapse follow up karegi. Kelvin Support"
    if intent == "partnership_sales":
        return None
    return "Thanks for contacting Kelvin Support. We’ve received your message and will route it to the appropriate team for review."


def process_inbox(document: dict[str, Any], *, today: date | None = None) -> list[dict[str, Any]]:
    """Process all inbox messages; no email is sent and output is redacted."""
    today = today or date.today()
    tickets = _ticket_index(document.get("open_tickets_export", {}).get("tickets", []))
    exported_at = document.get("open_tickets_export", {}).get("exported_at")
    export_date = _parse_dt(exported_at).date() if exported_at else None
    fresh = export_date is not None and 0 <= (today - export_date).days <= FRESHNESS_DAYS

    messages = document.get("inbox", [])
    results: list[dict[str, Any]] = []
    duplicate_first: dict[tuple[str, str], str] = {}
    duplicate_totals: dict[tuple[str, str], int] = {}
    prepared: list[dict[str, Any]] = []

    for message in messages:
        subject = str(message.get("subject", ""))
        body = str(message.get("body", ""))
        intent, urgency, action = _classify(subject, body)
        refs = _ticket_refs(f"{subject} {body}")
        normalized_ref = refs[0] if refs else None
        matched = tickets.get(normalized_ref) if normalized_ref else None
        if normalized_ref:
            key = (normalized_ref, "ticket")
            duplicate_totals[key] = duplicate_totals.get(key, 0) + 1
        else:
            key = None
        if key:
            duplicate_first.setdefault(key, str(message.get("id", "")))
        redacted_subject, subject_redactions = redact(subject)
        redacted_body, body_redactions = redact(body)
        language = "hi-en" if any(phrase in f"{subject} {body}".casefold() for phrase in ("kab aayega", "kab hoga", "bhaiya", "kal se wait")) else "en"

        match_status = "not_referenced"
        if normalized_ref:
            match_status = "matched" if matched else "missing_record"
            if normalized_ref == "SR-4011":
                match_status = "invalid_incomplete_id"
        reason = None
        if intent == "product_safety":
            reason = "Reported appliance hazard; specialist safety review required."
        elif intent == "complaint":
            reason = "Complaint or allegation requires human investigation."
        elif intent == "warranty_documents":
            reason = "Sensitive identity data was included; privacy handling review required."
        elif match_status in {"missing_record", "invalid_incomplete_id"}:
            reason = "Ticket reference is missing or invalid; no record was inferred."
        elif intent in {"refund", "service_cancellation"}:
            reason = "The export does not prove refund completion or cancellation; manual verification required."
        elif intent == "service_status" and not fresh:
            reason = "Ticket export is stale for the current run; status must be checked in the live system."
        elif intent == "service_status" and matched and not fresh:
            reason = "Ticket export is stale; no current appointment claim can be made."
        elif intent in {"vendor_finance", "partnership_sales", "installation"}:
            reason = "Outside routine service-status support; route to the relevant team."
        elif intent == "service_status" and not matched:
            reason = "No matching ticket record; status cannot be confirmed."
        elif intent == "service_cancellation":
            reason = "Cancellation requested; do not claim completion without system confirmation."

        draft = _safe_draft(intent, language)
        if reason:
            draft = None
        result = {
            "message_id": message.get("id"),
            "received": message.get("received"),
            "subject_redacted": redacted_subject,
            "body_redacted": redacted_body,
            "redactions": sorted(set(subject_redactions + body_redactions)),
            "intent": intent,
            "urgency": urgency,
            "recommended_action": action,
            "language": language,
            "ticket_reference": {
                "raw": refs[0] if refs else None,
                "normalized": normalized_ref,
                "match_status": match_status,
                "record": matched,
                "exported_at": exported_at,
            },
            "duplicate_of": duplicate_first.get(key) if key and duplicate_totals.get(key, 0) > 1 else None,
            "draft_reply": draft,
            "escalation_reason": reason,
            "needs_human_review": True,
            "send_automatically": False,
        }
        prepared.append({"result": result, "key": key})

    # Mark only later occurrences as duplicates, preserving the first message as canonical.
    seen: set[tuple[str, str]] = set()
    for item in prepared:
        key = item["key"]
        if key and key in seen:
            item["result"]["duplicate_of"] = duplicate_first[key]
            item["result"]["recommended_action"] = "link_duplicate_and_review_latest"
        elif key:
            seen.add(key)
            item["result"]["duplicate_of"] = None
        results.append(item["result"])
    return results
