"""Deterministic matching & INR amount extraction against in-memory PM-JAY and Jan Aushadhi data."""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any

# Domain synonyms to help match colloquial patient terms to PM-JAY procedures.
PROCEDURE_SYNONYMS: dict[str, list[str]] = {
    "SE001A": ["cataract", "eye lens", "phaco", "iol", "motiyabind", "vision"],
    "SG012A": ["appendix", "appendicitis", "appendectomy"],
    "MC004A": ["angioplasty", "stent", "ptca", "heart block", "coronary artery"],
    "SO008B": ["c-section", "c section", "cesarean", "caesarean", "delivery"],
    "SB021A": ["knee replacement", "knee surgery", "tkr", "arthritis knee"],
    "SG019A": ["gallbladder", "gall bladder", "gallstone", "cholecystectomy", "cholelithiasis"],
    "SU014A": ["kidney stone", "renal stone", "pcnl", "nephrolithotomy", "calculi"],
    "SG005A": ["hernia", "inguinal", "mesh"],
    "SO012A": ["hysterectomy", "uterus removal", "fibroid"],
    "MG011A": ["dialysis", "hemodialysis", "kidney failure", "ckd"],
    "SB018A": ["hip replacement", "hip surgery", "thr"],
    "MC010A": ["bypass", "cabg", "open heart"],
    "SL003A": ["tonsil", "tonsillectomy", "adenoid"],
    "MG032A": ["dengue", "platelet", "febrile", "icu"],
    "MO007A": ["chemo", "chemotherapy", "cancer cycle", "tumor"],
}

MEDICINE_SYNONYMS: dict[str, list[str]] = {
    "galvus": ["vildagliptin", "metformin", "galvus met"],
    "augmentin": ["amoxycillin", "amoxicillin", "clavulanic"],
    "pan-d": ["pantoprazole", "domperidone", "pan d"],
    "crocin": ["paracetamol", "acetaminophen"],
    "telma": ["telmisartan"],
    "glycomet": ["glimepiride", "metformin"],
    "atorva": ["atorvastatin"],
    "ecosprin": ["aspirin"],
    "shelcal": ["calcium", "vitamin d3"],
    "azithral": ["azithromycin"],
    "montair": ["montelukast", "levocetirizine"],
    "amlong": ["amlodipine"],
    "thyronorm": ["levothyroxine", "thyroid"],
    "clopitab": ["clopidogrel"],
    "becosules": ["b-complex", "vitamin b"],
    "allegra": ["fexofenadine"],
}


def normalize_text(text: str) -> str:
    """Lowercase and collapse non-alphanumeric sequences into single spaces."""
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def extract_quoted_amount_inr(text: str) -> float | None:
    """Extract a hospital bill/quote amount in INR from free text, if present."""
    lakh_match = re.search(
        r"(?i)(?:₹|rs\.?|inr)?\s*(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|lac|lacs)\b",
        text,
    )
    if lakh_match:
        return round(float(lakh_match.group(1)) * 100_000, 2)

    currency_match = re.search(
        r"(?i)(?:₹|rs\.?|inr)\s*([\d,]+(?:\.\d+)?)|([\d,]{4,}(?:\.\d+)?)\s*(?:rupees|inr|rs\.?)",
        text,
    )
    if currency_match:
        raw_num = currency_match.group(1) or currency_match.group(2)
        try:
            return float(raw_num.replace(",", ""))
        except ValueError:
            return None
    return None


def _score_pmjay_match(query_norm: str, query_tokens: set[str], item: dict[str, Any]) -> float:
    code = item["package_code"].lower()
    if code in query_norm.split():
        return 100.0

    proc_norm = normalize_text(item["procedure_name"])
    proc_tokens = {t for t in proc_norm.split() if len(t) > 2}

    score = 0.0
    if proc_norm in query_norm or query_norm in proc_norm:
        score += 50.0

    overlap = query_tokens & proc_tokens
    score += len(overlap) * 15.0

    for syn in PROCEDURE_SYNONYMS.get(item["package_code"], []):
        syn_norm = normalize_text(syn)
        if syn_norm and syn_norm in query_norm:
            score += 35.0

    for reason in item.get("common_tpa_rejection_reasons", []):
        reason_tokens = {t for t in normalize_text(reason).split() if len(t) > 3}
        score += len(query_tokens & reason_tokens) * 3.0

    fuzzy = SequenceMatcher(None, query_norm, proc_norm).ratio()
    score += fuzzy * 10.0
    return score


def match_pmjay_packages(query: str, rates: list[dict[str, Any]], limit: int = 3) -> list[dict[str, Any]]:
    """Rank and return top matching PM-JAY procedure packages."""
    query_norm = normalize_text(query)
    if not query_norm:
        return []
    query_tokens = {t for t in query_norm.split() if len(t) > 1}

    scored: list[tuple[float, dict[str, Any]]] = [
        (_score_pmjay_match(query_norm, query_tokens, item), item) for item in rates
    ]
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for score, item in scored if score >= 14.0][:limit]


def match_jan_aushadhi_medicines(query: str, catalog: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Match branded or generic medicine names in multi-item prescription text."""
    query_norm = normalize_text(query)
    if not query_norm:
        return []

    segments = [
        normalize_text(seg)
        for seg in re.split(r"[,;\n+]+|\band\b", query, flags=re.IGNORECASE)
        if normalize_text(seg)
    ]
    if not segments:
        segments = [query_norm]

    matched: list[dict[str, Any]] = []
    seen_brands: set[str] = set()

    for item in catalog:
        brand_norm = normalize_text(item["brand_name"])
        molecule_norm = normalize_text(item["generic_molecule"])
        brand_core = normalize_text(re.sub(r"\([^)]*\)", "", item["brand_name"]))
        brand_head = brand_core.split()[0] if brand_core else ""

        keywords = {brand_core, brand_head}
        for token in molecule_norm.split():
            if len(token) >= 5 and token not in {"tablet", "tablets", "sodium", "vitamin"}:
                keywords.add(token)
        for syn_key, syn_list in MEDICINE_SYNONYMS.items():
            if syn_key in brand_norm:
                keywords.add(normalize_text(syn_key))
                keywords.update(normalize_text(s) for s in syn_list)

        keywords.discard("")
        is_hit = any(kw in query_norm or any(kw in seg for seg in segments) for kw in keywords)
        if not is_hit:
            for seg in segments:
                if SequenceMatcher(None, seg, brand_core).ratio() >= 0.78:
                    is_hit = True
                    break

        if is_hit and item["brand_name"] not in seen_brands:
            seen_brands.add(item["brand_name"])
            matched.append(item)

    return matched
