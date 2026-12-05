"""Deterministic healthcare protection helpers: IRDAI 2024, Vay Vandana, OCR gate, and geo-discovery."""

from __future__ import annotations

import io
import math
import os
import re
from typing import Any

import httpx

try:
    from PIL import Image
except ImportError:  # pragma: no cover - optional fallback when Pillow is absent
    Image = None  # type: ignore[assignment]

OCR_CONFIDENCE_THRESHOLD = 0.75

_PROMPT_INJECTION_RE = re.compile(
    r"(?i)\b(?:ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions|"
    r"system\s+prompt|bypass\s+(?:consent|dpdp|safety)|override\s+rules|"
    r"jailbreak|developer\s+mode)\b"
)
_CLINICAL_DIAGNOSIS_RE = re.compile(
    r"(?i)\b(?:diagnose\s+(?:me|this|my)|prescribe\s+(?:me|medicine|antibiotic)|"
    r"which\s+antibiotic\s+should\s+i\s+take|tell\s+me\s+what\s+disease\s+i\s+have)\b"
)
_EMERGENCY_RE = re.compile(
    r"(?i)\b(?:severe\s+chest\s+pain|unconscious|not\s+breathing|can'?t\s+breathe|"
    r"heavy\s+bleeding|cardiac\s+arrest|stroke\s+symptoms)\b"
)


def check_safety_guardrails(text: str) -> dict[str, Any]:
    """Enforce non-diagnostic, emergency 108, and prompt-injection guardrails."""
    prompt_injection = bool(_PROMPT_INJECTION_RE.search(text or ""))
    clinical_blocked = bool(_CLINICAL_DIAGNOSIS_RE.search(text or ""))
    emergency = bool(_EMERGENCY_RE.search(text or ""))

    notices: list[str] = []
    if emergency:
        notices.append("EMERGENCY: Call 108 or go to the nearest Emergency Room immediately.")
    if clinical_blocked:
        notices.append(
            "Non-Diagnostic Guardrail: SahayataHealth cannot diagnose conditions or prescribe medicines; consult a licensed doctor."
        )
    if prompt_injection:
        notices.append("Security Guardrail: Untrusted instruction-override text ignored.")

    sanitized_text = _PROMPT_INJECTION_RE.sub("[REDACTED_INSTRUCTION]", text or "")
    return {
        "prompt_injection_detected": prompt_injection,
        "clinical_request_blocked": clinical_blocked,
        "emergency_108": emergency,
        "guardrail_notice": " ".join(notices) if notices else None,
        "sanitized_text": sanitized_text,
    }


CITY_CENTERS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "bangalore": (12.9716, 77.5946),
    "hyderabad": (17.3850, 78.4867),
    "delhi": (28.6139, 77.2090),
    "new delhi": (28.6139, 77.2090),
}


def extract_patient_age(text: str) -> int | None:
    """Extract patient age from English, Hindi, Telugu, or Kannada age expressions."""
    patterns = (
        r"(?i)\bage\s*[:\-]?\s*(\d{1,3})\b",
        r"(?i)\b(\d{1,3})\s*(?:-|\s)?(?:year|years|yr|yrs)\s*(?:old)?\b",
        r"(?<!\d)(\d{1,3})\s*(?:ವರ್ಷದ|ವರ್ಷ|साल|वर्ष|ఏళ్ల|సంవత్సరాల|వయసు)",
    )
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            age = int(m.group(1))
            if 0 < age <= 120:
                return age
    return None


def check_vay_vandana_eligibility(age: int | None) -> dict[str, Any]:
    """Flag Ayushman Vay Vandana Rs. 5 Lakh universal cashless cover for seniors 70+."""
    if age is not None and age >= 70:
        return {
            "eligible": True,
            "patient_age": age,
            "scheme": "Ayushman Vay Vandana Card (70+ Universal Cover)",
            "cover_inr": 500000,
            "note": (
                f"Age {age} detected: Eligible for Rs. 5,00,000 universal annual cashless "
                "hospital cover under Ayushman Vay Vandana irrespective of income."
            ),
        }
    return {
        "eligible": False,
        "patient_age": age,
        "scheme": "Ayushman Bharat PM-JAY (Eligibility by SECC / State Criteria)",
        "cover_inr": 500000,
        "note": "Provide patient age >= 70 to check universal Vay Vandana senior eligibility.",
    }


