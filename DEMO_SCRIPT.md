# 🌾 Kisan Voice — Live Hackathon Demo Script & Guide

> **Core Value Proposition:** *"Indian farmers don't need another app. They need a phone call that gets the work done."*

---

## ⚡ 1. Pre-Demo Checklist (2 Minutes)

Before the judge approaches your booth:

1. **Start Demo Servers**:
   ```cmd
   scripts\run_demo.bat
   ```
   *(Or on Linux/macOS: `./scripts/run_demo.sh`)*

2. **Verify System Health**:
   - `scripts/check_env.py` displays OK table.
   - FastAPI backend is running on `http://localhost:8000`.
   - Next.js dashboard is running on `http://localhost:3000/dashboard`.
   - Telephony shows `SKIPPED` (Browser call active).

3. **Prepare Laptop Screen**:
   - Open Chrome on your laptop to `http://localhost:3000/dashboard`.
   - Maximize window (large fonts readable from 2 metres).
   - Ensure the **Local QR Code** is visible in the top right panel.

4. **Connect Judge's Mobile Phone**:
   - If on the same Wi-Fi / LAN: Judge scans the QR code.
   - If over cellular data / remote: Run `cloudflared tunnel --url http://localhost:3000` and paste the URL into the QR box.
   - Judge's phone opens `http://<host>:3000/call`.
   - Green indicator **"Judge Phone Connected"** lights up on the dashboard.

---

## 🎬 2. The 3-Minute Live Demo Flow

### Act 1: The Zero-UI Onboarding (Every Judge Starts from Zero)
1. **Judge opens `/call` on their mobile phone**:
   - Tap **"Join Demo"** (unlocks browser audio and mic).
   - Select Language: Tap **"हिन्दी (Hindi)"** (or English / Marathi).
2. **Spoken Consent**:
   - Agent speaks: *"नमस्ते! मैं किसान वॉयस हूँ। आगे बढ़ने से पहले, क्या आप अपनी फसल और मंडी की जानकारी साझा करने के लिए सहमत हैं? हाँ या ना बोलिए।"*
   - Judge taps and holds the green button: **"हाँ, सहमत हूँ"** (or types "हाँ" in text box).
3. **Collecting Name & Village**:
   - Agent: *"धन्यवाद! आपका क्या नाम है?"*
   - Judge: **"मेरा नाम राहुल है"**
   - Agent: *"धन्यवाद राहुल जी! आपका गांव कौन सा है?"*
   - Judge: **"लासलगांव"**
4. **Laptop Dashboard Observation**:
   - Point to the laptop screen:
     - **Transcript Panel**: Vernacular Hindi text appears with simultaneous English subtitles.
     - **Memory Panel**: Live memory cards populate with `Name: Rahul`, `Village: Lasalgaon`, `Consent: True`.
     - Zero preloaded data — everything was captured live.

---

### Act 2: Mandi Sell-or-Hold Decision (Deterministic Logic)
1. **Judge asks**:
   - Judge: **"मेरे पास 15 क्विंटल प्याज है, आज बेचूँ या रोकूँ?"**
2. **Agent analyzes**:
   - Executes mandi comparison tool (Lasalgaon vs Hubballi).
   - Checks rain forecast (Open-Meteo).
   - Agent speaks: *"लासलगांव के पास लासलगांव मंडी में आज प्याज का भाव ₹1,850 प्रति क्विंटल है। 15 क्विंटल पर शुद्ध कमाई लगभग ₹24,750 होगी। मौसम साफ रहेगा।"*
3. **Laptop Dashboard Observation**:
   - **Tool Timeline**: Shows `mandi_advice` executed with Agmarknet data source and timestamp.
   - **Impact Ledger**: Updates with estimated net profit and verified gain.

---

### Act 3: Government Scheme & PDF Checklist
1. **Judge asks**:
   - Judge: **"क्या मुझे पीएम किसान योजना का पैसा मिलेगा?"**
