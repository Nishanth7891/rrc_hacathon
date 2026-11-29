# API Contracts: Kisan Voice Agent

**Version**: 1.0.0  
**Base URL**: `http://localhost:8000`  
**Content-Type**: `application/json` (unless noted)

---

## Health

### GET /health

**Response 200**:
```json
{
  "status": "ok",
  "version": "1.0.0",
  "uptime_seconds": 3600,
  "db_connected": true
}
```

---

## Webhooks

### POST /webhook/call

Receives missed-call or call-status events from Exotel/Plivo.

**Request** (form-encoded, Exotel format):
```
From=+919876543210
To=+918041234567
Direction=inbound
Status=no-answer
CallSid=EXOTEL_CALL_SID_XYZ
```

**Response 200**:
```json
{"accepted": true, "callback_queued": true}
```

**Response 400** (already in call):
```json
{"accepted": false, "reason": "farmer_already_in_call"}
```

---

## Farmer

### GET /farmer/{phone}

Get farmer profile by phone number (URL-encoded).

**Path params**: `phone` = `+919876543210` → `%2B919876543210`

**Response 200**:
```json
{
  "id": "uuid",
  "phone": "+919876543210",
  "name": "Ramu",
  "language": "kn",
  "village": "Hubballi",
  "district": "Dharwad",
  "state": "Karnataka",
  "lat": 15.3647,
  "lng": 75.1240,
  "land_size": 3.0,
  "land_unit": "acre",
  "consent": true,
  "created_at": "2026-11-29T06:00:00Z",
  "last_episode": {"kind": "mandi_query", "summary": "...", "created_at": "..."}
}
```

**Response 404**: `{"detail": "Farmer not found"}`

---

### DELETE /farmer/{phone}

Delete farmer profile and all associated data (GDPR/consent).

**Response 200**:
```json
{"deleted": true, "phone": "+919876543210"}
```

---

## Mandi

### GET /mandi/prices

Get cached mandi prices.

**Query params**:
- `commodity` (required): e.g. `onion`
- `state` (optional): e.g. `Karnataka`
- `limit` (default: 20)

**Response 200**:
```json
{
  "prices": [
    {
      "mandi": "Hubballi",
      "state": "Karnataka",
      "commodity": "onion",
      "modal_price": 1800,
      "min_price": 1600,
      "max_price": 2100,
      "price_date": "2026-11-28",
      "fetched_at": "2026-11-28T17:30:00Z"
    }
  ],
  "as_of": "2026-11-28",
  "stale": false
}
```

---

## Alerts

### POST /alert/simulate

Simulate a price jump alert for demo purposes.

**Request**:
```json
{
  "farmer_phone": "+919876543210",
  "commodity": "onion",
  "price_jump_pct": 15
}
```

**Response 200**:
```json
{
  "simulated": true,
  "outbound_call_triggered": true,
  "event_emitted": true
}
```

---

## WebSocket

### WS /ws/dashboard

Real-time event stream for the dashboard.

**Connect**: `ws://localhost:8000/ws/dashboard`

**Messages received** (server → client):

#### transcript_update
```json
{
  "event": "transcript_update",
  "timestamp": "2026-11-29T06:30:00Z",
  "call_id": "uuid",
  "data": {
    "speaker": "farmer",
    "text": "Mera naam Ramu hai",
    "lang": "kn-IN",
    "english_subtitle": "My name is Ramu"
  }
}
```

#### tool_called
```json
{
  "event": "tool_called",
  "timestamp": "2026-11-29T06:30:05Z",
  "call_id": "uuid",
  "data": {
    "tool": "mandi_advice",
    "params": {"commodity": "onion", "quantity": 15, "farmer_id": "uuid"},
    "source": "Agmarknet via data.gov.in",
    "as_of": "2026-11-28",
    "result": {
      "best_mandi": "Hubballi",
      "modal_price": 1800,
      "net_profit": 24000,
      "rain_risk": true
    }
  }
}
```

#### memory_updated
```json
{
  "event": "memory_updated",
  "timestamp": "2026-11-29T06:30:10Z",
  "call_id": "uuid",
  "data": {
    "farmer_id": "uuid",
    "field": "language",
    "old_value": null,
    "new_value": "kn"
  }
}
```

#### impact_recorded
```json
{
  "event": "impact_recorded",
  "timestamp": "2026-11-29T06:30:15Z",
  "call_id": "uuid",
  "data": {
    "kind": "mandi_savings",
    "amount_inr": 3000,
    "assumptions": {
      "formula": "net = (best_price - default_price) * quantity",
      "default_mandi_price": 1600,
      "actual_price": 1800,
      "quantity_quintal": 15
    }
  }
}
```

#### alert_triggered
```json
{
  "event": "alert_triggered",
  "timestamp": "2026-11-29T06:30:20Z",
  "call_id": null,
  "data": {
    "farmer_id": "uuid",
    "type": "price_jump",
    "condition": {"commodity": "onion", "threshold_pct": 10, "actual_pct": 15}
  }
}
```
