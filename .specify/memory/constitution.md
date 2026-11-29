# Kisan Voice — Voice-First Vernacular Agri Agent Constitution

## Core Principles

### I. Voice-First, Zero-UI (NON-NEGOTIABLE)
Every interaction MUST work by voice on a feature phone. No screen navigation, no OTP, no typing required. The agent initiates the outbound callback — the farmer only gives a missed call. Any feature that requires a smartphone, data plan, or screen tap is out of scope for v1.

### II. Deterministic Data, Never LLM Numbers (NON-NEGOTIABLE)
Prices, subsidy amounts, transport costs, and eligibility outcomes MUST come from verified data sources and hardcoded Python rules. The LLM ONLY extracts meaning from speech (intent + field values) and phrases final responses in the farmer's language. Numbers are computed by deterministic Python functions — the model never generates, estimates, or hallucinates a rupee figure.

### III. Privacy by Design (NON-NEGOTIABLE)
Aadhaar numbers MUST NOT be collected or stored under any circumstance. Aadhaar-bank linkage is captured only as a boolean yes/no. Farmer consent MUST be recorded on the first call (`farmers.consent = true`). A data-deletion path MUST exist. Store the minimum personal data needed: phone, name, village, crop, land size.

### IV. Honest Fallbacks (NON-NEGOTIABLE)
When data is stale (> 24 h) or unavailable, the agent MUST explicitly say so, state the cache date (`as_of` field), and offer a callback when fresh data arrives. Silence or guessing is prohibited. Every tool response carries `{ok, data, source, as_of}`.

### V. Latency Under 2 Seconds
First audio response MUST begin within 2 seconds of call connect. All mandi price data is pre-cached nightly. A filler line ("एक पल रुकिए…") plays immediately while tools execute. LLM calls are for extraction + phrasing only — never for data lookup.

### VI. Glass-Box Dashboard
Every tool call, its source URL, data date, and farmer memory update MUST be broadcast as a WebSocket event to the Next.js dashboard in real time. No black-box decisions — judges and developers see the full reasoning chain.

### VII. Scope Discipline
Pesticide dosage, crop-disease diagnosis, and medical advice are permanently out of scope (unsafe if wrong). Only the 3 core features ship in v1: farmer memory, mandi advisor, scheme navigator. Roadmap items stay in the README, not in code.

## Safety & Security Constraints

- No PII beyond the minimum schema fields; no Aadhaar numbers, no biometric data.
- Scheme eligibility is computed from `scheme_rules` table rows with source URLs and `verified_on` dates — never from LLM memory.
- Prompt injection test cases MUST be part of the safety suite (≥ 5 injection attempts).
- Mandi prices older than 48 hours trigger a stale-data warning, not a silent answer.
- WhatsApp delivery failures fall back to: SMS link → PDF shown on dashboard → user notified on next call.

## Development Workflow

- Build order follows FINAL_PROJECT.md §9 strictly (Setup → Data → Tools → Agent → Voice → Dashboard → Telephony → Alerts → WhatsApp → Proof).
- Every tool function MUST be unit-testable in isolation with no telephony or LLM dependency.
- Safety test suite (30–50 cases) MUST pass before demo.
- Mandi data fetch script MUST be idempotent (safe to re-run without duplicating rows).
- All environment secrets go in `.env` / Supabase secrets — never hardcoded.

## Governance

This constitution supersedes all other practices and style guides. Amendments require a version bump (SemVer), a rationale comment, and an update to `LAST_AMENDED_DATE`. All implementation tasks must verify compliance with Principles I–VII before marking `[X]`.

**Version**: 1.0.0 | **Ratified**: 2026-11-29 | **Last Amended**: 2026-11-29
