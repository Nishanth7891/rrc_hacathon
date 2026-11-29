# Research: Kisan Voice Agent

**Date**: 2026-11-29  
**Scope**: Integration patterns for all external services used in the project.

---

## 1. Sarvam AI STT/TTS

**Base URL**: `https://api.sarvam.ai`

### Speech-to-Text (STT)
```python
# POST /speech-to-text
# Content-Type: multipart/form-data
import httpx

async def transcribe(audio_bytes: bytes, language: str) -> str:
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://api.sarvam.ai/speech-to-text",
            headers={"api-subscription-key": SARVAM_API_KEY},
            files={"file": ("audio.wav", audio_bytes, "audio/wav")},
            data={"language_code": language, "model": "saarika:v2"}
        )
        return response.json()["transcript"]

# Language codes: hi-IN, kn-IN, mr-IN, te-IN, ta-IN
```

### Text-to-Speech (TTS)
```python
# POST /text-to-speech
async def synthesize(text: str, language: str) -> bytes:
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://api.sarvam.ai/text-to-speech",
            headers={"api-subscription-key": SARVAM_API_KEY},
            json={
                "inputs": [text],
                "target_language_code": language,
                "speaker": "meera",
                "model": "bulbul:v1",
                "enable_preprocessing": True
            }
        )
        # Returns base64-encoded WAV
        import base64
        return base64.b64decode(response.json()["audios"][0])
```

### Bhashini Fallback
- Bhashini ULCA API: `https://dhruva-api.bhashini.gov.in/services/inference/pipeline`
- Requires ULCA API key
- Slower but free; use only when Sarvam returns 5xx

---

## 2. Pipecat Voice Pipeline

Pipecat orchestrates the STT → LLM → TTS loop with:
- **VAD**: Silero VAD for voice activity detection
- **Barge-in**: Interrupt TTS when farmer starts speaking
- **Filler**: Play a short audio while tools execute

```python
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.processors.frameworks.langchain import LangchainProcessor
from pipecat.transports.network.websocket_server import WebsocketServerTransport

async def build_pipeline(transport, sarvam_stt, llm, sarvam_tts):
    pipeline = Pipeline([
        transport.input(),           # audio frames in
        sarvam_stt,                  # STT frames
        llm,                         # text frames (with tool calls)
        sarvam_tts,                  # audio frames out
        transport.output(),          # audio frames out
    ])
    return pipeline
```

**Key considerations**:
- Use `WebsocketServerTransport` for web-mic; `ExotelTransport` or similar for telephony
- Filler line: inject pre-recorded audio frame while `mandi_advice` executes
- Barge-in: `allow_interruptions=True` on transport

---

## 3. Agmarknet API (data.gov.in)

**API URL**: `https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070`  
**Auth**: `api-key` query param

```python
import httpx
from datetime import date

async def fetch_mandi_prices(commodity: str, state: str, api_key: str):
    async with httpx.AsyncClient() as client:
        response = await client.get(
            "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070",
            params={
                "api-key": api_key,
                "format": "json",
                "limit": 1000,
                "filters[commodity]": commodity,
                "filters[state]": state,
            },
            timeout=30.0
        )
        return response.json()["records"]
```

**Nightly cache strategy**:
1. APScheduler runs `fetch_mandi_data.py` at 23:00 IST daily
2. Fetches top commodities (onion, potato, tomato, wheat, rice, cotton) for major states
3. Upserts into `mandi_prices` table with `price_date` = today
4. Marks old records as stale via `fetched_at` timestamp
5. If API fails, keeps existing data and logs error

---

## 4. Open-Meteo Weather API

**URL**: `https://api.open-meteo.com/v1/forecast`  
**Free, no key required**

```python
async def rain_check(lat: float, lng: float, hours: int = 48) -> dict:
    async with httpx.AsyncClient() as client:
        response = await client.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lng,
                "hourly": "precipitation_probability,precipitation",
                "forecast_days": max(1, hours // 24 + 1),
            },
            timeout=10.0
        )
        data = response.json()
        # Parse next `hours` hours for rain probability > 40%
        hourly = data["hourly"]
        rain_probs = hourly["precipitation_probability"][:hours]
        max_prob = max(rain_probs) if rain_probs else 0
        return {
            "rain_expected": max_prob >= 40,
            "probability": max_prob / 100,
            "window_hours": hours
        }
```

---

## 5. Exotel/Plivo Webhook Patterns

### Exotel Missed-Call Callback
```python
# Exotel sends POST to /webhook/call with:
# From: farmer phone, To: our number, Direction: inbound, Status: completed (missed)

@router.post("/webhook/call")
async def handle_call(
    From: str = Form(...),
    To: str = Form(...),
    Direction: str = Form(...),
    Status: str = Form(...)
):
    if Direction == "inbound" and Status in ("completed", "no-answer"):
        # Trigger outbound callback
        await trigger_outbound_call(farmer_phone=From)
```

