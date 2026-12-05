"""Utilities for masking sensitive Indian PII before sending text to AI models."""

import re

# Unlabeled structured policy numbers (e.g., "POL-2024-987654", "PMJAY/2025/001234", "ABHA-12-3456-7890-1234")
_STRUCTURED_POLICY_RE = re.compile(
    r"(?i)\b(?:POL|PMJAY|ABPMJAY|ABHA|TPA|CGHS|ESIC|UHID)[-/][A-Z0-9/\-]{3,24}\d[A-Z0-9/\-]*\b"
    r"|\b(?:POL|PMJAY|ABPMJAY|ABHA|TPA|CGHS|ESIC|UHID)\d{5,20}\b"
    r"|\b[A-Z]{2,5}[-/]\d{4}[-/]\d{4,12}\b"
)

# Labeled policy / health card identifiers (e.g., "Policy No: POL-2024-12345", "PMJAY ID: 123456789")
_LABELED_POLICY_RE = re.compile(
    r"(?i)(\b(?:policy|insurance|tpa|pmjay|abha|cghs|esic|uhid|member)"
    r"(?:\s+(?:no\.?|number|num|id|#)\s*[:=\-#]?\s*|\s*[:=#]\s*))"
    r"([A-Z0-9][A-Z0-9/\-]{4,24})"
)

# 12-digit Indian Aadhaar numbers (supports 123456789012, 1234 5678 9012, 1234-5678-9012)
_AADHAAR_RE = re.compile(r"(?<!\d)(?<!\+)\d{4}(?:[\s-]?\d{4}){2}(?!\d)")

# 10-digit Indian mobile numbers (optional +91 / 91 / 0 prefix, starting with 6-9)
_MOBILE_RE = re.compile(r"(?<!\d)(?:\+91[\s-]?|91[\s-]|0)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")

# Explicitly labeled 10-digit phone/mobile numbers (catches test numbers starting with any digit)
_LABELED_MOBILE_RE = re.compile(
    r"(?i)(\b(?:mobile|phone|mob|ph|whatsapp|contact|cell)(?:\s+(?:no\.?|number|num|#))?\s*[:=\-#]?\s*)"
    r"(?:\+91[\s-]?|0)?(\d{5}[\s-]?\d{5}|\d{10})(?!\d)"
)


def _record_field(masked_fields: list[str], field_name: str) -> None:
    if field_name not in masked_fields:
        masked_fields.append(field_name)


def mask_pii(text: str) -> tuple[str, list[str]]:
    """Detect and mask Indian Aadhaar numbers, 10-digit mobile numbers, and policy numbers.

    Args:
        text: Raw user or document text before AI processing.

    Returns:
        A tuple of (masked_text, masked_field_types) where masked_field_types
        contains unique identifiers from {"policy_number", "aadhaar", "mobile"}.
    """
    if not text:
        return text, []

    masked_fields: list[str] = []
    result = text

    def _replace_structured_policy(match: re.Match[str]) -> str:
        _record_field(masked_fields, "policy_number")
        return "[POLICY_MASKED]"

    result = _STRUCTURED_POLICY_RE.sub(_replace_structured_policy, result)

    def _replace_labeled_policy(match: re.Match[str]) -> str:
        prefix, candidate = match.group(1), match.group(2)
        # Require at least one digit so normal prose like "policy details" is not masked.
        if not any(ch.isdigit() for ch in candidate):
            return match.group(0)
        _record_field(masked_fields, "policy_number")
        return f"{prefix}[POLICY_MASKED]"

    result = _LABELED_POLICY_RE.sub(_replace_labeled_policy, result)

    def _replace_aadhaar(match: re.Match[str]) -> str:
        _record_field(masked_fields, "aadhaar")
        return "[AADHAAR_MASKED]"

    result = _AADHAAR_RE.sub(_replace_aadhaar, result)

    def _replace_labeled_mobile(match: re.Match[str]) -> str:
        _record_field(masked_fields, "mobile")
        return f"{match.group(1)}[MOBILE_MASKED]"

    result = _LABELED_MOBILE_RE.sub(_replace_labeled_mobile, result)

    def _replace_mobile(match: re.Match[str]) -> str:
        _record_field(masked_fields, "mobile")
        return "[MOBILE_MASKED]"

    result = _MOBILE_RE.sub(_replace_mobile, result)

    return result, masked_fields


def mask_pii_display(text: str) -> tuple[str, list[str]]:
    """Mask PII using partial-display tokens for NGO dashboard cards (e.g., XXXX-XXXX-1234, +91 98XXX XX321)."""
    if not text:
        return text, []

    masked_fields: list[str] = []
    result = text

    def _rep_policy_struct(match: re.Match[str]) -> str:
        _record_field(masked_fields, "policy_number")
        return "[POLICY_MASKED]"

    result = _STRUCTURED_POLICY_RE.sub(_rep_policy_struct, result)

    def _rep_policy_lbl(match: re.Match[str]) -> str:
        prefix, candidate = match.group(1), match.group(2)
        if not any(ch.isdigit() for ch in candidate):
            return match.group(0)
        _record_field(masked_fields, "policy_number")
        return f"{prefix}[POLICY_MASKED]"

    result = _LABELED_POLICY_RE.sub(_rep_policy_lbl, result)

    def _rep_aadhaar(match: re.Match[str]) -> str:
        _record_field(masked_fields, "aadhaar")
        digits = re.sub(r"\D", "", match.group(0))
        return f"XXXX-XXXX-{digits[-4:]}"

    result = _AADHAAR_RE.sub(_rep_aadhaar, result)

    def _format_mobile_display(raw: str) -> str:
        digits = re.sub(r"\D", "", raw)
        ten = digits[-10:]
        return f"+91 {ten[:2]}XXX XX{ten[-3:]}"

    def _rep_lbl_mobile(match: re.Match[str]) -> str:
        _record_field(masked_fields, "mobile")
        return f"{match.group(1)}{_format_mobile_display(match.group(2))}"

    result = _LABELED_MOBILE_RE.sub(_rep_lbl_mobile, result)

    def _rep_mobile(match: re.Match[str]) -> str:
        _record_field(masked_fields, "mobile")
        return _format_mobile_display(match.group(0))

    result = _MOBILE_RE.sub(_rep_mobile, result)

    return result, masked_fields