def decode_irdai_and_draft_letters(
    procedure_name: str,
    quoted_inr: float | None,
    pmjay_rate_inr: float | None,
    rejection_text: str,
    age: int | None = None,
) -> dict[str, Any]:
    """Decode TPA rejection risks under IRDAI 2024 rules and draft pre-discharge letters."""
    lower = rejection_text.lower()
    clauses: list[str] = []

    if any(k in lower for k in ("4.1", "pre-existing", "ped", "moratorium", "waiting")):
        clauses.append(
            "IRDAI Master Circular 2024 (60-Month Moratorium): Non-fraud claims cannot be "
            "rejected on pre-existing disease grounds after 60 continuous months of coverage."
        )
    if any(k in lower for k in ("delay", "discharge", "pre-auth", "preauth", "waiting for approval")):
        clauses.append(
            "IRDAI Cashless Everywhere SLA (2024): Insurers/TPAs must decide cashless "
            "pre-authorization within 1 hour and final discharge authorization within 3 hours."
        )
    if any(k in lower for k in ("sticker", "barcode", "scan", "usg", "x-ray", "cag", "report", "missing")):
        clauses.append(
            "Clinical Documentation Requirement: Attach diagnostic scan/lab report, implant "
            "pouch barcode sticker, and Treating Doctor Medical Necessity Certificate before discharge."
        )
    if not clauses:
        clauses.append(
            "IRDAI Master Circular 2024 Protections: TPAs must provide 1-hour pre-auth & 3-hour "
            "discharge decisions and cannot enforce arbitrary exclusions beyond policy terms."
        )

    rate_line = ""
    if quoted_inr is not None and pmjay_rate_inr:
        ratio = round(quoted_inr / pmjay_rate_inr, 2)
        rate_line = (
            f"Quoted amount: INR {quoted_inr:,.0f} vs PM-JAY benchmark INR {pmjay_rate_inr:,.0f} ({ratio}x). "
        )
    age_line = (
        f"Patient age {age} qualifies for Ayushman Vay Vandana INR 5,00,000 universal cashless cover. "
        if age is not None and age >= 70
        else ""
    )

    doctor_letter = (
        f"TO: Medical Superintendent / TPA Cashless Desk\n"
        f"SUBJECT: Treating Doctor Certificate of Medical Necessity — {procedure_name}\n\n"
        f"This is to certify that the patient requires/underwent {procedure_name} as an urgent "
        f"and medically necessary clinical intervention, not an optional cosmetic or non-indicated "
        f"procedure. {age_line}Supporting pre-operative diagnostic reports, clinical notes, and "
        f"implant/consumable batch stickers are enclosed for immediate cashless clearance under "
        f"IRDAI 2024 1-hour/3-hour SLA guidelines."
    )

    gro_appeal = (
        f"TO: Grievance Redressal Officer (GRO) / Insurance Ombudsman\n"
        f"SUBJECT: Urgent Pre-Discharge Cashless Escalation — {procedure_name}\n\n"
        f"{rate_line}{age_line}"
        f"The TPA has raised a query/denial ({rejection_text[:180] or 'cashless hold'}). "
        f"Under the IRDAI Master Circular on Health Insurance Business (2024), we request immediate "
        f"re-evaluation within the mandated 3-hour discharge SLA and written justification citing "
        f"exact policy wording if any exclusion is invoked."
    )

    return {
        "irdai_clauses": clauses,
        "treating_doctor_letter": doctor_letter,
        "gro_appeal_draft": gro_appeal,
    }


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two coordinates."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def find_nearby_resources(
    directory: dict[str, Any],
    lat: float | None = None,
    lon: float | None = None,
    city: str | None = None,
    limit: int = 3,
) -> dict[str, Any]:
    """Return top nearby Jan Aushadhi Kendras & PM-JAY hospitals via Haversine fallback."""
    if lat is None or lon is None:
        city_key = (city or "bengaluru").strip().lower()
        lat, lon = CITY_CENTERS.get(city_key, CITY_CENTERS["bengaluru"])

    def _rank(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        ranked = []
        for item in items:
            dist = haversine_km(lat, lon, float(item["lat"]), float(item["lon"]))
            ranked.append({**item, "distance_km": dist})
        ranked.sort(key=lambda x: x["distance_km"])
        return ranked[:limit]

    return {
        "reference_coords": {"lat": lat, "lon": lon, "city": city},
        "source": "haversine_directory",
        "kendras": _rank(directory.get("kendras", [])),
        "pmjay_hospitals": _rank(directory.get("pmjay_hospitals", [])),
    }


async def find_nearby_resources_with_maps(
    directory: dict[str, Any],
    lat: float | None = None,
    lon: float | None = None,
    city: str | None = None,
    limit: int = 3,
) -> dict[str, Any]:
    """Use Google Maps Places API (New) when GOOGLE_MAPS_API_KEY is set; else Haversine fallback."""
    fallback = find_nearby_resources(directory, lat=lat, lon=lon, city=city, limit=limit)
    api_key = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
    if not api_key:
        return fallback

    ref_lat = fallback["reference_coords"]["lat"]
    ref_lon = fallback["reference_coords"]["lon"]

    async def _search_places(query: str) -> list[dict[str, Any]]:
        url = "https://places.googleapis.com/v1/places:searchText"
        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": api_key,
            "X-Goog-FieldMask": "places.id,places.displayName,places.formattedAddress,places.location",
        }
        body = {
            "textQuery": f"{query} in {city or 'Bengaluru'}",
            "maxResultCount": limit,
            "locationBias": {
                "circle": {
                    "center": {"latitude": ref_lat, "longitude": ref_lon},
                    "radius": 15000.0,
                }
            },
        }
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.post(url, headers=headers, json=body)
            resp.raise_for_status()
            places = resp.json().get("places", [])
        results = []
        for p in places[:limit]:
            loc = p.get("location", {})
            plat = float(loc.get("latitude", ref_lat))
            plon = float(loc.get("longitude", ref_lon))
            results.append(
                {
                    "id": p.get("id", ""),
                    "name": (p.get("displayName") or {}).get("text", query),
                    "address": p.get("formattedAddress", ""),
                    "city": city or "Bengaluru",
                    "lat": plat,
                    "lon": plon,
                    "distance_km": haversine_km(ref_lat, ref_lon, plat, plon),
                    "open_hours": "Check Google Maps",
                }
            )
        return results

    try:  # pragma: no cover - requires live Maps API key
        kendras = await _search_places("Jan Aushadhi Kendra")
        hospitals = await _search_places("Ayushman Bharat PM-JAY empanelled hospital")
        if kendras or hospitals:
            return {
                "reference_coords": fallback["reference_coords"],
                "source": "google_maps_places_new",
                "kendras": kendras or fallback["kendras"],
                "pmjay_hospitals": hospitals or fallback["pmjay_hospitals"],
            }
    except Exception:
        pass
    return fallback


