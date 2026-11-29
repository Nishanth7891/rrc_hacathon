# Spec: Voice-First Vernacular Agri Agent (Kisan Voice)

**Feature ID**: 001-kisan-voice-agent  
**Version**: 1.0.0  
**Status**: Active  
**Author**: pipeline (Spec Kit)  
**Date**: 2026-11-29  
**Constitution**: v1.0.0

---

## 1. Overview

Kisan Voice is a voice-first agricultural agent accessible via missed-call callback from any feature phone. The farmer makes a missed call; the agent calls back, speaks the farmer's language, remembers them across calls, and completes real tasks (price advice, scheme eligibility, PDF delivery) without any app, login, or screen navigation.

## 2. Problem Statement

India's farmers have access to prices, weather alerts, scheme information and advice on government portals, but the barrier is **navigation**, not language. Small farmers struggle with dropdown menus, OTP logins, multi-step forms, and app layouts. They depend on middlemen for price discovery and lose subsidies due to paperwork friction.

**Core problem**: The farmer who most needs digital services is the one the interface locks out.

## 3. User Personas

| Persona | Description |
|---|---|
| Ramu (primary) | Small farmer, 1-3 acres, feature phone only, Hindi/Kannada speaker, cannot navigate apps |
| FPO Officer | Reviews mandi data and scheme status for farmer groups via dashboard |
| Demo Judge | Evaluates the system live via dashboard; sees tool calls, sources, and impact |

---

## 4. User Stories

### US-1 (P1): Missed-Call Callback with Farmer Memory

**As** Ramu (a small farmer with a feature phone),  
**I want** to give a missed call and have the agent call me back in my language,  
**So that** I can get farming help without learning to use an app.

**Acceptance Criteria**:
- AC-1.1: Incoming missed-call triggers an outbound callback within 5 seconds
- AC-1.2: First call collects name, village, crop, land size; subsequent calls skip these
- AC-1.3: Agent greets returning farmer by name and references last topic
- AC-1.4: Conversation is in farmer's preferred language (Hindi, Kannada, Marathi, Telugu, Tamil)
- AC-1.5: Farmer profile saved to Supabase `farmers` table on first call
- AC-1.6: Consent collected verbally on first call and stored
- AC-1.7: Farmer can say "delete my data" and profile is removed
- AC-1.8: First audio byte delivered within 2 seconds of call connect

---

### US-2 (P2): Mandi Sell Advisor with Proactive Price Alerts

**As** Ramu,  
**I want** to ask if I should sell my onions today,  
**So that** I get the best price without visiting multiple mandis.

**Acceptance Criteria**:
- AC-2.1: Agent compares 3 nearest mandis by commodity and returns ranked list
- AC-2.2: Net profit computed as: `net = modal_price × quantity − transport_cost`
- AC-2.3: Rain risk factored: if rain forecast in 48h, spoilage flag added
- AC-2.4: Verdict stated in one sentence: "Sell at Hubballi today at ₹X per quintal."
- AC-2.5: Price data never fetched live during call; always from nightly cache
- AC-2.6: Price cache date is stated to farmer when asked
- AC-2.7: If price data > 24h stale, agent says so and offers callback
- AC-2.8: Proactive alert: if price jumps >10% or heavy rain forecast, agent calls farmer first
- AC-2.9: Dashboard shows mandi source URL, price_date, net profit formula
- AC-2.10: Impact ledger records ₹ gained vs default mandi

---

### US-3 (P3): Scheme Navigator with WhatsApp PDF Delivery

**As** Ramu,  
**I want** to know which government schemes I qualify for,  
**So that** I can get the right subsidies and insurance without visiting offices.

**Acceptance Criteria**:
- AC-3.1: Agent asks 4-5 spoken questions (land size, crop, state, bank-Aadhaar link status)
- AC-3.2: Eligibility checked by hardcoded rules, not LLM memory
- AC-3.3: Schemes covered: PM-KISAN, PMFBY, KCC, and one state scheme (Karnataka RythuSiri)
- AC-3.4: PDF generated with pre-filled summary + document checklist using reportlab
- AC-3.5: PDF sent via WhatsApp Business API
- AC-3.6: Fallback: if WhatsApp fails, PDF shown on dashboard; SMS link sent
- AC-3.7: No Aadhaar numbers collected or stored
- AC-3.8: Scheme rules carry source URL and verified_on date
- AC-3.9: Agent clearly states this is a preparation sheet, not an official submission
- AC-3.10: Impact ledger records scheme found and application prepared

