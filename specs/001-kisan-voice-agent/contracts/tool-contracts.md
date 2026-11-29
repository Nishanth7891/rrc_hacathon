# Tool Contracts: Kisan Voice Agent

**Version**: 1.0.0  
**Standard return type**: `{"ok": bool, "data": any, "source": str, "as_of": str}`  
**All tools are async Python functions in `backend/app/tools/`**

---

## memory.py

### get_profile(phone: str) -> ToolResult

Fetch farmer profile from Supabase by phone number.

**Input**:
- `phone`: str — E.164 format (+91XXXXXXXXXX)

**Output (ok=True)**:
```python
{
    "ok": True,
    "data": {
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
        "consent": True,
        "crops": [{"crop": "onion", "quantity_quintal": 15, "active": True}],
        "last_episode": {"kind": "mandi_query", "summary": "...", "created_at": "..."}
    },
    "source": "supabase:farmers",
    "as_of": "2026-11-29"
}
```

**Output (ok=False, not found)**:
```python
{"ok": False, "data": None, "source": "supabase:farmers", "as_of": "2026-11-29", "error": "not_found"}
```

**Side effects**: Emits `memory_updated` WebSocket event.

---

### save_profile(phone: str, fields: dict) -> ToolResult

Upsert farmer profile.

**Input**:
- `phone`: str — E.164 format
- `fields`: dict — Subset of farmer fields (name, language, village, etc.)

**Forbidden fields**: `aadhaar`, `aadhaar_number`, `full_id_number` — raise ValueError if present.

**Output**:
```python
{"ok": True, "data": {"updated_fields": ["name", "language"]}, "source": "supabase:farmers", "as_of": "2026-11-29"}
```

**Side effects**: Emits `memory_updated` for each changed field.

---

## mandi.py

### mandi_advice(commodity: str, quantity: float, farmer_id: str) -> ToolResult

Return ranked mandi options with net profit and rain risk.

**Input**:
- `commodity`: str — Lowercase crop name ("onion", "wheat", etc.)
- `quantity`: float — Quantity in quintals
- `farmer_id`: str — UUID for farmer location lookup

**Algorithm**:
1. Load farmer location (lat, lng) from profile
2. Query `mandi_prices` for commodity, latest price_date, within 200km
3. Sort by `net_profit = modal_price * quantity - transport_cost(distance_km)`
4. Transport cost: ₹200/quintal if distance ≤ 50km, ₹400/quintal if > 50km
5. Call `rain_check(lat, lng)` for top mandi location
6. Return top 3 mandis

**Output**:
```python
{
    "ok": True,
    "data": {
        "mandis": [
            {"name": "Hubballi", "modal_price": 1800, "distance_km": 45,
             "transport_cost": 200, "net_profit": 24000, "net_per_quintal": 1600},
            {"name": "Davangere", "modal_price": 1750, "distance_km": 80,
             "transport_cost": 400, "net_profit": 20250, "net_per_quintal": 1350},
        ],
        "best_mandi": "Hubballi",
        "best_net_profit": 24000,
        "rain_risk": True,
        "rain_probability": 0.65,
        "verdict": "Sell at Hubballi today. Rain in 48h raises spoilage risk.",
        "price_date": "2026-11-28"
    },
    "source": "Agmarknet via data.gov.in",
    "as_of": "2026-11-28"
}
```

**Side effects**: Emits `tool_called` WebSocket event; logs to `episodes`.

---

## weather.py

### rain_check(lat: float, lng: float, hours: int = 48) -> ToolResult

Check rain forecast via Open-Meteo.

**Input**:
- `lat`: float — Latitude
- `lng`: float — Longitude
- `hours`: int — Forecast window in hours (default 48)

**Output**:
```python
{
    "ok": True,
    "data": {
        "rain_expected": True,
        "probability": 0.65,
        "max_precipitation_mm": 12.5,
        "window_hours": 48
    },
    "source": "Open-Meteo (api.open-meteo.com)",
    "as_of": "2026-11-29T06:00:00Z"
}
```

