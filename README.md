# 🌾 Kisan Voice — AI Agri Agent for Indian Farmers

> **Stage 1 MVP — Hackathon Demo Build**
> *Still needs production polish, but fully functional for a live demo session.*

A **voice-first AI agent** that helps Indian farmers make smarter decisions — when to sell their crop at the mandi, which government scheme they qualify for, and proactive price alerts. Judges scan a QR code on their phone, "receive a call" from the agent, and talk to it in Hindi or English. The laptop shows a live glass-box dashboard.

---

## 🎥 Demo Flow (3 minutes)

```
Judge scans QR on phone
  → taps "Join Demo"
  → picks language (हिन्दी / English)
  → hears agent greeting + consent line
  → says their name + village
  → asks: "प्याज आज बेचूँ? 15 क्विंटल, लासलगाँव"
  → gets sell/hold verdict + live mandi price sources

Presenter clicks "Simulate Price Jump" on dashboard
  → judge's phone rings (incoming call!)
  → answers — agent remembers them by name & crop
  → opens with real price jump alert
```

---

## 🏗️ Architecture

```
Phone (browser)                 Laptop
─────────────────               ────────────────────────
/call  (Next.js)                /dashboard (Next.js)
  │  tap-to-talk                  │  transcript panel
  │  WebSpeech fallback           │  tool timeline
  │  bilingual subtitles          │  memory panel
  ▼                               │  demo controls (QR, buttons)
Backend (FastAPI, port 8000) ◄──WebSocket──┘
  │
  ├── Groq LLM  (llama-3.3-70b-versatile)
  ├── Sarvam AI  (Hindi STT/TTS — optional, falls back to browser WebSpeech)
  ├── Open-Meteo (rain alerts — free, no key)
  ├── Agmarknet / data.gov.in  (mandi prices)
  └── In-memory session store  (ephemeral, wiped on reset)
```

---

## ⚡ Quick Start (5 minutes)

### Prerequisites

