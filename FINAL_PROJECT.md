# Voice-First Vernacular Agri Agent (Final Version)

> **Pitch:** "Farmers don't need another app. They need a phone call that gets the work done."

This version merges the strongest parts of the uploaded problem statement (the *navigation barrier* framing and the action-completing features) with the strongest parts of the earlier plan (live glass-box dashboard, savings ledger, safety test suite). It replaces the pesticide-first scope in `PROJECT.md`.

---

## 1. Problem statement

India's farmers already have prices, weather alerts, schemes and advice on government portals and private apps, many available in regional languages. **The barrier is not information and not language. It is navigation.**

Small farmers struggle with dropdown menus, OTP logins, multi-step forms and app layouts, even when the words are in their own language. So they:
- ask an educated neighbour, relative or shop owner to operate the app for them,
- depend on middlemen for price discovery and sell on the wrong day,
- lose subsidies and insurance because of paperwork friction.

Every agri-tech app assumes the farmer can navigate a screen. Most small farmers can't, and most such apps are abandoned after the demo.

**One-line problem:** *The farmer who needs digital services most is the one the interface locks out.*

## 2. Objective

A voice agent reached by a simple missed call from any phone. It speaks the farmer's language, remembers the farmer, and **completes real tasks through conversation**: no app, no OTP, no typing, no navigation.

## 3. Why existing options fall short

| Existing option | Gap |
|---|---|
| Agri apps / portals (Agmarknet, eNAM, PM-KISAN, PMFBY) | Need download, login, screen navigation |
| Kisan Call Centre | Reactive, no memory across calls, no live data, no action taken |
| WhatsApp bots (e.g. Farmer.Chat) | Need smartphone, data and text/voice-note comfort |
| General voice assistants | Generic answers, no mandi data, no scheme eligibility, no outbound calls |
| Asking an educated helper | Not always available; the farmer stays dependent |

*Verify each competitor's current features before presenting.*

## 4. Solution: 3 core features (+ the glue)

### Feature 1: Missed-call callback with farmer memory (zero-UI layer)
- Farmer gives a missed call, agent calls back, speaks the farmer's language.
- First call: asks name, village, crop, land size once, saves them.
- Repeat calls: greets by name, references the last topic, skips the questions.

### Feature 2: Mandi sell advisor with proactive alerts
- Farmer: "Should I sell my 15 quintals of onions today?"
- Agent compares the 3 nearest mandis, subtracts transport cost, checks the rain forecast, and gives **one clear verdict**: "Sell at Hubballi today at ₹X per quintal. Rain in 48 hours raises spoilage risk."
- **Proactive differentiator:** if the crop price jumps or heavy rain is forecast, the agent **calls the farmer first**.
- Verdict is computed, not guessed: `net = price × quantity − transport cost`, plus a rain-risk rule.

### Feature 3: Scheme navigator with a ready-to-use document on WhatsApp
- Agent asks 4 to 5 spoken questions (land size, crop, state, bank-Aadhaar link status).
- Eligibility is checked by **hardcoded rules per scheme**; the LLM only extracts answers from speech.
- Sends a **pre-filled summary sheet + document checklist** (PDF) on WhatsApp for the farmer to take to the nearest CSC / bank.
- MVP schemes: PM-KISAN, PMFBY, KCC, plus one state scheme.
- Be honest in the pitch: this is a prepared application sheet and checklist, not a claim that you submit official forms. Check each scheme's real application process before wording it.

### The glue (what makes it win)
- **Live dashboard (the web app):** judges see transcript (original + English subtitle), each tool call with source and date, farmer memory updating, and which rule/data produced the verdict.
- **Savings and impact ledger:** estimated ₹ gained per call (better mandi vs default mandi), schemes found, applications prepared, with assumptions shown.
- **Safety/reliability test suite:** 30 to 50 test cases (wrong units, missing data, stale prices, ineligible farmers, prompt injection). Show the pass rate.

## 5. Guardrails

- Prices, subsidy amounts and eligibility come from data and fixed rules, never LLM memory.
- Missing or stale data → the agent says so, gives the cached date, offers a callback.
- **Pesticide dosage and crop-disease advice are out of scope** (unsafe if wrong). Mention as roadmap with a verified-database approach.
- Do not collect or store Aadhaar numbers. Ask only yes/no ("is your Aadhaar linked to your bank account?"). Store the minimum personal data, ask for consent on the first call, and give a way to delete data.
- One calm, short answer per turn; confirm numbers back to the farmer ("15 quintals of onion, correct?").

## 6. Architecture

```
Feature phone → missed call → Telephony (Exotel/Plivo) → webhook → FastAPI
                                    │ load farmer profile (Supabase)
                                    ▼ outbound callback
 Audio ▶ VAD ▶ Sarvam STT ▶ intent + field extraction (LLM)
                                    ▼
              Business logic (deterministic Python)
       ┌──────────────┬──────────────────┬──────────────────┐
       ▼              ▼                  ▼                  ▼
  Mandi advisor   Rain check        Scheme rules      Farmer memory
  (cached          (Open-Meteo)     (hardcoded)        (Supabase)
  Agmarknet)
                                    ▼
          LLM phrases the answer ▶ Sarvam TTS ▶ farmer hears reply
                                    ▼
        Events → WebSocket → Next.js dashboard    PDF (reportlab) → WhatsApp

 Scheduler (cron): check price jumps + rain → trigger outbound call
```