### Plivo Outbound Call
```python
import plivo

client = plivo.RestClient(auth_id=PLIVO_AUTH_ID, auth_token=PLIVO_AUTH_TOKEN)
response = client.calls.create(
    from_=PLIVO_CALLER_ID,
    to_=farmer_phone,
    answer_url=f"{APP_URL}/voice/answer",
    answer_method="POST"
)
```

---

## 6. Supabase Python Client

```python
from supabase import create_client, Client
from supabase.client import AsyncClient

supabase: AsyncClient = create_client(SUPABASE_URL, SUPABASE_KEY)

# Get farmer profile
async def get_profile(phone: str):
    result = await supabase.table("farmers").select("*").eq("phone", phone).maybe_single().execute()
    return result.data

# Upsert farmer
async def save_profile(phone: str, fields: dict):
    result = await supabase.table("farmers").upsert({"phone": phone, **fields}).execute()
    return result.data

# Insert episode
async def log_episode(farmer_id: str, kind: str, summary: str, payload: dict):
    await supabase.table("episodes").insert({
        "farmer_id": farmer_id,
        "kind": kind,
        "summary": summary,
        "payload": payload
    }).execute()
```

---

## 7. ReportLab PDF Generation

```python
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table

def generate_scheme_pdf(scheme: str, profile: dict, answers: dict, output_path: str):
    doc = SimpleDocTemplate(output_path, pagesize=A4)
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph(f"<b>{scheme} - Eligibility Summary</b>", styles['Title']))
    story.append(Spacer(1, 12))
    story.append(Paragraph(f"Farmer: {profile.get('name', 'Unknown')}", styles['Normal']))
    story.append(Paragraph(f"Village: {profile.get('village', '')}, {profile.get('district', '')}", styles['Normal']))
    story.append(Spacer(1, 12))

    # Document checklist
    checklist_data = [["Required Documents", "Status"]]
    for doc_name in get_required_docs(scheme, answers):
        checklist_data.append([doc_name, "☐ Collect before visiting CSC"])

    t = Table(checklist_data, colWidths=[350, 150])
    story.append(t)

    doc.build(story)
    return output_path
```

---

## 8. WhatsApp Business API

```python
# Meta Cloud API (or provider like Gupshup/Infobip)
async def send_whatsapp(phone: str, file_path: str) -> dict:
    async with httpx.AsyncClient() as client:
        # Upload media first
        upload_response = await client.post(
            f"{WHATSAPP_API_URL}/media",
            headers={"Authorization": f"Bearer {WHATSAPP_API_TOKEN}"},
            files={"file": open(file_path, "rb")},
            data={"type": "application/pdf"}
        )
        media_id = upload_response.json()["id"]

        # Send document message
        response = await client.post(
            f"{WHATSAPP_API_URL}/messages",
            headers={"Authorization": f"Bearer {WHATSAPP_API_TOKEN}"},
            json={
                "messaging_product": "whatsapp",
                "to": phone,
                "type": "document",
                "document": {"id": media_id, "caption": "Your scheme application checklist"}
            }
        )
        return {"delivered": response.status_code == 200, "method": "whatsapp"}
```

**Fallback**: If status != 200, store file URL in dashboard and send SMS with link.

---

## 9. APScheduler Cron Patterns

```python
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

scheduler = AsyncIOScheduler()

# Nightly mandi data fetch at 23:00 IST (17:30 UTC)
scheduler.add_job(
    fetch_mandi_data,
    CronTrigger(hour=17, minute=30, timezone="UTC"),
    id="nightly_mandi_fetch"
)

# Price/rain alert check every morning at 06:00 IST (00:30 UTC)
scheduler.add_job(
    check_and_trigger_alerts,
    CronTrigger(hour=0, minute=30, timezone="UTC"),
    id="morning_alert_check"
)

scheduler.start()
```

---

## 10. WebSocket Events with Next.js

### Backend (FastAPI)
```python
from fastapi import WebSocket
from typing import List

class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    async def broadcast(self, message: dict):
        import json
        for connection in self.active_connections:
            try:
                await connection.send_text(json.dumps(message))
            except Exception:
                self.active_connections.remove(connection)
```

### Frontend (Next.js)
```typescript
// lib/websocket.ts
import { useEffect, useRef, useState } from 'react'

export function useWebSocket(url: string) {
  const [events, setEvents] = useState<any[]>([])
  const ws = useRef<WebSocket | null>(null)

  useEffect(() => {
    ws.current = new WebSocket(url)
    ws.current.onmessage = (e) => {
      const event = JSON.parse(e.data)
      setEvents(prev => [...prev, event])
    }
    return () => ws.current?.close()
  }, [url])

  return events
}
```