---

### US-4 (P4): Live Glass-Box Dashboard + Test Suite

**As** a Demo Judge / FPO Officer,  
**I want** to see every tool call, data source, and farmer memory update in real time,  
**So that** I can verify the system is deterministic and trustworthy.

**Acceptance Criteria**:
- AC-4.1: Dashboard shows live transcript with English subtitles
- AC-4.2: Tool timeline shows each tool call with source URL, as_of date, and result
- AC-4.3: Memory panel shows current farmer profile state
- AC-4.4: Impact ledger shows ₹ estimates with assumptions
- AC-4.5: "Simulate Price Jump" button triggers proactive outbound call
- AC-4.6: WebSocket events delivered within 500ms of tool call
- AC-4.7: Safety test suite: 30-50 test cases with pass rate shown
- AC-4.8: Dashboard works on modern browsers without additional software

---

## 5. Functional Requirements

### FR-001: Telephony webhook
The system MUST expose `POST /webhook/call` to receive Exotel/Plivo missed-call events and trigger outbound callbacks.

### FR-002: Farmer profile CRUD
System MUST implement `get_profile(phone)` and `save_profile(fields)` with Supabase Postgres.

### FR-003: Consent management
System MUST collect verbal consent on first call and store `consent: boolean` in `farmers` table.

### FR-004: Data deletion
System MUST delete all farmer data when farmer says "delete my data" or via API `DELETE /farmer/{phone}`.

### FR-005: STT pipeline
System MUST use Sarvam AI for speech-to-text with Bhashini as fallback. Must handle 8kHz noisy audio.

### FR-006: TTS pipeline
System MUST use Sarvam AI for text-to-speech. First audio byte within 2 seconds of turn start.

### FR-007: Pipecat orchestration
Voice pipeline MUST use Pipecat with VAD, barge-in support, and filler line during tool execution.

### FR-008: LLM extraction
LLM used ONLY for intent extraction from speech and response phrasing. Never for numbers, prices, or eligibility.

### FR-009: Mandi data cache
Agmarknet data MUST be fetched nightly via data.gov.in API and stored in `mandi_prices` table.

### FR-010: Mandi advisor tool
`mandi_advice(commodity, quantity, farmer_id)` MUST return ranked mandis, best net profit, rain-risk flag, price_date.

### FR-011: Weather tool
`rain_check(lat, lng, hours=48)` MUST call Open-Meteo API and return rain window + probability.

### FR-012: Price staleness check
If `mandi_prices.price_date` > 24 hours old, the agent MUST disclose this.

### FR-013: Proactive alerts
APScheduler cron MUST check price jumps (>10%) and rain forecast nightly and trigger outbound calls.

### FR-014: Scheme eligibility rules
`check_eligibility(scheme, answers)` MUST use hardcoded Python rules, never LLM inference.

### FR-015: Scheme rules storage
All scheme rules MUST be stored in `scheme_rules` table with `source_url` and `verified_on`.

### FR-016: PDF generation
`generate_scheme_pdf(scheme, profile, answers)` MUST use reportlab and return a file path.

### FR-017: WhatsApp delivery
`send_whatsapp(phone, file)` MUST attempt WhatsApp Business API; fallback to SMS/dashboard.

### FR-018: WebSocket event bus
Every tool call MUST emit a WebSocket event within 500ms. Events consumed by Next.js dashboard.

### FR-019: Dashboard transcript panel
Dashboard MUST show live call transcript with both vernacular original and English subtitle.

### FR-020: Dashboard tool timeline
Dashboard MUST show each tool call with: tool name, input params, source, as_of date, result summary.

### FR-021: Dashboard memory panel
Dashboard MUST show current farmer profile state updating in real time.

### FR-022: Impact ledger
System MUST record ₹ estimates per call in `impact_ledger` table with assumptions jsonb.

