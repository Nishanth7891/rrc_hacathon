# Kisan Voice Agent 🌾

> **Pitch:** "Farmers don't need another app. They need a phone call that gets the work done."

A voice-first agricultural agent for Indian farmers. Zero UI — farmer gives a missed call, agent calls back, speaks their language, remembers them across calls, and completes real tasks (mandi price advice, scheme eligibility, PDF delivery) — no app, no login, no screen navigation required.

---

## Architecture

```
Feature phone → missed call → Telephony (Exotel/Plivo) → POST /webhook/call → FastAPI
                                    │ load farmer profile (Supabase)
                                    ▼ outbound callback
 Audio ▶ VAD ▶ Sarvam STT ▶ intent extraction (Claude LLM)
                                    ▼
              Business logic (deterministic Python)
       ┌──────────────┬──────────────────┬────────────────────┐
       ▼              ▼                  ▼                    ▼
  Mandi advisor   Rain check         Scheme rules       Farmer memory
  (cached Agmarknet) (Open-Meteo)   (hardcoded Python)  (Supabase)
                                     ▼
         LLM phrases answer ▶ Sarvam TTS ▶ farmer hears reply
                                     ▼
       Events → WebSocket → Next.js dashboard   PDF (reportlab) → WhatsApp
```

## Features

| Feature | Description |
|---|---|
| **Missed-call callback** | Farmer gives missed call → agent calls back in <5s |
| **Farmer memory** | First call collects profile; repeat calls greet by name |
| **Mandi sell advisor** | Compares 3 nearest mandis, net profit formula, rain risk |
| **Proactive alerts** | Agent calls farmer first if price jumps >10% or heavy rain |
| **Scheme navigator** | PM-KISAN, PMFBY, KCC, RythuSiri eligibility + PDF checklist |
| **WhatsApp delivery** | PDF sent via WhatsApp Business API |
| **Glass-box dashboard** | Live transcript, tool timeline, farmer memory, impact ledger |
| **Safety test suite** | 30+ pytest cases covering edge cases and guardrails |

## Tech Stack

- **Backend**: Python 3.12, FastAPI, Pipecat (voice orchestration)
- **STT/TTS**: Sarvam AI (Bhashini fallback)
- **LLM**: Claude claude-3-5-haiku (extraction + phrasing ONLY — never numbers)
- **Database**: Supabase Postgres
- **Frontend**: Next.js 14 + Tailwind CSS + TypeScript
- **Mandi data**: Agmarknet via data.gov.in (cached nightly)
- **Weather**: Open-Meteo (free, no key)
- **PDF**: reportlab
- **Telephony**: Exotel/Plivo webhook
- **Scheduler**: APScheduler

## Quickstart

### 1. Setup

```bash
cp .env.example .env
# Fill in SUPABASE_URL, SUPABASE_KEY, SARVAM_API_KEY, ANTHROPIC_API_KEY
```

### 2. Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
psql $DATABASE_URL < migrations/001_initial.sql
uvicorn app.main:app --reload
```

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
# Open http://localhost:3000/dashboard
```

### 4. Docker Compose

```bash
docker-compose up --build
```

### 5. Test

```bash
cd backend
pytest tests/ -v
# Expected: 30+ tests, >90% pass rate
```

## Project Structure

```
rrc/
├── backend/
│   ├── app/
│   │   ├── main.py          # FastAPI entrypoint
│   │   ├── config.py        # Settings (Pydantic BaseSettings)
│   │   ├── database.py      # Supabase async client
│   │   ├── models/          # Pydantic models
│   │   ├── services/        # Business logic
│   │   ├── tools/           # Tool functions (all return {ok, data, source, as_of})
│   │   ├── voice/           # Pipecat pipeline + Sarvam client
│   │   ├── api/             # FastAPI routers
│   │   └── ws/              # WebSocket event bus
│   ├── migrations/
│   │   └── 001_initial.sql  # All 9 database tables
│   ├── tests/
│   │   ├── test_safety.py   # 30+ safety test cases
│   │   ├── test_tools.py    # Tool unit tests
│   │   └── test_webhook.py  # Webhook handler tests
│   └── requirements.txt
├── frontend/
│   ├── app/dashboard/page.tsx  # Main dashboard (5 panels)
│   ├── components/             # TranscriptPanel, ToolTimeline, etc.
│   └── lib/websocket.ts        # WS hook with reconnection
├── scripts/
│   ├── fetch_mandi_data.py     # Nightly Agmarknet cache
│   └── cron_alerts.py          # APScheduler price/rain alerts
├── specs/001-kisan-voice-agent/ # Full spec, plan, tasks, contracts
└── docker-compose.yml
```

## Safety Guardrails

1. **No Aadhaar storage** — Only yes/no bank linkage status
2. **No LLM numbers** — All prices/benefits from data sources
3. **Stale data disclosure** — Agent states cache date when >24h old
4. **Honest fallbacks** — API failures disclosed, not hidden
5. **Data deletion** — Farmer can say "delete my data" to remove all records
6. **Scope discipline** — No pesticide or crop disease advice

## Demo Flow (3 minutes)

1. Judge gives missed call → agent calls back, speaks in farmer's language
2. "Should I sell 15 quintals today?" → verdict on dashboard with ₹ impact
3. "Any scheme for me?" → 4 questions → PDF on WhatsApp
4. Press **Simulate Price Jump** → agent calls farmer unprompted
5. Show safety test pass rate and impact ledger

## API Endpoints

| Method | Path | Description |
|---|---|---|
| GET | /health | Health check |
| POST | /webhook/call | Telephony missed-call event |
| GET | /farmer/{phone} | Get farmer profile |
| DELETE | /farmer/{phone} | Delete farmer data |
| GET | /mandi/prices | Cached mandi prices |
| POST | /alert/simulate | Simulate price jump (demo) |
| WS | /ws/dashboard | Real-time event stream |

## Constitution

See [`.specify/memory/constitution.md`](.specify/memory/constitution.md) — 7 core principles governing all development decisions.

## Specs

See [`specs/001-kisan-voice-agent/`](specs/001-kisan-voice-agent/) for complete specification, plan, research notes, data model, and task list.
