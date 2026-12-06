# SahayataHealth
**Live Prototype:** https://sahayata-health-4asubd6xnq-el.a.run.app/

**SahayataHealth** is a multilingual, voice-first healthcare financial protection platform for India built with **FastAPI**, **Vertex AI Gemini Live API (`google-genai`)**, **Ayushman Bharat PM-JAY & 70+ Vay Vandana**, **IRDAI 2024 Cashless Rescue**, **Jan Aushadhi (PMBJP)** generic savings, and **DPDP Act 2023** privacy-by-design.

## Problem Alignment Matrix

| Hackathon Problem Need | Solution Feature | Implementation |
|---|---|---|
| **Literacy & Language Barriers** | UI controls and optional bill, medicine, and OCR result read-aloud follow the selected **English, Hindi, Telugu, or Kannada** language; non-English result text is translated on demand before device speech, and real-time voice includes native barge-in & a live 16kHz mic meter | Locale switching, translated result speech, and scroll preservation in [static/index.html](static/index.html); `/api/translate-result` masks PII before Vertex AI translation ([main.py](main.py)); language-locked Gemini Live audio in `WS /ws/voice` ([main.py]) |
| **Transparent Voice Performance** | Server-side first-byte latency meter (`Response Latency: XXX ms`), audit timing & Agent Activity Log | `_gemini_to_browser` in [main.py](main.py), telemetry box in [static/index.html](static/index.html) |
| **Medicine Overcharging** | Exact salt & PMBJP lookup (e.g., *Galvus Met 50/500* ₹280→₹48, *Glycomet-GP 1* ₹195→₹27) + localized Sun/Moon dosage cards + nearest Kendras | `match_jan_aushadhi()`, `find_nearest_kendras()`, `POST /api/check-medicine`, `GET /api/nearby` ([utils/matching.py](utils/matching.py), [utils/health_logic.py](utils/health_logic.py)) |
| **Surgery Bill Overcharging & 70+ Cover** | PM-JAY benchmark ratio (`>2.0x` outlier alert, *Case #SH-8841* 4.14×), mandatory scan check, auto-flag Age 70+ **Vay Vandana ₹5L** cover | `audit_surgery_quote()`, `POST /api/check-bill`, [data/pmjay_rates.json](data/pmjay_rates.json) |
| **Pre-Discharge Cashless Denials** | Decodes TPA clauses under **IRDAI 2024** (60-month moratorium, 1h/3h SLA) + Copy/Print **Treating Doctor Necessity Letter** & **GRO Appeal** | `decode_tpa_rejection()`, [utils/health_logic.py](utils/health_logic.py) |
| **Prescription OCR Safety** | In-memory Pillow sanitization (zero disk save) + **Confidence Gate (`< 0.75`)** hard-blocking blurry lines (`REQUIRES_PHARMACIST_VERIFICATION`) | `POST /analyze-document`, `apply_ocr_confidence_gate()` |
| **DPDP Act 2023 & NGO Human Loop** | Regex PII masking (AI redaction + NGO display `XXXX-XXXX-1234`), spoken consent gate (**HTTP 403**), live NGO Doctor Queue & **Right-to-Erasure (`DELETE`)** | [utils/pii_masker.py](utils/pii_masker.py), [utils/case_store.py](utils/case_store.py), `/api/ngo-link`, `/api/ngo-decision`, `DELETE /api/cases/{id}` |

## Architecture Overview

```text
Split-Screen Web App (Patient Mobile View + Live Helpdesk & NGO Dashboard)
   ├── WS /ws/voice ──────────► FastAPI Bridge (main.py) ──► Vertex AI Gemini Live API
   │                               ├── 16kHz PCM In / 24kHz PCM Out + Barge-In Cutoff
   │                               ├── asyncio.Lock send safety + TTFT Latency Meter
   │                               └── Live Agent Tools (PM-JAY, Jan Aushadhi, PII, Kendras, IRDAI)
   ├── REST /api/check-bill ───► DPDP Masker + Matching + Vay Vandana 70+ + IRDAI Letters
   ├── REST /api/check-medicine ► Jan Aushadhi Savings + Localized Sun/Moon Dosage Cards
   ├── POST /analyze-document ──► In-Memory Image Sanitizer + <0.75 OCR Confidence Gate
   └── NGO Queue & DPDP APIs ───► Consent Gate (403) + Firestore / Thread-Safe Local DB + Erasure
```

## Local Setup & Verification (`uv`)

```powershell
uv sync
uv run ruff check .
uv run pytest -v
uv run uvicorn main:app --host 127.0.0.1 --port 8080 --reload
```

*(Set `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION=us-central1`, and `gcloud auth application-default login` for live Vertex AI Gemini voice/vision. Voice defaults to `GEMINI_LIVE_MODEL=gemini-3.8-live` to support the selected Kannada voice language; optional `GOOGLE_MAPS_API_KEY` enables live Places API results.)*

## Cloud Run Deployment (`asia-south1`)

```bash
gcloud run deploy sahayata-health \
  --source . \
  --region asia-south1 \
  --platform managed \
  --allow-unauthenticated \
  --port 8080 \
  --set-env-vars GOOGLE_CLOUD_PROJECT=YOUR_PROJECT_ID,GOOGLE_CLOUD_LOCATION=us-central1,GEMINI_LIVE_MODEL=gemini-3.8-live,USE_LOCAL_DB=true
```
