# Implementation Plan: Kisan Voice Agent (001-kisan-voice-agent)

**Version**: 1.0.0  
**Date**: 2026-11-29  
**Branch**: 001-kisan-voice-agent  
**Spec**: [spec.md](./spec.md)  
**Constitution**: v1.0.0

---

## 1. Tech Stack

| Layer | Technology | Version / Notes |
|---|---|---|
| Backend runtime | Python | 3.12 |
| Web framework | FastAPI | 0.111+ |
| Voice orchestration | Pipecat | 0.0.47+ |
| STT/TTS | Sarvam AI | REST API v1 |
| STT fallback | Bhashini | REST API |
| LLM | Anthropic Claude | claude-3-5-haiku (extraction + phrasing only) |
| Telephony | Exotel / Plivo | Webhook-based missed-call callback |
| Database | Supabase Postgres | supabase-py 2.x async client |
| PDF generation | reportlab | 4.x |
| Weather | Open-Meteo | Free, no key required |
| Mandi data | Agmarknet via data.gov.in | Nightly cache |
| WhatsApp | WhatsApp Business API | Sandbox fallback to dashboard |
| Scheduler | APScheduler | 3.x, asyncio |
| Frontend | Next.js 14 + React 18 | App Router |
| Styling | Tailwind CSS | 3.x |
| Real-time | WebSocket (native FastAPI) | starlette.websockets |
| Testing | pytest + pytest-asyncio | 8.x |
| Containerization | Docker + docker-compose | v3.9 |

---

## 2. Monorepo Structure

```
d:\rrc\
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py              # FastAPI app entrypoint
│   │   ├── config.py            # Pydantic BaseSettings
│   │   ├── database.py          # Supabase async client
│   │   ├── models/              # Pydantic data models
│   │   │   ├── farmer.py
│   │   │   ├── mandi.py
│   │   │   └── scheme.py
│   │   ├── services/            # Business logic
│   │   │   ├── farmer_service.py
│   │   │   └── alert_service.py
│   │   ├── tools/               # Tool functions (all return {ok, data, source, as_of})
│   │   │   ├── memory.py
│   │   │   ├── mandi.py
│   │   │   ├── weather.py
│   │   │   ├── scheme.py
│   │   │   ├── pdf_generator.py
│   │   │   └── whatsapp.py
│   │   ├── voice/               # Pipecat pipeline
│   │   │   ├── pipeline.py
│   │   │   └── sarvam.py
│   │   ├── api/                 # FastAPI routers
│   │   │   ├── health.py
│   │   │   ├── webhook.py
│   │   │   └── farmer.py
│   │   └── ws/                  # WebSocket event bus
│   │       └── event_bus.py
│   ├── migrations/
│   │   └── 001_initial.sql
│   ├── tests/
│   │   ├── test_tools.py
│   │   ├── test_safety.py
│   │   └── test_webhook.py
│   ├── requirements.txt
│   └── pyproject.toml
├── frontend/
│   ├── app/
│   │   ├── layout.tsx
│   │   ├── page.tsx
│   │   └── dashboard/
│   │       └── page.tsx
│   ├── components/
│   │   ├── TranscriptPanel.tsx
│   │   ├── ToolTimeline.tsx
│   │   ├── MemoryPanel.tsx
│   │   ├── ImpactLedger.tsx
│   │   └── AlertSimulator.tsx
│   ├── lib/
│   │   └── websocket.ts
│   ├── package.json
│   ├── tailwind.config.ts
│   └── tsconfig.json
├── scripts/
│   ├── fetch_mandi_data.py      # Nightly Agmarknet cache
│   └── cron_alerts.py           # APScheduler price/rain alerts
├── specs/
│   └── 001-kisan-voice-agent/   # (this directory)
├── docker-compose.yml
└── README.md
```

---

## 3. Database Schema (from §7)

All 8 tables as defined in FINAL_PROJECT.md:

### farmers
```sql
farmers(
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  phone text UNIQUE NOT NULL,
  name text,
  language text DEFAULT 'hi',      -- ISO 639-1 code
  village text,
  district text,
  state text,
  lat numeric,
  lng numeric,
  land_size numeric,
  land_unit text DEFAULT 'acre',
  bigha_to_ha numeric DEFAULT 0.25,
  consent boolean DEFAULT false,
  created_at timestamptz DEFAULT now()
)
```

### crops
```sql
crops(
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  farmer_id uuid REFERENCES farmers(id) ON DELETE CASCADE,
  crop text NOT NULL,
  quantity_quintal numeric,
  active boolean DEFAULT true
)
```

### episodes
```sql
episodes(
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  farmer_id uuid REFERENCES farmers(id) ON DELETE CASCADE,
  kind text NOT NULL,              -- 'mandi_query', 'scheme_check', 'greeting', etc.
  summary text,
  payload jsonb,
  created_at timestamptz DEFAULT now()
)
```

### mandis
```sql
mandis(
  name text PRIMARY KEY,
  state text NOT NULL,
  district text,
  lat numeric,
  lng numeric
)
```

### mandi_prices
```sql
mandi_prices(
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  commodity text NOT NULL,
  mandi text REFERENCES mandis(name),
  state text,
  modal_price numeric,
  min_price numeric,
  max_price numeric,
  price_date date NOT NULL,
  fetched_at timestamptz DEFAULT now()
)
```
*Index: (commodity, state, price_date DESC)*

