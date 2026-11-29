# Tasks: Kisan Voice Agent (001-kisan-voice-agent)

**Input**: Design documents from `/specs/001-kisan-voice-agent/`  
**Prerequisites**: plan.md ✓, spec.md ✓, research.md ✓, data-model.md ✓, contracts/ ✓

---

## Phase 1: Setup (Repo Structure + Project Init)

**Purpose**: Create the full monorepo structure, environment config, and initial shells.

- [X] T001 Create backend directory structure: `backend/app/{models,services,tools,voice,api,ws}/`, `backend/{migrations,tests}/`
- [X] T002 Create frontend directory structure: `frontend/{app/dashboard,components,lib}/`
- [X] T003 [P] Create `scripts/` directory for cron and data fetch scripts
- [X] T004 Write `backend/requirements.txt` with all Python dependencies
- [X] T005 Write `backend/pyproject.toml` with project metadata
- [X] T006 Write `docker-compose.yml` for backend + frontend services
- [X] T007 Write `README.md` with project overview and quickstart
- [X] T008 Write `.env.example` with all required environment variables
- [X] T009 Write `frontend/package.json` with Next.js 14, Tailwind, TypeScript deps
- [X] T010 Write `frontend/tailwind.config.ts` and `frontend/tsconfig.json`

**Checkpoint**: Directory tree exists; npm install and pip install -r requirements.txt succeed.

---

## Phase 2: Foundational (DB + FastAPI + WebSocket)

**Purpose**: Core infrastructure that blocks all user stories.

- [X] T011 Write `backend/migrations/001_initial.sql` — All 9 tables from data-model.md
- [X] T012 Write `backend/app/config.py` — Pydantic BaseSettings with all env vars
- [X] T013 Write `backend/app/database.py` — Supabase async client init + health check
- [X] T014 Write `backend/app/ws/event_bus.py` — WebSocket connection manager + broadcast
- [X] T015 Write `backend/app/main.py` — FastAPI app: health route, WebSocket, router mounts, lifespan
- [X] T016 Write `backend/app/api/health.py` — Health router
- [X] T017 Write `frontend/app/layout.tsx` — Root Next.js layout with Tailwind
- [X] T018 Write `frontend/lib/websocket.ts` — useWebSocket hook with reconnection logic
- [X] T019 Write `frontend/app/page.tsx` — Root page redirecting to /dashboard

**Checkpoint**: `uvicorn app.main:app` starts; `GET /health` returns `{"status":"ok"}`; Next.js dev builds.

---

## Phase 3 [US1]: Farmer Memory + Missed-Call Callback

**Goal**: Farmer gives missed call → agent calls back → remembers farmer across calls.

- [X] T020 [P] [US1] Write `backend/app/models/farmer.py` — Pydantic models for all 9 tables
- [X] T021 [US1] Write `backend/app/services/farmer_service.py` — get_profile, save_profile, update_episode, delete_farmer
- [X] T022 [US1] Write `backend/app/tools/memory.py` — get_profile(), save_profile() tool wrappers emitting WS events
- [X] T023 [US1] Write `backend/app/api/farmer.py` — GET /farmer/{phone}, DELETE /farmer/{phone}
- [X] T024 [US1] Write `backend/app/api/webhook.py` — POST /webhook/call (Exotel/Plivo handler)
- [X] T025 [US1] Write `backend/app/voice/sarvam.py` — Sarvam AI STT/TTS client with Bhashini fallback
- [X] T026 [US1] Write `backend/app/voice/pipeline.py` — Pipecat pipeline (VAD→STT→LLM→TTS) with filler line
- [X] T027 [US1] Mount farmer and webhook routers in main.py

**Checkpoint**: POST /webhook/call queues outbound call; GET /farmer/{phone} returns profile; memory WS events fire.

---

## Phase 4 [US2]: Mandi Sell Advisor + Proactive Alerts

**Goal**: Farmer asks sell advice → ranked mandis + net profit + rain risk; proactive price alerts.

- [X] T028 [P] [US2] Write `backend/app/models/mandi.py` — Pydantic models for mandi data
- [X] T029 [US2] Write `backend/app/tools/weather.py` — rain_check() via Open-Meteo
- [X] T030 [US2] Write `backend/app/tools/mandi.py` — mandi_advice() with net profit calc, rain risk
- [X] T031 [US2] Write `scripts/fetch_mandi_data.py` — Nightly Agmarknet cache via data.gov.in
- [X] T032 [US2] Write `backend/app/services/alert_service.py` — schedule_alert(), trigger_outbound_call()
- [X] T033 [US2] Write `scripts/cron_alerts.py` — APScheduler cron: price jump + rain check → outbound call
- [X] T034 [US2] Write `backend/app/api/mandi.py` — GET /mandi/prices and POST /alert/simulate
- [X] T035 [US2] Mount mandi router in main.py

