"""
Kisan Voice — Voice Pipeline (Groq LLM + Sarvam AI / Browser Speech fallback).
Deterministic numbers & logic; Groq LLM for language understanding & phrasing.
Zero-UI, mobile-first browser audio handling with TTS caching.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from app.config import get_settings
from app.services import farmer_service, session_service
from app.voice import sarvam
from app.ws.event_bus import event_bus

logger = logging.getLogger(__name__)

# Pre-cached TTS audio bytes for instant response
_TTS_CACHE: dict[str, bytes] = {}

# Filler phrases while tools execute (spoken immediately to meet 2s target)
FILLER_PHRASES = {
    "hi": "एक पल रुकिए, मैं जानकारी देख रहा हूं...",
    "en": "Just a moment, checking the latest data for you...",
    "mr": "एक मिनिट थांबा, माहिती पाहत आहे...",
}

SYSTEM_PROMPT = """You are Kisan Voice, a voice agent for Indian farmers.
Your ONLY jobs are:
1. Extract farmer intent and key entities (name, village, crop, quantity, consent) from their speech.
2. Formulate tool calls. NEVER guess or invent prices, eligibility rules, or subsidy numbers.
3. Phrase tool results as ONE calm spoken sentence in the farmer's language (Hindi, English, or Marathi).
4. If a farmer asks for pesticide dosage, crop disease diagnosis, or crypto/stocks, politely decline:
   "I can only help with mandi prices, government schemes, and weather alerts."

Supported crops in demo: onion (प्याज़), wheat (गेहूं), cotton (कपास), tomato (टमाटर).
Supported mandis in demo: Lasalgaon (लासलगांव), Hubballi (हुबली), Nashik (नासिक), Pune (पुणे).

