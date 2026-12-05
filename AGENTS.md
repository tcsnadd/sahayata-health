# Workspace Rules: Hackathon AI Evaluator Standard

Whenever building, updating, or auditing any hackathon feature in this workspace, **always** run this two-part evaluation loop before declaring work complete:

## 1. Research Online First
- Use `search_web` to verify current best practices, official SDK signatures, security advisories, and judging rubric standards for the technologies in use (e.g., FastAPI, `google-genai` Live/Vision APIs, Cloud Run, WCAG accessibility).

## 2. Evaluate & Harden Against All 6 AI Evaluator Criteria
1. **Code Quality**:
   - Keep modules cleanly separated (avoid monolithic files), use full Python type hints and concise docstrings, ensure zero unused imports, and achieve `0` `ruff check` lint errors.
2. **Security**:
   - Enforce strict Pydantic v2 input validation (explicit `max_length`, numeric bounds `ge`/`le`, enum/action allowlists), HTML/XSS escaping on all dynamic UI renders, zero hardcoded secrets/API keys, HTTP security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `CSP`), and DPDP PII masking (`mask_pii` before AI, `mask_pii_display` on UI cards).
3. **Testing**:
   - Maintain a broad automated `pytest` suite (**30+ tests**) covering happy paths, boundary conditions, invalid/oversized inputs (`422`/`400`), negative security cases (`403` consent block, prompt injection, non-diagnostic guardrails), and mocked async WebSocket/AI tool flows.
4. **Efficiency**:
   - Load static JSON datasets once at startup in memory (never per-request disk reads), use thread-safe/atomic persistence, and keep all network/WebSocket/AI operations non-blocking `async` with proper `asyncio.Lock` synchronization on shared streams.
5. **Accessibility (A11y)**:
   - Provide semantic landmarks (`<header>`, `<main>`, `<aside>`), proper `aria-label`, `role`, `aria-pressed`, `aria-live="polite"` (on dynamic latency, voice status, and result regions), visible `:focus-visible` keyboard outlines, and WCAG AA readable contrast.
6. **Problem Alignment**:
   - Keep `README.md` clear and synchronized with a direct Problem-to-Feature-to-Code mapping table and copy-paste local `uv` + Cloud Run commands.