| Tool | Version | Install |
|---|---|---|
| Python | 3.11.x | [python.org](https://www.python.org) |
| Node.js | 18+ | [nodejs.org](https://nodejs.org) |
| cloudflared | latest | [Download](https://developers.cloudflare.com/cloudflare-one/connections/connect-apps/install-and-setup/installation/) |
| ffmpeg | any | `winget install ffmpeg` or `brew install ffmpeg` |

### 1. Clone & Setup

```bash
git clone https://github.com/Nishanth7891/rrc_hacathon.git
cd rrc_hacathon
```

### 2. Configure Environment

```bash
cp .env.example .env
```

Open `.env` and fill in **only these two** (minimum to run):

```env
GROQ_API_KEY=gsk_...        # Get free at console.groq.com
SARVAM_API_KEY=...           # Get free at sarvam.ai  (optional — demo works without it)
```

Everything else defaults are fine for the demo.

### 3. Start Backend

```bash
cd backend

# Windows
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy ..\env .env
.venv\Scripts\uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Mac/Linux
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp ../.env .env
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Health check → `http://localhost:8000/health` should return `{"status":"ok"}`

### 4. Start Frontend

```bash
cd frontend
npm install
npm run build
npm start -- -H 0.0.0.0 -p 3000
```

Dashboard → `http://localhost:3000/dashboard`

### 5. Start HTTPS Tunnel (required for phone mic)

Phones block microphone on plain HTTP. Run cloudflared to get HTTPS for free:

```bash
# Terminal 1 — Frontend tunnel
cloudflared tunnel --url http://localhost:3000

# Terminal 2 — Backend tunnel  
cloudflared tunnel --url http://localhost:8000
```

You'll get two URLs like:
```
https://abc-frontend.trycloudflare.com   ← this is the judge's QR link
https://xyz-backend.trycloudflare.com    ← copy this
```

### 6. Update Frontend with Tunnel URLs

Edit `frontend/.env.local`:

```env
NEXT_PUBLIC_API_URL=https://xyz-backend.trycloudflare.com
NEXT_PUBLIC_WS_URL=wss://xyz-backend.trycloudflare.com/ws/dashboard
NEXT_PUBLIC_CALL_URL=https://abc-frontend.trycloudflare.com/call
```

Then rebuild frontend:
```bash
cd frontend
npm run build
npm start -- -H 0.0.0.0 -p 3000
```

### 7. Verify Everything

```bash
cd backend
python scripts/check_env.py
```

Should show:
```
✅ Groq          OK  (llama-3.3-70b-versatile)
⚠️  Sarvam        MISSING  (browser WebSpeech fallback active)
✅ Open-Meteo    REACHABLE
✅ ffmpeg        FOUND
⏭️  Telephony     SKIPPED  (TELEPHONY_ENABLED=false)
```

---

## 📱 Judge Experience

1. **Open** `https://abc-frontend.trycloudflare.com/call` on phone (or scan QR from dashboard)
2. **Tap "Join Demo"** — unlocks microphone
3. **Choose language** — हिन्दी or English
4. **Talk** using the big "Tap to Talk" button, or use quick-reply chips, or type in the text box
5. **Try saying:**
   - `"हाँ, मैं सहमत हूँ"` (consent)
   - `"मेरा नाम राहुल है"` (name)
   - `"लासलगाँव"` (village)
   - `"15 क्विंटल प्याज का भाव बताओ"` (sell advice)
   - `"कोई सरकारी योजना है?"` (scheme check)

---

## 💻 Presenter Dashboard

Open `http://localhost:3000/dashboard` on the laptop.

| Button | What it does |
|---|---|
| **Simulate Missed Call** | Phone rings → judge answers → fresh onboarding |
| **Simulate Price Jump** | Phone rings → agent opens with price alert, remembers judge |
| **Simulate Rain Warning** | Phone rings → rain advisory for judge's crop area |
| **Reset Demo** | Wipes ALL sessions — start fresh for next judge |
| **QR Code** | Auto-generated for the call URL — paste tunnel URL in input box |

---

## 🧪 Running Tests

```bash
cd backend
.venv\Scripts\python -m pytest -v        # Windows
# or
python -m pytest -v                       # Mac/Linux
```

Expected: **45 tests pass, 0 fail**

Tests cover:
- Fresh session has zero state (no name/crop/village)
- Two sessions never share data
- Full onboarding flow: consent → name → village → mandi advice
- Second call remembers judge by name and crop
- Simulate missed call / price jump / rain → ring event fires
- Reset demo wipes everything
- Audio endpoint accepts webm and mp4 (mobile formats)

---

## 🌍 What's Real vs Simulated

| Feature | Status |
|---|---|
| LLM responses (Groq) | ✅ Real — calls live Groq API |
| Mandi prices (Agmarknet) | ✅ Real — data.gov.in API |
| Rain data (Open-Meteo) | ✅ Real — free weather API |
| Hindi STT/TTS (Sarvam) | ✅ Real if key set, else browser WebSpeech |
| "Missed call" ring | 🎭 Simulated — WebSocket push from dashboard |
| "Price jump" alert | 🎭 Simulated — demo button triggers real alert rule |
| Memory across calls | ✅ Real — in-memory session store |
| Telephony (Exotel/Plivo) | ⏭️ Disabled — planned post-KYC |
| WhatsApp alerts | ⏭️ Disabled — planned post-KYC |

---

## 📁 Project Structure

```
rrc_hacathon/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, CORS, routers
│   │   ├── config.py            # All settings + env flags
│   │   ├── api/
│   │   │   ├── call_router.py   # /api/call/* — session, turn, alerts
│   │   │   ├── health.py
│   │   │   └── farmer.py
│   │   ├── voice/
│   │   │   ├── pipeline.py      # Groq LLM dialog engine
│   │   │   └── sarvam.py        # STT/TTS with webm/mp4 support
│   │   └── services/
│   │       └── session_service.py  # In-memory ephemeral sessions
│   ├── tests/
│   │   └── test_demo_flow.py    # 45 tests
│   └── requirements.txt
├── frontend/
│   ├── app/
│   │   ├── call/page.tsx        # Mobile /call UI (tap-to-talk, ring screen)
│   │   └── dashboard/page.tsx   # Laptop dashboard
│   ├── components/
│   │   └── DemoControls.tsx     # QR, simulate buttons, reset
│   └── .env.local               # Tunnel URLs go here
├── scripts/
│   ├── check_env.py             # Pre-demo status check
│   ├── run_demo.sh              # Linux/Mac one-command start
│   └── run_demo.bat             # Windows one-command start
├── DEMO_SCRIPT.md               # Click-by-click 3-min demo guide
├── .env.example                 # Copy to .env and fill keys
└── docker-compose.yml           # (Coming soon)
```

---

## 🔑 API Keys Needed

| Key | Where to Get | Required? |
|---|---|---|
| `GROQ_API_KEY` | [console.groq.com](https://console.groq.com) — free | **YES** |
| `SARVAM_API_KEY` | [sarvam.ai](https://sarvam.ai) — free tier | No (browser fallback) |
| `DATA_GOV_API_KEY` | [data.gov.in](https://data.gov.in) — free | No (cached demo data) |
| Supabase | [supabase.com](https://supabase.com) — free tier | No (in-memory fallback) |

No credit card. No company account. Everything free-tier.

---

## 🚧 Stage 1 MVP — What's Still Missing

This is a **working hackathon demo**, not production. Here's what needs work before real-world use:

### High Priority
- [ ] **Real telephony** — Exotel/Plivo integration (code exists, needs KYC + account)
- [ ] **Persistent database** — Currently in-memory (Supabase integration stubbed)
- [ ] **Sarvam STT robustness** — Better audio chunking for noisy farm environments
- [ ] **Agmarknet reliability** — data.gov.in rate limits; needs caching layer
- [ ] **Docker Compose** — One-command production deploy

### Medium Priority
- [ ] **WhatsApp alerts** — Code disabled, needs WhatsApp Business API approval
- [ ] **Offline mode** — Feature phone SMS fallback
- [ ] **Multi-crop support** — Currently best for onion/tomato/wheat; needs more produce
- [ ] **More Indian languages** — Marathi works; Tamil, Telugu, Punjabi planned
- [ ] **Scheme PDF generation** — Working for PM-Kisan; needs 10 more schemes
- [ ] **Auth & farmer profiles** — Currently anonymous sessions

### Nice to Have
- [ ] Real QR code routing (not just the demo tunnel URL)
- [ ] Raspberry Pi deployment for village kiosk mode
- [ ] Voice-only mode (no screen, pure phone call UX)

---

## 🤝 For Teammates — Vibe Coding Guide

### Where to Add New Features

| I want to... | Go to |
|---|---|
| Change what the agent says | `backend/app/voice/pipeline.py` → `_build_system_prompt()` |
| Add a new API data source | `backend/app/services/` → create new service file |
| Add a new dashboard panel | `frontend/app/dashboard/page.tsx` |
| Add a new demo simulation button | `frontend/components/DemoControls.tsx` |
| Add a new API endpoint | `backend/app/api/call_router.py` |
| Change the onboarding flow | `backend/app/voice/pipeline.py` → `_get_onboarding_response()` |
| Add a new language | `backend/app/voice/pipeline.py` → language detection map |
| Add a new government scheme | `backend/app/services/scheme_service.py` |

### Key Dev Rules
1. **LLM = Groq only** (`llama-3.3-70b-versatile`). Never Anthropic/Claude/OpenAI.
2. **Python venv**: Always use `backend/.venv/Scripts/python` (Windows) or `backend/.venv/bin/python` (Mac). Root Python may be broken.
3. **PowerShell**: Use `;` not `&&` between commands.
4. **No real phone numbers** stored — demo uses fake placeholder phone IDs.
5. **Run tests after any backend change**: `cd backend; python -m pytest -v`
6. **Rebuild frontend after any .tsx change**: `cd frontend; npm run build; npm start -- -H 0.0.0.0 -p 3000`

### Common Gotchas
- **Mic blocked on phone?** → Must use HTTPS tunnel URL, not `http://192.168.x.x`
- **Backend .env out of sync?** → `copy .env backend/.env` (Windows) or `cp .env backend/.env` (Mac)
- **Frontend showing old code?** → Delete `frontend/.next/` then rebuild
- **Tunnel URL changed?** → Update `frontend/.env.local`, rebuild frontend
- **WebSocket not connecting?** → Check `NEXT_PUBLIC_WS_URL` starts with `wss://` (not `ws://`) for HTTPS tunnels

---

## 📜 Honest Pitch Lines

> *"The demo uses a browser call — same agent, same LLM, same mandi data. The only missing piece is a telephony provider like Exotel, which requires a company KYC. That's the next step after validation."*

> *"Every piece of data you see is real: Agmarknet mandi prices, Open-Meteo rain data, government scheme rules. The 'missed call' ring is simulated for the demo."*

> *"Cost per call with real telephony: ~₹0.50 STT + ₹0.30 TTS + ₹0.10 LLM + ₹1.50 Exotel = ~₹2.40 per 2-minute call. Free-tier covers hundreds of demo calls."*

---

## 📄 License

MIT — Build on it, fork it, make it better for farmers.

---

*Built for [Hackathon Name] · November 2026 · Team RRC*