| Layer | Choice | Note |
|---|---|---|
| Telephony | Exotel or Plivo | Avoid routes with high latency; start account/KYC verification first |
| STT/TTS | Sarvam AI (Bhashini as fallback) | Pick one demo language and test on noisy 8kHz audio |
| Voice orchestration | Pipecat (or a managed platform like Bolna/Sarvam agents if time-boxed) | Barge-in, filler line while tools run |
| LLM | Claude or a fast model (e.g. Groq-hosted) | Only extraction and phrasing, never numbers |
| Backend | FastAPI (Python) | Tools are plain functions |
| DB | Supabase Postgres | Tables below |
| Mandi data | Agmarknet via data.gov.in, **cached nightly** | Never call live during a call |
| Weather | Open-Meteo | Free, no key |
| PDF | reportlab | Template per scheme |
| WhatsApp | WhatsApp Business API provider (approval can be slow) | **Fallback:** sandbox number, SMS link, or show the PDF on the dashboard |
| Frontend | Next.js + Tailwind | Dashboard + web-mic fallback call |

Target: first audio in under 2 seconds. Speak a short filler line while tools run.

## 7. Minimal data model

```sql
farmers(id, phone unique, name, language, village, district, state, lat, lng,
        land_size, land_unit, bigha_to_ha, consent boolean, created_at)
crops(id, farmer_id, crop, quantity_quintal, active)
episodes(id, farmer_id, kind, summary, payload jsonb, created_at)
mandis(name, state, district, lat, lng)
mandi_prices(id, commodity, mandi, state, modal_price, min_price, max_price, price_date)
scheme_rules(id, scheme, rule_json, source_url, verified_on)
calls(id, farmer_id, mode, transcript jsonb, started_at, ended_at)
alerts(id, farmer_id, type, condition_json, last_triggered)
impact_ledger(id, farmer_id, call_id, kind, amount_inr, assumptions jsonb, created_at)
```

## 8. Tool contracts

All tools return `{ok, data, source, as_of}` and emit an event to the dashboard.

- `get_profile(phone)` / `save_profile(fields)`
- `mandi_advice(commodity, quantity, farmer_id)` → ranked mandis, best net profit, rain-risk flag, price date
- `rain_check(lat, lng, hours=48)` → rain window and probability
- `check_eligibility(scheme, answers)` → eligible/not, reasons, required documents (from `scheme_rules`)
- `generate_scheme_pdf(scheme, profile, answers)` → file path + checklist
- `send_whatsapp(phone, file)` with fallback to SMS/dashboard
- `schedule_alert(farmer_id, condition)` and the cron job that calls `trigger_outbound_call`

## 9. Build order

1. **Setup:** repo, Supabase, FastAPI health route, Next.js shell with mock events.
2. **Data:** nightly Agmarknet cache, mandi coordinates, 4 scheme rule sets (with source links and dates).
3. **Tools:** mandi advisor, rain check, eligibility, PDF generator, memory, with unit tests.
4. **Agent:** extraction + phrasing, text-only first. Run the test suite.
5. **Voice (web mic):** Sarvam STT/TTS, barge-in, filler, one language.
6. **Dashboard:** transcript with English subtitles, tool timeline, memory panel, impact counter.
7. **Telephony:** missed call → callback → same pipeline; memory on repeat calls.
8. **Proactive alert:** cron + "simulate price jump" button on the dashboard that triggers a real outbound call.
9. **WhatsApp PDF delivery** with fallback.
10. **Proof + polish:** test report, farmer quotes, noise testing, backup video, README.

## 10. Demo flow (3 minutes)

1. 20-second story: "Ramu needs his neighbour's son to check onion prices."
2. Judge gives a missed call. The phone rings, the agent speaks the local language and greets by name (memory).
3. "Should I sell 15 quintals today?" → verdict; dashboard shows sources and the ₹ gained.
4. "Any scheme for me?" → 4 questions → PDF arrives on WhatsApp.
5. Press **Simulate price jump** → the agent calls the farmer unprompted.
6. Proof slide: test pass rate, farmer quote, impact numbers.
7. Close with roadmap and the pitch line.

Prepare a backup video and the web-mic fallback.

## 11. Impact metrics

- Extra ₹ per quintal from better selling decisions (with assumptions shown)
- Schemes found and applications prepared
- Time saved versus visiting a CSC or finding a helper
- Farmers served with no app or smartphone skill

## 12. Business model (one slide, not built)

- Anonymized call trends → regional dashboard for FPOs and block agri-officers (early warnings).
- Revenue paths: B2G (agri departments), B2B (FPOs, banks for KCC leads, input companies).
- Roadmap: verified pesticide advice, PMFBY loss intimation, voice ledger, more languages.

## 13. Risks and mitigation

| Risk | Mitigation |
|---|---|
| Telephony or WhatsApp approval delays | Apply first; fallback to web-mic call and dashboard PDF |
| STT errors in dialect/noise | One demo language, test noisy audio, confirm numbers back |
| Government API downtime | Nightly cache; state the price date |
| Latency over 2s | Filler line, cached data, short replies |
| Privacy | Consent, no Aadhaar storage, minimal data, delete option |
| Scope creep | Only the 3 features above |

## 14. Verify before you present

- Share of small/marginal farmers, extension and income-loss figures (cite primary sources).
- Each scheme's current eligibility rules and documents (store source URL and date in `scheme_rules`).
- Competitor features, API pricing, telephony KYC rules, transport cost assumptions.

## 15. Kickoff prompt for your IDE assistant

> Read FINAL_PROJECT.md fully. Start with step 1 of section 9: scaffold the repo, SQL migration from section 7, a FastAPI health route, and a Next.js dashboard shell with mock events. Do not implement later steps yet. List what's done and what's next.