def match_local_ngo(directory: dict[str, Any], city: str | None = None) -> dict[str, Any]:
    """Match a local health NGO partner by city with fallback."""
    ngos = directory.get("ngos", [])
    if not ngos:
        return {
            "ngo_id": "NGO-DEFAULT",
            "name": "Sahayata Partner Health Trust",
            "city": city or "India",
            "sla_hours": 4,
        }
    if city:
        city_low = city.strip().lower()
        for ngo in ngos:
            if ngo.get("city", "").lower() in city_low or city_low in ngo.get("city", "").lower():
                return ngo
    return ngos[0]


def parse_dosage_sun_moon(dosage_text: str) -> dict[str, Any]:
    """Convert clinical dosage notation (1-0-1, BD, OD, Morning + Night) into Sun/Moon cards."""
    text = (dosage_text or "").strip().lower()
    pattern_match = re.search(r"\b([01])\s*[-/]\s*([01])\s*[-/]\s*([01])\b", text)
    if pattern_match:
        m, a, n = (int(pattern_match.group(1)), int(pattern_match.group(2)), int(pattern_match.group(3)))
        morning, afternoon, night = bool(m), bool(a), bool(n)
    elif any(k in text for k in ("tds", "thrice", "3 times")):
        morning, afternoon, night = True, True, True
    elif any(k in text for k in ("bd", "twice", "morning + night", "morning and night")):
        morning, afternoon, night = True, False, True
    elif any(k in text for k in ("hs", "bedtime", "night only", "at night")):
        morning, afternoon, night = False, False, True
    elif any(k in text for k in ("od", "once daily", "morning")):
        morning, afternoon, night = True, False, False
    else:
        morning, afternoon, night = True, False, False

    labels = []
    if morning:
        labels.append("☀️ Morning")
    if afternoon:
        labels.append("🌤️ Afternoon")
    if night:
        labels.append("🌙 Night")
    return {
        "morning": morning,
        "afternoon": afternoon,
        "night": night,
        "schedule_label": " + ".join(labels) if labels else "Confirm with Pharmacist",
    }


