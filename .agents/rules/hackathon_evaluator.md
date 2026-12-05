---
description: Always evaluate hackathon builds against the 6 AI Evaluator criteria plus online best-practice research.
trigger: always_on
---

Follow the 6-point Hackathon AI Evaluator standard defined in `AGENTS.md`:
1. Research current online best practices (`search_web`) for the relevant frameworks/APIs.
2. Verify & harden: (1) Code Quality (`ruff check` = 0 errors, modular, typed), (2) Security (Pydantic bounds/max_length, XSS escaping, security headers, DPDP PII masking, zero hardcoded secrets), (3) Testing (30+ `pytest` cases including negative/403/edge tests), (4) Efficiency (startup in-memory JSON caching, atomic safe persistence, async non-blocking I/O), (5) Accessibility (ARIA roles/live regions, `:focus-visible`, contrast), and (6) Problem Alignment (`README.md` feature matrix).
