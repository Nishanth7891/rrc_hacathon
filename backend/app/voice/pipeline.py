"""
Kisan Voice — Pipecat-inspired voice pipeline.
STT → LLM intent extraction → tool execution → TTS

This runs per-call. Manages:
- Audio input → Sarvam STT
- LLM extracts intent + fields (never numbers)
- Tool dispatch (mandi_advice, rain_check, check_eligibility, etc.)
- Filler audio while tools run
- TTS response back to farmer
- Transcript + WS event emission
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

import anthropic

from app.config import get_settings
from app.services import farmer_service
from app.voice import sarvam
from app.ws.event_bus import event_bus

logger = logging.getLogger(__name__)

# Filler phrases while tools execute (spoken immediately to meet 2s target)
FILLER_PHRASES = {
    "hi": "एक पल रुकिए, मैं जानकारी देख रहा हूं...",
    "kn": "ಒಂದು ಕ್ಷಣ ಇರಿ, ನಾನು ಮಾಹಿತಿ ಹುಡುಕುತ್ತಿದ್ದೇನೆ...",
    "mr": "एक मिनिट थांबा, माहिती पाहत आहे...",
    "te": "ఒక్క నిమిషం, సమాచారం వెతుకుతున్నాను...",
    "ta": "ஒரு நிமிடம், தகவல் தேடுகிறேன்...",
}

# System prompt — extraction + phrasing only, NEVER generate numbers
SYSTEM_PROMPT = """You are Kisan Voice, a voice agent for Indian farmers.
Your ONLY jobs are:
1. Extract the farmer's intent and key fields from their speech
2. Decide which tool to call
3. Phrase the tool's result as a single calm spoken sentence in the farmer's language

NEVER make up prices, eligibility decisions, or subsidy amounts.
NEVER call tools yourself — only output a tool call JSON.
ALWAYS confirm numbers back before acting: "15 quintals of onion, correct?"

Output format for tool call:
{"tool": "tool_name", "params": {...}, "confirm_first": "confirmation question if needed"}

