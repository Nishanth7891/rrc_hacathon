# WebSocket Event Schema: Kisan Voice Agent

**Version**: 1.0.0  
**Endpoint**: `ws://localhost:8000/ws/dashboard`

---

## Base Event Envelope

Every event sent from server to client has this structure:

```typescript
interface BaseEvent {
  event: EventType;
  timestamp: string;      // ISO-8601 UTC
  call_id: string | null; // UUID of active call, null for cron events
  data: EventData;
}
```

---

## Event Types

### transcript_update

Emitted for every STT transcription result.

```typescript
interface TranscriptUpdateData {
  speaker: "farmer" | "agent";
  text: string;              // Original language text
  lang: string;              // BCP-47 code (e.g. "kn-IN")
  english_subtitle: string;  // English translation (via LLM)
  confidence: number;        // 0.0–1.0 (from STT)
  turn_id: string;           // Groups turns in a conversation
}
```

**Example**:
```json
{
  "event": "transcript_update",
  "timestamp": "2026-11-29T06:30:00Z",
  "call_id": "a1b2c3d4-...",
  "data": {
    "speaker": "farmer",
    "text": "ನಾನು 15 ಕ್ವಿಂಟಾಲ್ ಈರುಳ್ಳಿ ಮಾರಬೇಕು",
    "lang": "kn-IN",
    "english_subtitle": "I want to sell 15 quintals of onion",
    "confidence": 0.92,
    "turn_id": "turn-001"
  }
}
```

---

### tool_called

Emitted when any tool is called, with full input, output, source, and timestamp.

```typescript
interface ToolCalledData {
  tool: string;             // e.g. "mandi_advice", "rain_check", "check_eligibility"
  params: Record<string, any>;
  source: string;           // Data source description
  as_of: string;            // ISO date (last data refresh)
  result: Record<string, any> | null;
  duration_ms: number;      // Tool execution time
  ok: boolean;
}
```

**Example**:
```json
{
  "event": "tool_called",
  "timestamp": "2026-11-29T06:30:05Z",
  "call_id": "a1b2c3d4-...",
  "data": {
    "tool": "mandi_advice",
    "params": {"commodity": "onion", "quantity": 15, "farmer_id": "uuid"},
    "source": "Agmarknet via data.gov.in",
    "as_of": "2026-11-28",
    "result": {
      "best_mandi": "Hubballi",
      "modal_price": 1800,
      "net_profit": 24000,
      "rain_risk": true,
      "verdict": "Sell at Hubballi today. Rain in 48h raises spoilage risk."
    },
    "duration_ms": 45,
    "ok": true
  }
}
```

---

### memory_updated

Emitted when farmer profile is created or any field is updated.

```typescript
interface MemoryUpdatedData {
  farmer_id: string;
  field: string;           // Field name that changed
  old_value: any;          // Previous value (null if new)
  new_value: any;          // New value
  source: "call" | "cron" | "api";
}
```

**Example**:
```json
{
  "event": "memory_updated",
  "timestamp": "2026-11-29T06:30:10Z",
  "call_id": "a1b2c3d4-...",
  "data": {
    "farmer_id": "uuid",
    "field": "language",
    "old_value": null,
    "new_value": "kn",
    "source": "call"
  }
}
```

---

### impact_recorded

Emitted when an impact entry is added to the ledger.

```typescript
interface ImpactRecordedData {
  kind: "mandi_savings" | "scheme_found" | "application_prepared";
  amount_inr: number;
  assumptions: {
    formula?: string;
    default_mandi_price?: number;
    actual_price?: number;
    quantity_quintal?: number;
    scheme?: string;
    benefit_per_year?: number;
  };
  cumulative_inr: number;    // Running total for this farmer
}
```

**Example**:
```json
{
  "event": "impact_recorded",
  "timestamp": "2026-11-29T06:30:15Z",
  "call_id": "a1b2c3d4-...",
  "data": {
    "kind": "mandi_savings",
    "amount_inr": 3000,
    "assumptions": {
      "formula": "net = (best_price - default_price) * quantity",
      "default_mandi_price": 1600,
      "actual_price": 1800,
      "quantity_quintal": 15
    },
    "cumulative_inr": 3000
  }
}
```

---

### alert_triggered

Emitted when cron detects a price jump or rain event and triggers outbound.

```typescript
interface AlertTriggeredData {
  farmer_id: string;
  farmer_name: string;
  type: "price_jump" | "rain_risk";
  condition: {
    commodity?: string;
    threshold_pct?: number;
    actual_pct?: number;
    mandi?: string;
    rain_probability?: number;
  };
  outbound_call_initiated: boolean;
}
```

**Example**:
```json
{
  "event": "alert_triggered",
  "timestamp": "2026-11-29T06:30:20Z",
  "call_id": null,
  "data": {
    "farmer_id": "uuid",
    "farmer_name": "Ramu",
    "type": "price_jump",
    "condition": {
      "commodity": "onion",
      "threshold_pct": 10,
      "actual_pct": 15,
      "mandi": "Hubballi"
    },
    "outbound_call_initiated": true
  }
}
```

---

### call_started / call_ended

```typescript
interface CallStartedData {
  mode: "inbound" | "outbound" | "web_mic";
  farmer_phone: string;
  farmer_name: string | null;
}

interface CallEndedData {
  duration_seconds: number;
  turn_count: number;
  tools_called: string[];
}
```

---

## Client → Server Messages (Optional Controls)

```typescript
// Sent by dashboard to simulate a price jump
interface SimulatePriceJumpMessage {
  action: "simulate_price_jump";
  farmer_phone: string;
  commodity: string;
  price_jump_pct: number;
}
```

---

## Connection Lifecycle

1. Client connects to `ws://localhost:8000/ws/dashboard`
2. Server sends immediate ping: `{"event": "connected", "data": {"client_count": N}}`
3. Server broadcasts all events to all connected clients
4. Client disconnects → server cleans up connection silently
5. Reconnect: client should reconnect with exponential backoff (1s, 2s, 4s, max 30s)
