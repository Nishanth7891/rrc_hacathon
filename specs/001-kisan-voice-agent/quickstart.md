# Quickstart: Kisan Voice Agent

**Date**: 2026-11-29

## Prerequisites

- Python 3.12+
- Node.js 20+
- Docker + docker-compose
- Supabase project (URL + key)
- Sarvam AI API key
- Anthropic API key

## 1. Clone & Setup

```bash
git clone <repo>
cd rrc
cp .env.example .env
# Fill in all env vars in .env
```

## 2. Backend Setup

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt

# Run DB migration
psql $DATABASE_URL < migrations/001_initial.sql

# Start backend
uvicorn app.main:app --reload --port 8000
```

**Verify**:
```bash
curl http://localhost:8000/health
# Expected: {"status":"ok","version":"1.0.0","uptime":...}
```

## 3. Frontend Setup

```bash
cd frontend
npm install
npm run dev
# Visit http://localhost:3000/dashboard
```

**Verify**: Dashboard loads with empty panels (no WebSocket events yet).

## 4. Test Mandi Data Cache

```bash
cd backend
python -m app.tools.mandi
# Should print cached price for onion in test state
```

**Verify**:
```bash
psql $DATABASE_URL -c "SELECT commodity, mandi, modal_price, price_date FROM mandi_prices LIMIT 5;"
```

## 5. Test Farmer Memory

```bash
# Start backend first
curl -X POST http://localhost:8000/farmer/test \
  -H "Content-Type: application/json" \
  -d '{"phone":"+919999999999","name":"Test Farmer","village":"Hubballi","state":"Karnataka"}'

curl http://localhost:8000/farmer/%2B919999999999
# Expected: farmer profile JSON
```

## 6. Test Scheme Eligibility

```bash
python -c "
import asyncio
from app.tools.scheme import check_eligibility
result = asyncio.run(check_eligibility('PM-KISAN', {
    'land_size': 2.0, 'land_unit': 'acre', 'state': 'Karnataka',
    'bank_aadhaar_linked': True, 'is_government_employee': False
}))
print(result)
"
# Expected: {ok: True, data: {eligible: True, reasons: [...], required_docs: [...]}}
```

## 7. Test PDF Generation

```bash
python -c "
import asyncio
from app.tools.pdf_generator import generate_scheme_pdf
result = asyncio.run(generate_scheme_pdf(
    'PM-KISAN',
    {'name': 'Ramu', 'village': 'Hubballi', 'district': 'Dharwad', 'state': 'Karnataka'},
    {'land_size': 2.0, 'bank_aadhaar_linked': True}
))
print(result)
"
# Expected: {ok: True, data: {file_path: '...', checklist: [...]}}
```

## 8. Test WebSocket Events

```bash
# Terminal 1: start backend
uvicorn app.main:app --reload

# Terminal 2: connect to WebSocket
python -c "
import asyncio, websockets, json
async def test():
    async with websockets.connect('ws://localhost:8000/ws/dashboard') as ws:
        msg = await ws.recv()
        print('Connected:', msg)
asyncio.run(test())
"
```

## 9. Test Safety Suite

```bash
cd backend
pytest tests/test_safety.py -v
# Expected: 30+ tests, >90% pass rate
```

## 10. Test Full Call Pipeline (Web Mic)

```bash
# Open http://localhost:3000/dashboard
# Click "Test Call" or use the web mic interface
# Speak: "Mera naam Ramu hai, main onion bechna chahta hoon"
# Dashboard should show transcript, tool calls, memory update
```

## 11. Docker Compose (Full Stack)

```bash
docker-compose up --build
# Backend: http://localhost:8000
# Frontend: http://localhost:3000
# Dashboard: http://localhost:3000/dashboard
```

## 12. Simulate Price Jump (Demo)

```bash
curl -X POST http://localhost:8000/alert/simulate \
  -H "Content-Type: application/json" \
  -d '{"farmer_phone":"+919999999999","commodity":"onion","price_jump_pct":15}'
# Expected: outbound call triggered, dashboard shows alert event
```