### scheme_rules
```sql
scheme_rules(
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  scheme text NOT NULL,            -- 'PM-KISAN', 'PMFBY', 'KCC', 'RythuSiri'
  rule_json jsonb NOT NULL,        -- eligibility rules as structured JSON
  source_url text NOT NULL,
  verified_on date NOT NULL
)
```

### calls
```sql
calls(
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  farmer_id uuid REFERENCES farmers(id),
  mode text NOT NULL,              -- 'inbound', 'outbound', 'web_mic'
  transcript jsonb,                -- [{speaker, text, lang, timestamp}]
  started_at timestamptz DEFAULT now(),
  ended_at timestamptz
)
```

### alerts
```sql
alerts(
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  farmer_id uuid REFERENCES farmers(id) ON DELETE CASCADE,
  type text NOT NULL,              -- 'price_jump', 'rain_risk'
  condition_json jsonb NOT NULL,
  last_triggered timestamptz
)
```

### impact_ledger
```sql
impact_ledger(
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  farmer_id uuid REFERENCES farmers(id),
  call_id uuid REFERENCES calls(id),
  kind text NOT NULL,              -- 'mandi_savings', 'scheme_found', 'application_prepared'
  amount_inr numeric,
  assumptions jsonb,
  created_at timestamptz DEFAULT now()
)
```

---

## 4. Tool Contracts (from §8)

All tools return: `{"ok": bool, "data": any, "source": str, "as_of": str (ISO date)}`

### memory.py
```python
async def get_profile(phone: str) -> ToolResult
async def save_profile(phone: str, fields: dict) -> ToolResult
```

### mandi.py
```python
async def mandi_advice(
    commodity: str,
    quantity: float,     # in quintals
    farmer_id: str
) -> ToolResult
# Returns: {mandis: [{name, modal_price, net_profit, distance_km}], best_mandi, rain_risk, price_date}
```

### weather.py
```python
async def rain_check(
    lat: float,
    lng: float,
    hours: int = 48
) -> ToolResult
# Returns: {rain_expected: bool, probability: float, window_hours: int}
```

### scheme.py
```python
async def check_eligibility(
    scheme: str,
    answers: dict   # {land_size, crop, state, bank_aadhaar_linked, ...}
) -> ToolResult
# Returns: {eligible: bool, reasons: [str], required_docs: [str]}
```

### pdf_generator.py
```python
async def generate_scheme_pdf(
    scheme: str,
    profile: dict,
    answers: dict
) -> ToolResult
# Returns: {file_path: str, checklist: [str]}
```

### whatsapp.py
```python
async def send_whatsapp(
    phone: str,
    file_path: str
) -> ToolResult
# Returns: {delivered: bool, method: 'whatsapp'|'sms'|'dashboard'}
```

### alert_service.py
```python
async def schedule_alert(farmer_id: str, condition: dict) -> ToolResult
async def trigger_outbound_call(farmer_id: str, reason: str) -> None
```

---

## 5. WebSocket Event Schema

All events have the shape:
```json
{
  "event": "<event_type>",
  "timestamp": "<ISO-8601>",
  "call_id": "<uuid>",
  "data": {}
}
```

Event types:
- `transcript_update` — `{speaker, text, lang, english_subtitle}`
- `tool_called` — `{tool, params, source, as_of, result}`
- `memory_updated` — `{farmer_id, field, old_value, new_value}`
- `impact_recorded` — `{kind, amount_inr, assumptions}`
- `alert_triggered` — `{farmer_id, type, condition}`

---

## 6. Build Order (from §9)

| Phase | Description | Dependencies |
|---|---|---|
| Phase 1 | Setup: repo structure, Supabase, env, Next.js shell | None |
| Phase 2 | Foundational: migrations, FastAPI skeleton, WebSocket bus | Phase 1 |
| Phase 3 (US1) | Farmer memory + missed-call callback | Phase 2 |
| Phase 4 (US2) | Mandi advisor + proactive cron alerts | Phase 3 |
| Phase 5 (US3) | Scheme navigator + PDF + WhatsApp | Phase 3 |
| Phase 6 (US4) | Next.js dashboard (all panels) | Phase 2 (WS) |
| Phase 7 | Voice telephony integration | Phase 3, 4, 5 |
| Phase 8 | Safety test suite (30-50 cases) | Phase 3, 4, 5 |
| Phase 9 | Polish: noise testing, README, backup video | All |

---

## 7. API Endpoints

| Method | Path | Description |
|---|---|---|
| GET | /health | Health check |
| POST | /webhook/call | Telephony missed-call event |
| GET | /farmer/{phone} | Get farmer profile |
| DELETE | /farmer/{phone} | Delete farmer data |
| GET | /mandi/prices | Get cached mandi prices |
| POST | /alert/simulate | Simulate price jump (demo) |
| WebSocket | /ws/dashboard | Real-time event stream |

---

## 8. Environment Variables

```env
# Supabase
SUPABASE_URL=
SUPABASE_KEY=

# Sarvam AI
SARVAM_API_KEY=

# Claude LLM
ANTHROPIC_API_KEY=

# Telephony
EXOTEL_SID=
EXOTEL_TOKEN=
EXOTEL_CALLER_ID=

# WhatsApp
WHATSAPP_API_URL=
WHATSAPP_API_TOKEN=

# Agmarknet
DATA_GOV_API_KEY=

# App
APP_ENV=development
APP_PORT=8000
FRONTEND_URL=http://localhost:3000
```