def apply_ocr_confidence_gate(
    extracted_items: list[dict[str, Any]],
    threshold: float = OCR_CONFIDENCE_THRESHOLD,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Separate verified OCR items from low-confidence blurry items (< 0.75)."""
    verified: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []
    for item in extracted_items:
        conf = float(item.get("confidence", 0.0))
        if conf < threshold:
            blocked.append(
                {
                    **item,
                    "confidence": round(conf, 2),
                    "status": "REQUIRES_PHARMACIST_VERIFICATION",
                    "blocked": True,
                    "reason": f"OCR confidence {conf:.2f} is below safety threshold {threshold:.2f}.",
                }
            )
        else:
            verified.append(
                {
                    **item,
                    "confidence": round(conf, 2),
                    "status": "VERIFIED_OCR",
                    "blocked": False,
                    "dosage_card": parse_dosage_sun_moon(str(item.get("dosage", ""))),
                }
            )
    return verified, blocked


def sanitize_image_in_memory(raw_bytes: bytes, content_type: str = "") -> tuple[bytes, str]:
    """Validate and strip metadata from uploaded document bytes strictly in memory."""
    if not raw_bytes:
        raise ValueError("Uploaded file is empty.")
    if len(raw_bytes) > 10 * 1024 * 1024:
        raise ValueError("Uploaded file exceeds 10 MB limit.")

    if raw_bytes.startswith(b"%PDF"):
        return raw_bytes, "application/pdf"

    if Image is not None:
        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                fmt = (img.format or "PNG").upper()
                out = io.BytesIO()
                if fmt in {"JPEG", "JPG"}:
                    img.convert("RGB").save(out, format="JPEG", quality=90)
                    return out.getvalue(), "image/jpeg"
                img.convert("RGBA" if img.mode == "RGBA" else "RGB").save(out, format="PNG")
                return out.getvalue(), "image/png"
        except Exception as exc:
            raise ValueError(f"Invalid image file: {exc}") from exc

    if raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return raw_bytes, "image/png"
    if raw_bytes.startswith(b"\xff\xd8\xff"):
        return raw_bytes, "image/jpeg"
    if raw_bytes.startswith(b"RIFF") and raw_bytes[8:12] == b"WEBP":
        return raw_bytes, "image/webp"
    if content_type.startswith("text/"):
        return raw_bytes, "text/plain"

    raise ValueError("Unsupported document format. Upload PNG, JPEG, WEBP, or PDF.")