**Checkpoint**: mandi_advice() returns ranked mandis with net profit; rain_check() returns Open-Meteo data; simulate endpoint triggers WS event.

---

## Phase 5 [US3]: Scheme Navigator + PDF + WhatsApp

**Goal**: 4-5 questions → eligibility check → PDF → WhatsApp delivery.

- [X] T036 [P] [US3] Write `backend/app/models/scheme.py` — Pydantic models for scheme rules and eligibility
- [X] T037 [US3] Write `backend/app/tools/scheme.py` — check_eligibility() for PM-KISAN, PMFBY, KCC, RythuSiri
- [X] T038 [US3] Write `backend/app/tools/pdf_generator.py` — generate_scheme_pdf() via reportlab
- [X] T039 [US3] Write `backend/app/tools/whatsapp.py` — send_whatsapp() with dashboard fallback

**Checkpoint**: check_eligibility() returns structured result for all 4 schemes; PDF generated at file_path; WhatsApp fallback to dashboard works.

---

## Phase 6 [US4]: Live Glass-Box Dashboard

**Goal**: Full Next.js dashboard with all 5 panels consuming WebSocket events.

- [X] T040 [P] [US4] Write `frontend/app/dashboard/page.tsx` — Main dashboard shell with 5 panels
- [X] T041 [P] [US4] Write `frontend/components/TranscriptPanel.tsx` — Live transcript (vernacular + English subtitle)
- [X] T042 [P] [US4] Write `frontend/components/ToolTimeline.tsx` — Tool call events with source/date
- [X] T043 [P] [US4] Write `frontend/components/MemoryPanel.tsx` — Farmer memory state viewer
- [X] T044 [P] [US4] Write `frontend/components/ImpactLedger.tsx` — ₹ savings counter with assumptions
- [X] T045 [P] [US4] Write `frontend/components/AlertSimulator.tsx` — "Simulate Price Jump" button

**Checkpoint**: Dashboard loads at /dashboard; all 5 panels render; WS events update panels in real time.

---

## Phase 7: Voice Telephony Integration

**Goal**: Full missed-call → callback → Pipecat → Sarvam STT/TTS pipeline with real telephony.

- [X] T046 [US1] Update webhook.py to handle Exotel AND Plivo webhook formats
- [X] T047 [US1] Implement outbound call trigger via Plivo REST API in alert_service.py
- [X] T048 [US1] Add call logging to `calls` table in pipeline.py (started_at, ended_at, transcript)
- [X] T049 [US1] Add episode logging after each tool call in all tool wrappers

**Checkpoint**: End-to-end: missed call → Pipecat pipeline → STT → LLM extraction → tool → TTS → farmer hears reply; transcript appears on dashboard.

---

## Phase 8: Safety Test Suite

**Goal**: 30+ pytest test cases covering all safety and correctness requirements.

- [X] T050 Write `backend/tests/test_safety.py` — 30+ safety test cases:
  - Wrong units (grams vs quintals)
  - Missing mandi data for commodity
  - Stale price data (>24h)
  - Ineligible farmer (all schemes)
  - Prompt injection attempts
  - Aadhaar field rejection
  - Rain API timeout fallback
  - WhatsApp delivery fallback
  - Duplicate missed-call throttling
  - Number confirmation round-trip
- [X] T051 Write `backend/tests/test_tools.py` — Unit tests for all 7 tool functions
- [X] T052 Write `backend/tests/test_webhook.py` — Webhook handler tests for Exotel/Plivo formats

**Checkpoint**: pytest runs 30+ tests with ≥90% pass rate.

---

## Phase 9: Polish

**Goal**: README, noise testing notes, docker-compose verification.

- [X] T053 Update README.md with full setup, demo flow, architecture diagram
- [X] T054 Verify docker-compose up brings up all services; document any issues
- [X] T055 Add `backend/app/api/__init__.py` and all missing `__init__.py` files
- [X] T056 Run quickstart.md validation commands and document results

---

## Dependencies & Execution Order

- **Phase 1**: No dependencies — start immediately
- **Phase 2**: Depends on Phase 1 — BLOCKS all user story phases
- **Phase 3-6**: All depend on Phase 2; can proceed in parallel (different files)
- **Phase 7**: Depends on Phase 3
- **Phase 8**: Depends on Phases 3, 4, 5
- **Phase 9**: Depends on all prior phases

## Parallel Opportunities

- T020, T028, T036 (models): all parallel
- T040–T045 (dashboard components): all parallel
- T029, T031 (weather, mandi fetch): parallel
- T037, T038, T039 (scheme tools): sequential (pdf needs scheme, whatsapp needs pdf)