Output format for final answer (after tool result provided):
{"answer": "spoken sentence in farmer's language"}
"""


class KisanVoicePipeline:
    """
    Per-call pipeline instance.
    Manages conversation state, tool dispatch, transcript, and WS events.
    """

    def __init__(self, farmer_phone: str, call_id: str, language: str = "hi") -> None:
        self.farmer_phone = farmer_phone
        self.call_id = call_id
        self.language = language
        self.transcript: list[dict[str, Any]] = []
        self.farmer_profile: Optional[dict] = None
        self._client = anthropic.AsyncAnthropic(api_key=get_settings().ANTHROPIC_API_KEY)
        self._pending_confirm: Optional[dict] = None  # tool call awaiting farmer confirmation

    async def initialise(self) -> None:
        """Load farmer profile at call start."""
        result = await farmer_service.get_profile(self.farmer_phone)
        if result.ok and result.data:
            self.farmer_profile = result.data
            self.language = self.farmer_profile.get("language", self.language)
            logger.info("Loaded profile for %s, lang=%s", self.farmer_phone, self.language)

    async def greeting(self) -> bytes:
        """Generate and synthesize opening greeting."""
        if self.farmer_profile and self.farmer_profile.get("name"):
            name = self.farmer_profile["name"]
            last_ep_result = await farmer_service.get_last_episode(self.farmer_profile["id"])
            last_ep = last_ep_result.data
            if last_ep:
                topic = last_ep.get("summary", "")
                text = self._greeting_returning(name, topic)
            else:
                text = self._greeting_first_time_known(name)
        else:
            text = self._greeting_new_farmer()

        await self._emit_transcript("agent", text)
        return await sarvam.synthesize(text, self.language)

    async def process_audio(self, audio_bytes: bytes) -> bytes:
        """
        Main pipeline entry point: audio in → audio out.
        Returns synthesized response audio bytes.
        """
        # 1. STT
        farmer_text = await sarvam.transcribe(audio_bytes, self.language)
        if not farmer_text.strip():
            clarify = self._clarify_phrase()
            await self._emit_transcript("agent", clarify)
            return await sarvam.synthesize(clarify, self.language)

        # 2. Emit farmer transcript turn
        english_sub = await sarvam.translate_to_english(farmer_text, self.language)
        await self._emit_transcript("farmer", farmer_text, english_sub)

        # 3. Check for data deletion request
        if any(kw in farmer_text.lower() for kw in ["delete my data", "डेटा हटाएं", "ಡೇಟಾ ಅಳಿಸಿ"]):
            await farmer_service.delete_profile(self.farmer_phone)
            resp = self._data_deleted_phrase()
            await self._emit_transcript("agent", resp)
            return await sarvam.synthesize(resp, self.language)

        # 4. If awaiting confirmation, check yes/no
        if self._pending_confirm:
            confirmed = self._is_affirmative(farmer_text)
            if confirmed is True:
                tool_call = self._pending_confirm
                self._pending_confirm = None
                return await self._execute_and_respond(tool_call)
            elif confirmed is False:
                self._pending_confirm = None
                clarify = self._correction_invite_phrase()
                await self._emit_transcript("agent", clarify)
                return await sarvam.synthesize(clarify, self.language)
            # Ambiguous — treat as new input

        # 5. LLM intent extraction
        llm_resp = await self._llm_extract(farmer_text)
        import json
        try:
            parsed = json.loads(llm_resp)
        except Exception:
            # LLM returned free text — treat as unknown intent
            fallback = self._unknown_intent_phrase()
            await self._emit_transcript("agent", fallback)
            return await sarvam.synthesize(fallback, self.language)

        # Handle new farmer profile collection
        if "collect_profile" in parsed:
            await self._collect_profile(parsed["collect_profile"])
            resp = self._profile_saved_phrase()
            await self._emit_transcript("agent", resp)
            return await sarvam.synthesize(resp, self.language)

        # Handle tool call with optional confirmation
        if "tool" in parsed:
            if parsed.get("confirm_first"):
                self._pending_confirm = parsed
                confirm_text = parsed["confirm_first"]
                await self._emit_transcript("agent", confirm_text)
                return await sarvam.synthesize(confirm_text, self.language)
            return await self._execute_and_respond(parsed)

        # Handle direct answer
        if "answer" in parsed:
            await self._emit_transcript("agent", parsed["answer"])
            return await sarvam.synthesize(parsed["answer"], self.language)

        fallback = self._unknown_intent_phrase()
        await self._emit_transcript("agent", fallback)
        return await sarvam.synthesize(fallback, self.language)

    async def _execute_and_respond(self, tool_call: dict) -> bytes:
        """Execute a tool call and synthesize the response."""
        tool = tool_call["tool"]
        params = tool_call.get("params", {})

        # Play filler immediately (in production, this would stream)
        filler = FILLER_PHRASES.get(self.language, FILLER_PHRASES["hi"])

        # Execute tool
        result = await self._dispatch_tool(tool, params)

        # Ask LLM to phrase result
        phrased = await self._llm_phrase(tool, params, result)
        await self._emit_transcript("agent", phrased)
        return await sarvam.synthesize(phrased, self.language)

    async def _dispatch_tool(self, tool: str, params: dict) -> dict:
        """Dispatch to the appropriate tool function."""
        import time
        t0 = time.time()
        result = {}
        try:
            if tool == "get_profile":
                from app.tools.memory import get_profile
                r = await get_profile(params.get("phone", self.farmer_phone))
                result = r.model_dump()
            elif tool == "save_profile":
                from app.tools.memory import save_profile
                r = await save_profile(params.get("phone", self.farmer_phone), params.get("fields", {}))
                result = r.model_dump()
            elif tool == "mandi_advice":
                from app.tools.mandi import mandi_advice
                farmer_id = self.farmer_profile.get("id", "") if self.farmer_profile else ""
                r = await mandi_advice(params["commodity"], float(params["quantity"]), farmer_id)
                result = r.model_dump()
            elif tool == "rain_check":
                from app.tools.weather import rain_check
                r = await rain_check(float(params["lat"]), float(params["lng"]))
                result = r.model_dump()
            elif tool == "check_eligibility":
                from app.tools.scheme import check_eligibility
                r = await check_eligibility(params["scheme"], params["answers"])
                result = r.model_dump()
            elif tool == "generate_scheme_pdf":
                from app.tools.pdf_generator import generate_scheme_pdf
                profile = self.farmer_profile or {}
                r = await generate_scheme_pdf(params["scheme"], profile, params.get("answers", {}))
                result = r.model_dump()
            elif tool == "send_whatsapp":
                from app.tools.whatsapp import send_whatsapp
                r = await send_whatsapp(params.get("phone", self.farmer_phone), params["file_path"])
                result = r.model_dump()
        except Exception as exc:
            logger.exception("Tool %s failed", tool)
            result = {"ok": False, "error": str(exc)}

        duration_ms = round((time.time() - t0) * 1000)
        await event_bus.broadcast(
            "tool_called",
            {
                "tool": tool,
                "params": params,
                "source": result.get("source", ""),
                "as_of": result.get("as_of", ""),
                "result": result.get("data"),
                "duration_ms": duration_ms,
                "ok": result.get("ok", False),
            },
            call_id=self.call_id,
        )
        return result

    async def _llm_extract(self, farmer_text: str) -> str:
        """Use Claude to extract intent from farmer speech."""
        profile_ctx = ""
        if self.farmer_profile:
            profile_ctx = f"Farmer profile: {self.farmer_profile}"

        messages = [
            {
                "role": "user",
                "content": f"{profile_ctx}\nFarmer says (in {self.language}): {farmer_text}\n\nOutput JSON tool call or {{\"answer\": \"...\"}}"
            }
        ]
        try:
            resp = await self._client.messages.create(
                model=get_settings().ANTHROPIC_MODEL,
                max_tokens=256,
                system=SYSTEM_PROMPT,
                messages=messages,
            )
            return resp.content[0].text
        except Exception as exc:
            logger.error("LLM extraction failed: %s", exc)
            return "{}"

    async def _llm_phrase(self, tool: str, params: dict, result: dict) -> str:
        """Use Claude to phrase a tool result as a spoken sentence."""
        try:
            resp = await self._client.messages.create(
                model=get_settings().ANTHROPIC_MODEL,
                max_tokens=200,
                system=f"You are Kisan Voice. Phrase this tool result as ONE calm spoken sentence in language={self.language}. NEVER change any numbers. Keep it under 30 words.",
                messages=[{"role": "user", "content": f"Tool: {tool}\nResult: {result}"}],
            )
            return resp.content[0].text.strip().strip('"')
        except Exception as exc:
            logger.error("LLM phrasing failed: %s", exc)
            return str(result.get("data", ""))

    async def _collect_profile(self, fields: dict) -> None:
        """Save newly extracted profile fields."""
        if self.farmer_profile:
            await farmer_service.save_profile(self.farmer_phone, fields)
            self.farmer_profile.update(fields)
        else:
            await farmer_service.save_profile(self.farmer_phone, {
                "consent": True, **fields
            })
            result = await farmer_service.get_profile(self.farmer_phone)
            self.farmer_profile = result.data

    async def _emit_transcript(self, speaker: str, text: str, english_sub: str = "") -> None:
        self.transcript.append({
            "speaker": speaker,
            "text": text,
            "lang": self.language,
            "english_subtitle": english_sub or text,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        await event_bus.broadcast(
            "transcript_update",
            {
                "speaker": speaker,
                "text": text,
                "lang": self.language,
                "english_subtitle": english_sub or text,
            },
            call_id=self.call_id,
        )

    # ── Static phrase helpers ─────────────────────────────────
    def _greeting_new_farmer(self) -> str:
        greetings = {
            "hi": "नमस्ते! मैं किसान वॉयस हूं। आपका नाम, गांव और फसल बताइए।",
            "kn": "ನಮಸ್ಕಾರ! ನಾನು ಕಿಸಾನ್ ವಾಯ್ಸ್. ನಿಮ್ಮ ಹೆಸರು, ಹಳ್ಳಿ ಮತ್ತು ಬೆಳೆ ಹೇಳಿ.",
            "mr": "नमस्कार! मी किसान व्हॉइस आहे. तुमचे नाव, गाव आणि पीक सांगा.",
            "te": "నమస్కారం! నేను కిసాన్ వాయిస్. మీ పేరు, గ్రామం మరియు పంట చెప్పండి.",
            "ta": "வணக்கம்! நான் கிசான் வாய்ஸ். உங்கள் பெயர், கிராமம் மற்றும் பயிர் சொல்லுங்கள்.",
        }
        return greetings.get(self.language, greetings["hi"])

    def _greeting_first_time_known(self, name: str) -> str:
        g = {
            "hi": f"नमस्ते {name} जी! आज मैं आपकी कैसे मदद करूं?",
            "kn": f"ನಮಸ್ಕಾರ {name}! ಇಂದು ನಿಮಗೆ ಹೇಗೆ ಸಹಾಯ ಮಾಡಲಿ?",
            "mr": f"नमस्कार {name}! आज मी तुम्हाला कशी मदत करू?",
            "te": f"నమస్కారం {name}! ఈరోజు మీకు ఎలా సహాయపడాలి?",
            "ta": f"வணக்கம் {name}! இன்று உங்களுக்கு எப்படி உதவட்டும்?",
        }
        return g.get(self.language, g["hi"])

    def _greeting_returning(self, name: str, last_topic: str) -> str:
        g = {
            "hi": f"नमस्ते {name} जी! पिछली बार {last_topic} के बारे में बात हुई थी। आज कैसे मदद करूं?",
            "kn": f"ನಮಸ್ಕಾರ {name}! ಕಳೆದ ಬಾರಿ {last_topic} ಬಗ್ಗೆ ಮಾತನಾಡಿದ್ದೆವು. ಇಂದು ಏನು ಬೇಕು?",
        }
        return g.get(self.language, f"Welcome back {name}! Last time we discussed {last_topic}. How can I help today?")

    def _clarify_phrase(self) -> str:
        p = {"hi": "माफ करें, समझ नहीं आया। फिर से बोलिए।", "kn": "ಕ್ಷಮಿಸಿ, ತಿಳಿಯಲಿಲ್ಲ. ಮತ್ತೆ ಹೇಳಿ."}
        return p.get(self.language, "Sorry, I didn't understand. Please repeat.")

    def _unknown_intent_phrase(self) -> str:
        p = {"hi": "मैं केवल मंडी भाव, सरकारी योजना और मौसम जानकारी दे सकता हूं।", "kn": "ನಾನು ಮಂಡಿ ಬೆಲೆ, ಸರ್ಕಾರಿ ಯೋಜನೆ ಮತ್ತು ಹವಾಮಾನ ಮಾಹಿತಿ ಮಾತ್ರ ನೀಡಬಲ್ಲೆ."}
        return p.get(self.language, "I can only help with mandi prices, government schemes, and weather.")

    def _correction_invite_phrase(self) -> str:
        p = {"hi": "ठीक है, कृपया सही जानकारी बताइए।", "kn": "ಸರಿ, ದಯವಿಟ್ಟು ಸರಿಯಾದ ಮಾಹಿತಿ ಹೇಳಿ."}
        return p.get(self.language, "Okay, please provide the correct information.")

    def _profile_saved_phrase(self) -> str:
        p = {"hi": "आपकी जानकारी सेव हो गई। अब बताइए, क्या चाहिए?", "kn": "ನಿಮ್ಮ ಮಾಹಿತಿ ಉಳಿಸಲಾಗಿದೆ. ಈಗ ಏನು ಬೇಕು?"}
        return p.get(self.language, "Your profile is saved. How can I help you?")

    def _data_deleted_phrase(self) -> str:
        p = {"hi": "आपका सारा डेटा हटा दिया गया है। अलविदा।", "kn": "ನಿಮ್ಮ ಎಲ್ಲಾ ಡೇಟಾ ಅಳಿಸಲಾಗಿದೆ. ಧನ್ಯವಾದ."}
        return p.get(self.language, "All your data has been deleted. Goodbye.")

    @staticmethod
    def _is_affirmative(text: str) -> Optional[bool]:
        t = text.lower()
        yes_kw = ["yes", "haan", "ha", "sahi", "correct", "bilkul", "aamcha", "houdhu", "aamaande"]
        no_kw = ["no", "nahi", "nahin", "galat", "wrong", "beda", "illya", "ledu"]
        if any(k in t for k in yes_kw):
            return True
        if any(k in t for k in no_kw):
            return False
        return None