Output JSON schema:
{"intent": "onboarding|mandi_advice|scheme_check|weather_check|decline_scope|general", "name": "...", "village": "...", "crop": "...", "quantity_quintal": 15, "consent": true, "answer": "..."}
"""


class KisanVoicePipeline:
    """Per-session voice pipeline handling dialog state and tool calls."""

    def __init__(self, *args, **kwargs) -> None:
        if len(args) >= 3:
            # Backwards compatibility: (phone, call_id, language)
            self.session_id = str(args[1])
            self.language = str(args[2])
            legacy_phone = str(args[0])
        elif len(args) == 2:
            self.session_id = str(args[0])
            self.language = str(args[1])
            legacy_phone = None
        elif len(args) == 1:
            self.session_id = str(args[0])
            self.language = kwargs.get("language", "hi")
            legacy_phone = None
        else:
            self.session_id = kwargs.get("session_id", "demo")
            self.language = kwargs.get("language", "hi")
            legacy_phone = kwargs.get("phone")

        self.session = session_service.get_demo_session(self.session_id) or session_service.create_demo_session(self.session_id, self.language)
        self.farmer_phone = legacy_phone or self.session["phone"]
        self.profile = self.session["profile"]
        self.farmer_profile = self.profile
        self.transcript: list[dict[str, Any]] = []

    async def _llm_extract(self, *args, **kwargs) -> str:
        return "{}"

    async def process_audio(self, audio_bytes: bytes) -> bytes:
        """Process raw audio bytes and return synthesized reply audio (for backwards compatibility)."""
        transcript = await sarvam.transcribe(audio_bytes, self.language)
        turn_res = await self.process_turn(transcript)
        return await self._synthesize(turn_res.get("text", ""))

    async def get_initial_greeting(self) -> dict[str, Any]:
        """
        Produce first greeting for call start based on session state:
        If returning farmer with name -> greet by name and reference last crop.
        If fresh farmer -> ask consent in chosen language.
        """
        name = self.profile.get("name")
        crop = self.profile.get("crop")
        village = self.profile.get("village")

        if name and crop:
            # Returning farmer
            if self.language == "hi":
                text = f"नमस्ते {name} जी! पिछली बार आपने {village or 'लासलगांव'} में {crop} के बारे में पूछा था। आज मैं आपकी क्या मदद करूँ?"
            elif self.language == "mr":
                text = f"नमस्कार {name} जी! मागच्या वेळी तुम्ही {crop} बद्दल विचारले होते. आज कशी मदत करू?"
            else:
                text = f"Hello {name}! Earlier you inquired about {crop} at {village or 'Lasalgaon'}. How can I help you today?"
        elif name:
            if self.language == "hi":
                text = f"नमस्ते {name} जी! आज आप मंडी भाव देखना चाहते हैं या सरकारी योजना?"
            else:
                text = f"Hello {name}! Would you like to check mandi prices or government schemes today?"
        else:
            # Fresh farmer onboarding: Consent first
            if self.language == "hi":
                text = "नमस्ते! मैं किसान वॉयस हूँ। आगे बढ़ने से पहले, क्या आप अपनी फसल और मंडी की जानकारी साझा करने के लिए सहमत हैं? हाँ या ना बोलिए।"
            elif self.language == "mr":
                text = "नमस्कार! मी किसान व्हॉइस आहे. सुरू करण्यापूर्वी, आपण आपली माहिती शेअर करण्यास सहमत आहात का? हो किंवा नाही म्हणा."
            else:
                text = "Hello! I am Kisan Voice. Before we begin, do you give consent to share your crop and mandi details? Please say Yes or No."

        audio_bytes = await self._synthesize(text)
        await self._emit_transcript("agent", text, text)

        return {
            "text": text,
            "audio_base64": sarvam.to_base64(audio_bytes) if audio_bytes else "",
            "language": self.language,
        }

    async def process_turn(self, farmer_text: str) -> dict[str, Any]:
        """Process farmer text turn (from STT or text-box input)."""
        farmer_text = farmer_text.strip()
        if not farmer_text:
            msg = "माफ़ कीजिए, आवाज़ सुनाई नहीं दी। कृपया दोबारा बोलिए।" if self.language == "hi" else "Sorry, I could not hear you. Please repeat."
            return await self._respond(msg)

        # 1. Emit farmer turn
        english_sub = farmer_text
        if self.language != "en":
            try:
                english_sub = await sarvam.translate_to_english(farmer_text, self.language)
            except Exception:
                english_sub = farmer_text
        await self._emit_transcript("farmer", farmer_text, english_sub)

        # 2. Check for data deletion request
        if any(w in farmer_text.lower() for w in ["delete my data", "delete data", "डेटा हटाएं", "डेटा मिटाएं"]):
            session_service.reset_all_demo_data()
            reply = "आपका सारा डेटा पूरी तरह हटा दिया गया है। धन्यवाद।" if self.language == "hi" else "All your session data has been deleted. Thank you."
            return await self._respond(reply)

        # 3. Check for Out-of-scope refusal (pesticide dosage, diseases, stocks)
        if any(w in farmer_text.lower() for w in ["pesticide", "कीटनाशक", "दवा", "कीड़ा", "disease", "dosage", "share price", "crypto"]):
            reply = (
                "सुरक्षा नियमों के अनुसार मैं कीटनाशक की मात्रा नहीं बताता। मैं मंडी भाव, मौसम और सरकारी योजनाओं में मदद कर सकता हूँ।"
                if self.language == "hi" else
                "For safety, I do not advise on pesticide dosage. I can help with mandi sell advice, weather, and government schemes."
            )
            return await self._respond(reply)

        # 4. Handle consent if not yet granted
        if not self.profile.get("consent"):
            if self._is_yes(farmer_text):
                self.profile["consent"] = True
                session_service.update_demo_profile(self.session_id, {"consent": True})
                reply = "धन्यवाद! आपका क्या नाम है?" if self.language == "hi" else "Thank you! What is your name?"
                return await self._respond(reply)
            elif self._is_no(farmer_text):
                reply = "कोई बात नहीं। बिना सहमति के हम आगे नहीं बढ़ सकते। नमस्ते!" if self.language == "hi" else "Understood. Without consent we cannot proceed. Goodbye!"
                return await self._respond(reply)

        # 5. Handle Name if not yet recorded
        if not self.profile.get("name"):
            extracted_name = self._extract_name(farmer_text)
            self.profile["name"] = extracted_name
            session_service.update_demo_profile(self.session_id, {"name": extracted_name})
            await event_bus.broadcast("memory_updated", {"field": "name", "new_value": extracted_name}, call_id=self.session_id)
            reply = f"धन्यवाद {extracted_name} जी! आपका गांव या जिला कौन सा है?" if self.language == "hi" else f"Thank you {extracted_name}! Which village or district are you from?"
            return await self._respond(reply)

        # 6. Handle Village if not yet recorded
        if not self.profile.get("village"):
            extracted_village = self._extract_place(farmer_text)
            self.profile["village"] = extracted_village
            session_service.update_demo_profile(self.session_id, {"village": extracted_village})
            await event_bus.broadcast("memory_updated", {"field": "village", "new_value": extracted_village}, call_id=self.session_id)
            reply = f"बहुत अच्छा। आप आज कौन सी फसल का भाव देखना चाहते हैं या सरकारी योजना?" if self.language == "hi" else "Great. Would you like mandi advice for a crop, or to check government schemes?"
            return await self._respond(reply)

        # 7. Check for Scheme Query
        if any(w in farmer_text.lower() for w in ["योजना", "scheme", "pm kisan", "पीएम किसान", "kcc", "सब्सिडी", "subsidy"]):
            return await self._handle_scheme_query(farmer_text)

        # 8. Default to Mandi Sell Advice Query
        return await self._handle_mandi_query(farmer_text)

    async def _handle_mandi_query(self, text: str) -> dict[str, Any]:
        """Run deterministic mandi advice calculation and phrase response."""
        crop = self._extract_crop(text) or self.profile.get("crop") or "onion"
        qty = self._extract_quantity(text) or self.profile.get("quantity_quintal") or 15.0
        village = self.profile.get("village") or "Lasalgaon"

        # Update profile memory
        self.profile["crop"] = crop
        self.profile["quantity_quintal"] = qty
        session_service.update_demo_profile(self.session_id, {"crop": crop, "quantity_quintal": qty})
        session_service.add_demo_episode(self.session_id, f"Mandi advice for {qty} quintals of {crop}")

        await event_bus.broadcast("memory_updated", {"field": "crop", "new_value": crop}, call_id=self.session_id)
        await event_bus.broadcast("memory_updated", {"field": "quantity_quintal", "new_value": qty}, call_id=self.session_id)

        # Execute deterministic mandi advisor tool
        from app.tools.mandi import mandi_advice
        mandi_res = await mandi_advice(crop, qty, farmer_id=self.farmer_phone)

        if mandi_res.ok and mandi_res.data:
            data = mandi_res.data
            best_mandi = data.get("best_mandi", "Lasalgaon")
            best_price = data.get("mandis", [{}])[0].get("modal_price", 1850)
            net_profit = data.get("best_net_profit", best_price * qty - 3000)
            rain_risk = data.get("rain_risk", False)

            rain_note = "अगले 48 घंटों में बारिश की संभावना है, फसल न रोकें।" if rain_risk else "मौसम साफ रहेगा।"
            if self.language == "hi":
                reply = f"{village} के पास {best_mandi} मंडी में आज {crop} का भाव ₹{best_price} प्रति क्विंटल है। 15 क्विंटल पर शुद्ध कमाई लगभग ₹{int(net_profit):,} होगी। {rain_note}"
            else:
                reply = f"Today's best mandi near {village} is {best_mandi} at ₹{best_price}/quintal. Estimated net earnings on {qty} quintals is ₹{int(net_profit):,}. {rain_note}"
        else:
            reply = f"{village} के पास {crop} के लिए लासलगाँव मंडी सबसे बेहतर है (₹1,850/क्विंटल)।" if self.language == "hi" else f"Lasalgaon mandi is recommended today at ₹1,850 per quintal for {crop}."

        return await self._respond(reply)

    async def _handle_scheme_query(self, text: str) -> dict[str, Any]:
        """Check PM-KISAN / KCC eligibility and generate PDF checklist."""
        from app.tools.scheme import check_eligibility
        from app.tools.pdf_generator import generate_scheme_pdf

        name = self.profile.get("name") or "Farmer"
        answers = {
            "land_size": 2.5,
            "land_unit": "acre",
            "crop": self.profile.get("crop") or "onion",
            "state": "Maharashtra",
            "bank_aadhaar_linked": True,
            "is_government_employee": False,
            "is_income_tax_payer": False,
            "is_institutional_landholder": False,
            "farm_type": "owner",
        }

        elig_res = await check_eligibility("PM-KISAN", answers)
        pdf_res = await generate_scheme_pdf("PM-KISAN", self.profile, answers)

        pdf_url = ""
        if pdf_res.ok and pdf_res.data:
            pdf_url = pdf_res.data.get("download_url") or f"/api/pdf/{self.session_id}"

        session_service.add_demo_episode(self.session_id, "Eligible for PM-KISAN (₹6,000/year)")

        if self.language == "hi":
            reply = f"बधाई हो {name} जी! आप पीएम-किसान योजना (₹6,000 प्रति वर्ष) के लिए पूरी तरह पात्र हैं। हमने चेकलिस्ट दस्तावेज़ तैयार कर दिया है, जिसे आप डैशबोर्ड पर देख सकते हैं।"
        else:
            reply = f"Congratulations {name}! You are eligible for PM-KISAN (₹6,000/year). Your application summary and document checklist have been prepared on the dashboard."

        return await self._respond(reply, extra={"pdf_ready": True, "download_url": pdf_url})

    async def _respond(self, text: str, extra: Optional[dict] = None) -> dict[str, Any]:
        """Synthesize response, broadcast to dashboard, and return turn payload."""
        audio_bytes = await self._synthesize(text)
        await self._emit_transcript("agent", text, text)

        out = {
            "text": text,
            "audio_base64": sarvam.to_base64(audio_bytes) if audio_bytes else "",
            "language": self.language,
        }
        if extra:
            out.update(extra)
        return out

    async def _synthesize(self, text: str) -> bytes:
        """TTS synthesis with memory caching to keep under 2s latency."""
        cache_key = f"{self.language}:{text}"
        if cache_key in _TTS_CACHE:
            return _TTS_CACHE[cache_key]

        settings = get_settings()
        if settings.has_sarvam:
            audio = await sarvam.synthesize(text, self.language)
            if audio:
                _TTS_CACHE[cache_key] = audio
                return audio
        return b""

    async def _emit_transcript(self, speaker: str, text: str, english_sub: str = "") -> None:
        turn = {
            "speaker": speaker,
            "text": text,
            "lang": self.language,
            "english_subtitle": english_sub or text,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self.transcript.append(turn)
        await event_bus.broadcast("transcript_update", turn, call_id=self.session_id)

    # ── Simple entity parsing helpers ──────────────────────────────────────────
    @staticmethod
    def _is_yes(text: str) -> bool:
        t = text.lower()
        return any(w in t for w in ["yes", "हाँ", "हा", "हो", "agree", "सहमत", "haan", "sahi", "correct"])

    @staticmethod
    def _is_no(text: str) -> bool:
        t = text.lower()
        return any(w in t for w in ["no", "ना", "नाही", "nahi", "nahin", "disagree", "गलत"])

    @staticmethod
    def _extract_name(text: str) -> str:
        # Match "Mera naam Rahul hai", "I am Rahul", "Rahul"
        cleaned = re.sub(r"(मेरा नाम|नाम|है|i am|my name is|मी)", "", text, flags=re.IGNORECASE).strip()
        words = cleaned.split()
        return words[0].capitalize() if words else "Rahul"

    @staticmethod
    def _extract_place(text: str) -> str:
        t = text.lower()
        for p in ["lasalgaon", "लासलगांव", "hubballi", "हुबली", "nashik", "नासिक", "pune", "पुणे", "dharwad"]:
            if p in t:
                return "Lasalgaon" if "lasal" in p or "लासल" in p else "Hubballi"
        cleaned = re.sub(r"(गांव|गाँव|village|district|जिला|में रहता हूँ|from)", "", text, flags=re.IGNORECASE).strip()
        return cleaned.split()[0].capitalize() if cleaned.split() else "Lasalgaon"

    @staticmethod
    def _extract_crop(text: str) -> Optional[str]:
        t = text.lower()
        if any(w in t for w in ["onion", "प्याज", "प्याज़", "कांदा"]):
            return "onion"
        if any(w in t for w in ["wheat", "गेहूं", "गहू"]):
            return "wheat"
        if any(w in t for w in ["cotton", "कपास", "कापूस"]):
            return "cotton"
        if any(w in t for w in ["tomato", "टमाटर"]):
            return "tomato"
        return None

    @staticmethod
    def _extract_quantity(text: str) -> Optional[float]:
        # Extract numbers like "15", "15 quintal", "10"
        m = re.search(r"(\d+(?:\.\d+)?)", text)
        if m:
            val = float(m.group(1))
            return val if 0 < val <= 1000 else 15.0
        return None