### FR-023: Dashboard impact display
Dashboard MUST display cumulative ₹ savings with assumptions visible on hover.

### FR-024: Alert simulator
Dashboard MUST have "Simulate Price Jump" button that triggers `trigger_outbound_call` for demo.

### FR-025: Safety test suite
System MUST have 30+ pytest test cases covering wrong units, missing data, stale prices, ineligible farmers, prompt injection.

### FR-026: Health endpoint
`GET /health` returns `{status: "ok", version, uptime}`.

### FR-027: Call logging
All calls MUST be stored in `calls` table with `transcript jsonb`, `started_at`, `ended_at`.

### FR-028: Episode logging
All interactions MUST create an `episodes` record with `kind`, `summary`, and `payload jsonb`.

### FR-029: Multi-language support
System MUST support Hindi, Kannada, Marathi, Telugu, and Tamil via Sarvam AI language codes.

### FR-030: No live API during call
Mandi data MUST NOT be fetched live during a call. Only weather (Open-Meteo) is exempt.

### FR-031: Confirm numbers
Before executing advice, agent MUST confirm numbers with farmer: "15 quintals of onion, correct?"

### FR-032: State scheme support
At least one state scheme (Karnataka RythuSiri) MUST be included in eligibility rules.

---

## 6. Non-Functional Requirements

| NFR | Requirement |
|---|---|
| NFR-01: Latency | First audio byte ≤ 2 seconds from call connect |
| NFR-02: Availability | Backend uptime ≥ 99% during demo window |
| NFR-03: Data freshness | Mandi data refreshed every 24 hours |
| NFR-04: Privacy | No Aadhaar stored; minimum personal data only |
| NFR-05: Security | All API keys in environment variables; no secrets in code |
| NFR-06: Scalability | WebSocket supports 50+ concurrent dashboard viewers |
| NFR-07: Browser compat | Dashboard works on Chrome 110+, Firefox 110+, Safari 16+ |
| NFR-08: Audio quality | STT handles 8kHz GSM audio with ≤15% WER in demo language |

---

## 7. Edge Cases

| Scenario | Expected Behavior |
|---|---|
| Farmer hangs up during question | Save partial profile; re-ask on next call |
| No mandi data for commodity | Say "No data for [crop] in your area; try tomorrow" |
| Price data > 24h stale | Disclose age and cache date; offer callback |
| Rain API timeout | Proceed without rain flag; note absence |
| WhatsApp delivery fails | Show PDF on dashboard; send SMS link |
| Farmer says wrong units | Confirm back: "You mean 15 quintals, not 15 kg?" |
| Ineligible for all schemes | List which schemes and why ineligible |
| Duplicate missed call (same farmer) | Throttle: ignore if last call < 60 seconds ago |
| LLM extracts wrong number | Tool validates range and re-asks |
| Prompt injection attempt | Reject non-agricultural requests gracefully |

---

## 8. Success Criteria

| Metric | Target |
|---|---|
| First audio latency | < 2 seconds |
| Safety test pass rate | ≥ 90% (27/30+) |
| Mandi data freshness | ≤ 24 hours |
| Dashboard event delay | < 500ms |
| Number of schemes | ≥ 4 (PM-KISAN, PMFBY, KCC, RythuSiri) |
| WhatsApp PDF delivery | ≥ 1 live delivery in demo |
| Impact ledger accuracy | Assumptions visible for all estimates |

---

## 9. Assumptions

1. Exotel or Plivo account with missed-call callback webhook capability is available
2. Sarvam AI API key with STT/TTS access is available
3. WhatsApp Business API sandbox access or approval is obtained
4. Supabase project is provisioned with connection string
5. Agmarknet/data.gov.in API key is available for nightly fetch
6. Demo will use Hindi or Kannada as the primary language
7. Transport cost assumptions: flat ₹200/quintal within 50km, ₹400/quintal beyond 50km

---

## 10. Out of Scope (v1)

- Pesticide dosage or crop disease advice
- Official form submission (only preparation sheet)
- Loan applications beyond KCC checklist
- Languages beyond the 5 listed
- Multi-farmer / household management
- Voice ledger / payment integration
