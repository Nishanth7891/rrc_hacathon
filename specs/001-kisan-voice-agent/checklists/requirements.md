# Requirements Checklist: Kisan Voice Agent

## US-1: Missed-Call Callback + Farmer Memory
- [ ] FR-001: POST /webhook/call endpoint receives Exotel/Plivo events
- [ ] FR-002: get_profile(phone) + save_profile(fields) implemented with Supabase
- [ ] FR-003: Verbal consent collected on first call; stored as boolean
- [ ] FR-004: Data deletion on request (voice + API)
- [ ] FR-005: Sarvam AI STT with Bhashini fallback; handles 8kHz audio
- [ ] FR-006: Sarvam AI TTS; first audio byte ≤ 2s
- [ ] FR-007: Pipecat pipeline with VAD, barge-in, filler line
- [ ] FR-008: LLM used only for extraction/phrasing, never for numbers
- [ ] FR-027: Calls stored in `calls` table with transcript
- [ ] FR-028: Episodes logged to `episodes` table
- [ ] FR-029: 5 languages supported (Hindi, Kannada, Marathi, Telugu, Tamil)
- [ ] FR-031: Numbers confirmed back before action

## US-2: Mandi Sell Advisor
- [ ] FR-009: Agmarknet nightly cache via data.gov.in
- [ ] FR-010: mandi_advice() returns ranked mandis, net profit, rain-risk, price_date
- [ ] FR-011: rain_check() via Open-Meteo
- [ ] FR-012: Stale data disclosed if > 24h old
- [ ] FR-013: Proactive alerts cron (APScheduler) for price jumps + rain
- [ ] FR-030: No live mandi API during call

## US-3: Scheme Navigator
- [ ] FR-014: check_eligibility() uses hardcoded Python rules
- [ ] FR-015: Scheme rules in `scheme_rules` table with source_url + verified_on
- [ ] FR-016: generate_scheme_pdf() with reportlab
- [ ] FR-017: send_whatsapp() with SMS/dashboard fallback
- [ ] FR-032: Karnataka RythuSiri included

## US-4: Dashboard + Test Suite
- [ ] FR-018: WebSocket event bus; events within 500ms
- [ ] FR-019: Transcript panel (vernacular + English subtitle)
- [ ] FR-020: Tool timeline (tool, params, source, as_of, result)
- [ ] FR-021: Memory panel (live farmer profile)
- [ ] FR-022: Impact ledger recording
- [ ] FR-023: Dashboard ₹ display with assumptions
- [ ] FR-024: "Simulate Price Jump" button
- [ ] FR-025: 30+ safety pytest test cases

## Infrastructure
- [ ] FR-026: GET /health endpoint
- [ ] NFR-01: First audio latency < 2s verified
- [ ] NFR-04: No Aadhaar stored (verified in tests)
- [ ] NFR-05: All secrets in env vars; zero in source code
