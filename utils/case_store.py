"""DPDP-compliant case store supporting Cloud Firestore with local JSON/memory fallback."""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from utils.pii_masker import mask_pii, mask_pii_display

try:
    from google.cloud import firestore  # type: ignore[import-untyped]
except ImportError:  # pragma: no cover
    firestore = None  # type: ignore[assignment]


class CaseStore:
    """Stores only DPDP-masked case summaries for the NGO Doctor Queue."""

    def __init__(self, local_file: Path | None = None, seed_demo: bool = False) -> None:
        self._cases: dict[str, dict[str, Any]] = {}
        self._local_file = local_file
        self._lock = threading.Lock()
        self._firestore_client = None

        use_local = os.getenv("USE_LOCAL_DB", "true").lower() in {"1", "true", "yes"}
        project = os.getenv("GOOGLE_CLOUD_PROJECT")
        if not use_local and firestore is not None and project:
            try:  # pragma: no cover - requires GCP Firestore
                self._firestore_client = firestore.Client(project=project)
            except Exception:
                self._firestore_client = None

        if self._local_file and self._local_file.is_file():
            try:
                loaded = json.loads(self._local_file.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    self._cases = loaded
            except Exception:
                self._cases = {}

        if seed_demo and not self._cases:
            self.seed_demo_cases()

    def seed_demo_cases(self) -> None:
        """Pre-populate the two realistic PDF wireframe cases (SH-8841 & SH-8842)."""
        now_ts = int(time.time())
        self._cases["SH-8841"] = {
            "case_id": "SH-8841",
            "created_at": now_ts - 120,
            "updated_at": now_ts - 120,
            "city": "Bengaluru",
            "patient_age": 72,
            "procedure_name": "Gallbladder Removal (Laparoscopic Cholecystectomy)",
            "quoted_amount_inr": 145000.0,
            "pmjay_rate_inr": 35000.0,
            "masked_summary": "Patient A.K. (Age 72, Bengaluru) | Aadhaar: [AADHAAR_MASKED] | Phone: [MOBILE_MASKED] | Quoted INR 1,45,000 vs PM-JAY INR 35,000",
            "display_summary": "Patient A.K. (Age 72, Bengaluru) | Aadhaar: XXXX-XXXX-1234 | Phone: +91 98XXX XX321 | Quoted ₹1,45,000",
            "masked_fields": ["aadhaar", "mobile"],
            "dpdp_consent_logged": True,
            "ngo_partner": {
                "ngo_id": "NGO-BLR-KARUNA",
                "name": "Karuna Health Trust",
                "city": "Bengaluru",
                "sla_hours": 4,
            },
            "flags": [
                "4.14x PM-JAY Benchmark (₹35K)",
                "Missing: Ultrasound Scan",
                "Age 72: Ayushman Vay Vandana ₹5L",
            ],
            "status": "pending_ngo_review",
            "doctor_action": None,
            "doctor_note": None,
        }
        self._cases["SH-8842"] = {
            "case_id": "SH-8842",
            "created_at": now_ts - 60,
            "updated_at": now_ts - 60,
            "city": "Bengaluru",
            "patient_age": 72,
            "procedure_name": "Cashless Clause 4.1 Denial — Auto-NGO & Rescue Packet",
            "quoted_amount_inr": 145000.0,
            "pmjay_rate_inr": 35000.0,
            "masked_summary": "Clause 4.1 Denial | Consent Logged: Spoken Opt-In Verified (DPDP Act 2023) | Attached: Doctor Letter + GRO Appeal",
            "display_summary": "Consent Logged: Spoken Opt-In Verified (DPDP Act 2023) | Attached: Clause 4.1 Doctor Letter + GRO Escalation Draft",
            "masked_fields": [],
            "dpdp_consent_logged": True,
            "ngo_partner": {
                "ngo_id": "NGO-BLR-KARUNA",
                "name": "Karuna Health Trust",
                "city": "Bengaluru",
                "sla_hours": 4,
            },
            "flags": [
                "Matched Partner: Karuna Health Trust (SLA 4h)",
                "Clause 4.1 Doctor Letter + GRO Draft",
            ],
            "status": "live_synced_to_patient",
            "doctor_action": None,
            "doctor_note": None,
        }
        self._persist_local()

    def _persist_local(self) -> None:
        if self._local_file is None:
            return
        self._local_file.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self._local_file.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(self._cases, indent=2), encoding="utf-8")
        os.replace(tmp_path, self._local_file)

    def create_case(
        self,
        *,
        summary_text: str,
        procedure_name: str,
        quoted_amount_inr: float | None,
        pmjay_rate_inr: float | None,
        city: str,
        ngo_partner: dict[str, Any],
        consent_given: bool,
        flags: list[str],
        patient_age: int | None = None,
    ) -> dict[str, Any]:
        """Mask PII and create a new NGO review case."""
        masked_summary, masked_fields = mask_pii(summary_text)
        display_summary, _ = mask_pii_display(summary_text)
        case_id = f"SH-{uuid.uuid4().hex[:6].upper()}"
        now_ts = int(time.time())

        record: dict[str, Any] = {
            "case_id": case_id,
            "created_at": now_ts,
            "updated_at": now_ts,
            "city": city or "Bengaluru",
            "patient_age": patient_age,
            "procedure_name": procedure_name,
            "quoted_amount_inr": quoted_amount_inr,
            "pmjay_rate_inr": pmjay_rate_inr,
            "masked_summary": masked_summary,
            "display_summary": display_summary,
            "masked_fields": masked_fields,
            "dpdp_consent_logged": consent_given,
            "ngo_partner": ngo_partner,
            "flags": flags,
            "status": "pending_ngo_review",
            "doctor_action": None,
            "doctor_note": None,
        }

        with self._lock:
            if self._firestore_client is not None:  # pragma: no cover
                self._firestore_client.collection("cases").document(case_id).set(record)
            self._cases[case_id] = record
            self._persist_local()
        return record

    def list_cases(self) -> list[dict[str, Any]]:
        """Return cases newest-first."""
        if self._firestore_client is not None:  # pragma: no cover
            docs = self._firestore_client.collection("cases").stream()
            items = [d.to_dict() for d in docs if d.exists]
            items.sort(key=lambda c: c.get("created_at", 0), reverse=True)
            return items
        items = list(self._cases.values())
        items.sort(key=lambda c: c.get("created_at", 0), reverse=True)
        return items

    def update_decision(self, case_id: str, action: str, doctor_note: str = "") -> dict[str, Any] | None:
        """Apply a 1-click NGO doctor decision to a case."""
        action_map = {
            "approve_verify": "verified_by_ngo_doctor",
            "request_scan_proof": "scan_proof_requested",
            "refer_pmjay_ngo": "referred_pmjay_and_ngo",
        }
        new_status = action_map.get(action)
        if new_status is None:
            raise ValueError(f"Unsupported action: {action}")

        masked_note, _ = mask_pii(doctor_note)
        now_ts = int(time.time())

        if self._firestore_client is not None:  # pragma: no cover
            doc_ref = self._firestore_client.collection("cases").document(case_id)
            snap = doc_ref.get()
            if not snap.exists:
                return None
            doc_ref.update(
                {
                    "status": new_status,
                    "doctor_action": action,
                    "doctor_note": masked_note,
                    "updated_at": now_ts,
                }
            )
            return doc_ref.get().to_dict()

        with self._lock:
            record = self._cases.get(case_id)
            if record is None:
                return None
            record["status"] = new_status
            record["doctor_action"] = action
            record["doctor_note"] = masked_note
            record["updated_at"] = now_ts
            self._persist_local()
            return record

    def delete_case(self, case_id: str) -> bool:
        """DPDP Right-to-Erasure: permanently delete a case record."""
        if self._firestore_client is not None:  # pragma: no cover
            doc_ref = self._firestore_client.collection("cases").document(case_id)
            if not doc_ref.get().exists:
                return False
            doc_ref.delete()
            self._cases.pop(case_id, None)
            self._persist_local()
            return True

        with self._lock:
            if case_id not in self._cases:
                return False
            del self._cases[case_id]
            self._persist_local()
            return True