**Timeout**: 10 seconds. If timeout, return `{"ok": False, "error": "timeout"}`.

---

## scheme.py

### check_eligibility(scheme: str, answers: dict) -> ToolResult

Check eligibility using hardcoded Python rules (never LLM).

**Input**:
- `scheme`: str — One of: "PM-KISAN", "PMFBY", "KCC", "RythuSiri"
- `answers`: dict — Farmer-provided answers:
  ```python
  {
      "land_size": 3.0,
      "land_unit": "acre",
      "state": "Karnataka",
      "crop": "onion",
      "bank_aadhaar_linked": True,
      "is_government_employee": False,
      "is_income_tax_payer": False,
      "is_institutional_landholder": False
  }
  ```

**Output**:
```python
{
    "ok": True,
    "data": {
        "eligible": True,
        "reasons": [
            "Land size 3.0 acres (1.21 ha) is within eligibility",
            "Bank-Aadhaar link: confirmed",
            "Not a government employee: confirmed"
        ],
        "ineligibility_reasons": [],
        "required_docs": [
            "Aadhaar card (for bank linkage verification only)",
            "Land ownership document (Pahani/RTC)",
            "Bank passbook (account linked to Aadhaar)",
            "Passport photo"
        ],
        "benefit": "₹6000 per year in 3 installments of ₹2000",
        "scheme_source": "https://pmkisan.gov.in",
        "verified_on": "2026-11-01"
    },
    "source": "scheme_rules table (PM-KISAN)",
    "as_of": "2026-11-01"
}
```

**Side effects**: Emits `tool_called` event.

---

## pdf_generator.py

### generate_scheme_pdf(scheme: str, profile: dict, answers: dict) -> ToolResult

Generate a scheme application preparation PDF using reportlab.

**Input**:
- `scheme`: str — Scheme name
- `profile`: dict — Farmer profile
- `answers`: dict — Eligibility answers

**Output**:
```python
{
    "ok": True,
    "data": {
        "file_path": "/tmp/kisan_voice/PM-KISAN_+919876543210_20261129.pdf",
        "checklist": [
            "Aadhaar card",
            "Land ownership document",
            "Bank passbook",
            "Passport photo"
        ],
        "size_bytes": 45678
    },
    "source": "generated by reportlab",
    "as_of": "2026-11-29"
}
```

---

## whatsapp.py

### send_whatsapp(phone: str, file_path: str) -> ToolResult

Send a file via WhatsApp Business API with fallback.

**Input**:
- `phone`: str — Recipient phone (E.164)
- `file_path`: str — Absolute path to PDF

**Output (WhatsApp delivered)**:
```python
{
    "ok": True,
    "data": {"delivered": True, "method": "whatsapp", "message_id": "wamid.xxx"},
    "source": "WhatsApp Business API",
    "as_of": "2026-11-29"
}
```

**Output (fallback to dashboard)**:
```python
{
    "ok": True,
    "data": {"delivered": True, "method": "dashboard", "dashboard_url": "/pdf/..."},
    "source": "dashboard fallback",
    "as_of": "2026-11-29"
}
```

---

## alert_service.py

### schedule_alert(farmer_id: str, condition: dict) -> ToolResult

Register a proactive alert condition.

**Input**:
- `farmer_id`: str — UUID
- `condition`: dict — `{"type": "price_jump", "commodity": "onion", "threshold_pct": 10}`

**Output**:
```python
{"ok": True, "data": {"alert_id": "uuid", "type": "price_jump"}, "source": "supabase:alerts", "as_of": "2026-11-29"}
```

---

### trigger_outbound_call(farmer_id: str, reason: str) -> None

Initiate outbound callback to farmer.

**Input**:
- `farmer_id`: str — UUID
- `reason`: str — Human-readable reason ("price jumped 15% for onion")

**Side effects**:
- Calls Exotel/Plivo API to initiate outbound call
- Emits `alert_triggered` WebSocket event
- Logs to `episodes` table