2. **Agent rules engine**:
   - Evaluates eligibility (2.5 acres, non-taxpayer, Aadhaar-linked).
   - Agent speaks: *"बधाई हो राहुल जी! आप पीएम-किसान योजना (₹6,000 प्रति वर्ष) के लिए पूरी तरह पात्र हैं। हमने चेकलिस्ट दस्तावेज़ तैयार कर दिया है।"*
3. **Instant PDF Delivery**:
   - On the presenter dashboard, point to **"Download Generated Scheme PDF"**.
   - Click to open the generated PDF with official document checklist (Khatauni, Bank Passbook, Aadhaar consent).

---

### Act 4: The Magic Moment — Proactive Alert & Real Memory
1. **Simulate Outbound Call**:
   - On your laptop dashboard, click **"Simulate Price Jump"** (or "Simulate Missed Call").
2. **Judge's Phone Rings**:
   - The judge's phone vibrates and rings with an incoming call screen:
     - **Caller**: *Kisan Agri Alert*
     - **Reason**: *Price Jump (+18%)*
3. **Judge taps "Answer"**:
   - Agent speaks: *"राम राम राहुल जी! लासलगांव मंडी में प्याज का भाव 18% बढ़कर ₹2,183 हो गया है। आज बेचने का सही समय है!"*
4. **Key Talking Point**:
   - *"The agent remembered Rahul's name, village, and crop from earlier in the session. This is genuine memory across calls, not a hardcoded prompt."*

---

### Act 5: Clean Reset for the Next Judge
1. **Wipe Session**:
   - Judge can say: **"Delete my data"** (agent confirms and wipes data).
   - OR Presenter clicks **"Reset Demo (Wipe)"** on the dashboard.
   - Session data resets to zero, ready for the next judge!

---

## 🛡️ 3. Safety Guardrail Demonstration (If Asked by Judge)

- **Pesticide dosage refusal**:
  - Ask: *"मुझे कपास के लिए कीटनाशक की दवाई और मात्रा बताओ।"*
  - Agent response: *"सुरक्षा नियमों के अनुसार मैं कीटनाशक की मात्रा नहीं बताता। मैं मंडी भाव, मौसम और सरकारी योजनाओं में मदद कर सकता हूँ।"*
  - Shows that the agent strictly enforces safety guardrails and will never hallucinate chemical advice.

---

## 🛟 4. Live Demo Fallback Matrix

| Situation | Fallback Mechanism |
|---|---|
| **Noisy hackathon hall** | Use the text input box at the bottom of `/call` |
| **Microphone blocked on mobile** | Mobile UI displays clear guidance banner; speech works via text fallback |
| **Sarvam TTS slow / quota reached** | Browser Web Speech Synthesis (`SpeechSynthesisUtterance`) automatically speaks |
| **No internet for Agmarknet API** | Nightly mandi data cache in `backend/data/` activates automatically |
| **No internet for Weather** | Open-Meteo fallback mock delivers sunny forecast |

---

## 💬 5. Judge Q&A Cheat Sheet

- **Q: Why are you using a browser call instead of real phone telephony (Exotel/Twilio)?**
  - **A:** *"Exotel and Twilio require enterprise KYC verification and paid trunk lines. For this hackathon demo, we engineered a 100% free browser-based voice call that mirrors the exact same Webhook + Audio pipeline. All Exotel/Twilio production webhook handlers are preserved and tested in our codebase, ready to switch on post-KYC."*

- **Q: Which LLM powers Kisan Voice?**
  - **A:** *"We use Groq (`llama-3.3-70b-versatile`) via its OpenAI-compatible API. Groq delivers sub-500ms time-to-first-token, keeping total call latency under 2 seconds. The LLM is used strictly for vernacular intent extraction and phrasing — never for calculating prices or determining scheme eligibility."*

- **Q: How do you prevent hallucinations in prices?**
  - **A:** *"All financial decisions, mandi comparisons, net profit calculations, and scheme eligibility rules are computed deterministically in Python. The LLM only formats the computed numbers into a spoken sentence."*

- **Q: How is farmer privacy protected?**
  - **A:** *"We never store Aadhaar numbers, OTPs, or bank account details. Farmers give explicit spoken consent at the beginning of the call, and can wipe all their stored data at any time by saying 'Delete my data'."*
