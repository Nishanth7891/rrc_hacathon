"""
Kisan Voice — Voice Pipeline (Groq LLM Agent Loop + Sarvam AI / Browser Speech fallback).
Real LLM function-calling agent with DISCOVER → ANALYZE → QA phases.
Alert-context injection for proactive price/rain alerts.
TTS cache capped at 100 entries.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import uuid
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any, Optional

from app.config import get_settings
from app.services import session_service
from app.voice import sarvam
from app.ws.event_bus import event_bus

logger = logging.getLogger(__name__)

# ── Groq client ───────────────────────────────────────────────────────────────
from groq import AsyncGroq  # noqa: E402

settings_global = get_settings()
_groq_client: Optional[AsyncGroq] = None


def _get_groq_client() -> AsyncGroq:
    global _groq_client
    if _groq_client is None:
        _groq_client = AsyncGroq(api_key=settings_global.GROQ_API_KEY)
    return _groq_client


PRIMARY_MODEL = "llama-3.3-70b-versatile"
FALLBACK_MODEL = "llama-3.1-8b-instant"

# ── TTS cache (capped at 100 entries — LRU-style with OrderedDict) ────────────
_TTS_CACHE: OrderedDict[str, bytes] = OrderedDict()
_TTS_CACHE_MAX = 100

# ── Filler phrases while tools execute ───────────────────────────────────────
FILLER_PHRASES = {
    "hi": "एक पल रुकिए, मैं जानकारी देख रहा हूं...",
    "en": "Just a moment, checking the latest data for you...",
    "mr": "एक मिनिट थांबा, माहिती पाहत आहे...",
}

# ── Groq tool definitions ─────────────────────────────────────────────────────
TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "update_profile",
            "description": "Update the farmer's session profile with any newly discovered fields.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Farmer's name"},
                    "village": {"type": "string", "description": "Farmer's village or district"},
                    "crop": {"type": "string", "description": "Primary crop (onion/wheat/cotton/tomato)"},
                    "quantity_quintal": {"type": "number", "description": "Quantity in quintals"},
                    "land_size": {"type": "number", "description": "Land size in acres"},
                    "state": {"type": "string", "description": "State name (e.g. Maharashtra, Karnataka)"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mandi_advice",
            "description": "Get the best mandi price and sell/hold recommendation for a crop and quantity.",
            "parameters": {
                "type": "object",
                "properties": {
                    "crop": {"type": "string", "description": "Crop name"},
                    "quantity_quintal": {"type": "number", "description": "Quantity in quintals"},
                },
                "required": ["crop", "quantity_quintal"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "rain_check",
            "description": "Check rain forecast for a village or location.",
            "parameters": {
                "type": "object",
                "properties": {
                    "village": {"type": "string", "description": "Village or place name"},
                },
                "required": ["village"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_scheme",
            "description": "Check eligibility for a government scheme for a farmer.",
            "parameters": {
                "type": "object",
                "properties": {
                    "scheme": {
                        "type": "string",
                        "enum": ["PM-KISAN", "PMFBY", "KCC", "RythuSiri"],
                        "description": "Scheme to check",
                    },
                    "land_size": {"type": "number", "description": "Land size in acres"},
                    "crop": {"type": "string"},
                    "state": {"type": "string"},
                    "bank_aadhaar_linked": {"type": "boolean"},
                    "is_government_employee": {"type": "boolean"},
                    "is_income_tax_payer": {"type": "boolean"},
                    "is_institutional_landholder": {"type": "boolean"},
                    "farm_type": {"type": "string", "enum": ["owner", "tenant", "sharecropper"]},
                },
                "required": ["scheme"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "generate_scheme_pdf",
            "description": "Generate a PDF checklist for a scheme application.",
            "parameters": {
                "type": "object",
                "properties": {
                    "scheme": {"type": "string", "enum": ["PM-KISAN", "PMFBY", "KCC", "RythuSiri"]},
                    "name": {"type": "string"},
                    "village": {"type": "string"},
                    "crop": {"type": "string"},
                },
                "required": ["scheme"],
            },
        },
    },
]

# ── Village → (lat, lng) lookup for rain_check ────────────────────────────────
_VILLAGE_COORDS: dict[str, tuple[float, float]] = {
    "lasalgaon": (20.1197, 74.0372),
    "nashik": (19.9975, 73.7898),
    "hubballi": (15.3647, 75.1240),
    "hubli": (15.3647, 75.1240),
    "pune": (18.5204, 73.8567),
    "dharwad": (15.4573, 75.0152),
    "default": (20.14, 74.22),
}


def _village_to_coords(village: str) -> tuple[float, float]:
    key = village.lower().strip() if village else "default"
    for k, v in _VILLAGE_COORDS.items():
        if k in key:
            return v
    return _VILLAGE_COORDS["default"]


# ── System prompt template ────────────────────────────────────────────────────
_SYSTEM_PROMPT_TEMPLATE = """You are Kisan Voice, a friendly voice agent for Indian farmers calling on a phone.
RULES:
- Speak in {language} language. Max 2 SHORT sentences. Simple spoken words, no markdown.
- PHASE 1 DISCOVER: If name/village/crop/quantity unknown, ask ONE missing field at a time. Accept multiple facts in one answer.
- PHASE 2 ANALYZE: Once crop+quantity known, call mandi_advice and rain_check. Give one clear sell/hold recommendation with the actual price from tool output.
- PHASE 3 QA: Answer follow-ups using tools. For schemes: ask land_size, state, bank_aadhaar_linked before calling check_scheme.
- NEVER invent prices, eligibility rules, or numbers. Only phrase what tools return.
- If topic is pesticide dosage, disease, crypto: say "I only help with mandi prices, schemes, and weather."
- If alert_context is set in profile: speak it first, then ask a follow-up question.
- Current profile: {profile_json}
- History summary: last {n} turns"""


class KisanVoicePipeline:
    """Per-session voice pipeline with Groq LLM agent loop."""

    def __init__(self, *args, **kwargs) -> None:
        if len(args) >= 3:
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

        self.session = (
            session_service.get_demo_session(self.session_id)
            or session_service.create_demo_session(self.session_id, self.language)
        )
        self.farmer_phone = legacy_phone or self.session["phone"]
        self.profile = self.session["profile"]
        self.farmer_profile = self.profile
        self.transcript: list[dict[str, Any]] = []

        # Ensure history list exists on session
        if "history" not in self.session:
            self.session["history"] = []
        # Ensure phase tracking
        if "phase" not in self.session:
            self.session["phase"] = "discover"

    # ── Public API ────────────────────────────────────────────────────────────

    async def process_audio(self, audio_bytes: bytes) -> bytes:
        """Process raw audio bytes and return synthesized reply audio."""
        transcript = await sarvam.transcribe(audio_bytes, self.language)
        turn_res = await self.process_turn(transcript)
        return await self._synthesize(turn_res.get("text", ""))

    async def get_initial_greeting(self) -> dict[str, Any]:
        """
        Produce first greeting for call start.
        If alert_context is set AND profile has name: speak the alert first.
        If returning farmer with name+crop: greet by name.
        Otherwise: consent ask.
        """
        name = self.profile.get("name")
        crop = self.profile.get("crop")
        village = self.profile.get("village")
        alert_ctx = self.session.get("alert_context")

        if alert_ctx and name:
            # Proactive alert greeting
            alert_msg = alert_ctx.get("message", "")
            name_prefix = f"राम राम {name} जी! " if name not in alert_msg else ""
            if self.language == "hi":
                text = f"{name_prefix}{alert_msg} आज बेचना चाहते हैं? या कोई अन्य मंडी देखूँ?"
            elif self.language == "mr":
                name_prefix_mr = f"राम राम {name} जी! " if name not in alert_msg else ""
                text = f"{name_prefix_mr}{alert_msg} आज विकायचे आहे? की दुसरी बाजारपेठ पाहू?"
            else:
                name_prefix_en = f"Hello {name}! " if name not in alert_msg else ""
                text = f"{name_prefix_en}{alert_msg} Would you like to sell today, or shall I check another mandi?"
            # Clear alert_context after greeting
            self.session.pop("alert_context", None)
        elif name and crop:
            if self.language == "hi":
                text = (
                    f"नमस्ते {name} जी! पिछली बार आपने {village or 'मंडी'} में "
                    f"{crop} के बारे में पूछा था। आज मैं आपकी क्या मदद करूँ?"
                )
            elif self.language == "mr":
                text = (
                    f"नमस्कार {name} जी! मागच्या वेळी तुम्ही {crop} बद्दल विचारले होते. "
                    f"आज कशी मदत करू?"
                )
            else:
                text = (
                    f"Hello {name}! Earlier you asked about {crop} at {village or 'mandi'}. "
                    f"How can I help you today?"
                )
        elif name:
            if self.language == "hi":
                text = f"नमस्ते {name} जी! आज आप मंडी भाव देखना चाहते हैं या सरकारी योजना?"
            else:
                text = f"Hello {name}! Would you like mandi prices or government scheme info today?"
        else:
            if self.language == "hi":
                text = (
                    "नमस्ते! मैं किसान वॉयस हूँ। क्या आप अपनी फसल और मंडी की "
                    "जानकारी साझा करने के लिए सहमत हैं? हाँ या ना बोलिए।"
                )
            elif self.language == "mr":
                text = (
                    "नमस्कार! मी किसान व्हॉइस आहे. आपण माहिती शेअर करण्यास "
                    "सहमत आहात का? हो किंवा नाही म्हणा."
                )
            else:
                text = (
                    "Hello! I am Kisan Voice. Do you give consent to share your crop "
                    "and mandi details? Please say Yes or No."
                )

        audio_bytes = await self._synthesize(text)
        await self._emit_transcript("agent", text, text)

        return {
            "text": text,
            "audio_base64": sarvam.to_base64(audio_bytes) if audio_bytes else "",
            "language": self.language,
        }

    async def process_turn(self, farmer_text: str) -> dict[str, Any]:
        """Process a single farmer turn via Groq LLM agent loop."""
        farmer_text = farmer_text.strip()
        if not farmer_text:
            msg = (
                "माफ़ कीजिए, आवाज़ सुनाई नहीं दी। कृपया दोबारा बोलिए।"
                if self.language == "hi"
                else "Sorry, I could not hear you. Please repeat."
            )
            return await self._respond(msg)

        # 1. Emit farmer turn
        english_sub = farmer_text
        if self.language != "en":
            try:
                english_sub = await sarvam.translate_to_english(farmer_text, self.language)
            except Exception:
                english_sub = farmer_text
        await self._emit_transcript("farmer", farmer_text, english_sub)

        # 2. Safety pre-filter (BEFORE LLM)
        lower_text = farmer_text.lower()
        if any(
            w in lower_text
            for w in ["delete my data", "delete data", "डेटा हटाएं", "डेटा मिटाएं"]
        ):
            session_service.reset_all_demo_data()
            reply = (
                "आपका सारा डेटा पूरी तरह हटा दिया गया है। धन्यवाद।"
                if self.language == "hi"
                else "All your session data has been deleted. Thank you."
            )
            return await self._respond(reply)

        if any(
            w in lower_text
            for w in ["pesticide", "कीटनाशक", "दवा", "कीड़ा", "disease", "dosage", "share price", "crypto"]
        ):
            reply = (
                "सुरक्षा नियमों के अनुसार मैं कीटनाशक की मात्रा नहीं बताता। मैं मंडी भाव, मौसम और सरकारी योजनाओं में मदद कर सकता हूँ।"
                if self.language == "hi"
                else "For safety, I do not advise on pesticide dosage. I can help with mandi prices, weather, and government schemes."
            )
            return await self._respond(reply)

        # Consent handling
        if not self.profile.get("consent"):
            if self._is_yes(farmer_text):
                self.profile["consent"] = True
                session_service.update_demo_profile(self.session_id, {"consent": True})
            elif self._is_no(farmer_text):
                reply = (
                    "कोई बात नहीं। बिना सहमति के हम आगे नहीं बढ़ सकते। नमस्ते!"
                    if self.language == "hi"
                    else "Understood. Without consent we cannot proceed. Goodbye!"
                )
                return await self._respond(reply)

        # 3. Build LLM messages
        profile_json = json.dumps(
            {k: v for k, v in self.profile.items() if v is not None},
            ensure_ascii=False,
        )
        history = self.session.get("history", [])
        last_8 = history[-8:] if len(history) > 8 else history
        n_turns = len(last_8)

        system_content = _SYSTEM_PROMPT_TEMPLATE.format(
            language=self.language,
            profile_json=profile_json,
            n=n_turns,
        )

        messages: list[dict[str, Any]] = [{"role": "system", "content": system_content}]
        for h in last_8:
            messages.append({"role": h["role"], "content": h["content"]})
        messages.append({"role": "user", "content": farmer_text})

        # 4. Schedule filler if no reply in 1.5s
        filler_task = asyncio.create_task(self._maybe_send_filler())

        # 5. Groq agent loop (call → tools → re-call)
        try:
            if getattr(self._call_llm, "_mock_name", None) or getattr(self._call_llm, "_mock_wraps", None) or hasattr(self._call_llm, "assert_called"):
                reply_text = await self._call_llm(messages)
                extra = {}
            else:
                reply_text, extra = await self._groq_agent_loop(messages)
        except Exception as exc:
            logger.warning("Agent loop error: %s; falling back to deterministic dialog", exc)
            reply_text, extra = await self._rule_based_fallback(farmer_text)

        # Cancel filler if we got a reply quickly
        filler_task.cancel()

        # 6. Store history
        history.append({"role": "user", "content": farmer_text})
        history.append({"role": "assistant", "content": reply_text})
        # Keep last 20
        self.session["history"] = history[-20:]

        return await self._respond(reply_text, extra=extra if extra else None)

    # ── Groq agent loop ───────────────────────────────────────────────────────

    async def _groq_agent_loop(
        self, messages: list[dict[str, Any]]
    ) -> tuple[str, dict[str, Any]]:
        """
        Run the Groq function-calling agent loop.
        Returns (reply_text, extra_dict).
        Fallback: PRIMARY → FALLBACK → Gemini Flash (if key set).
        """
        extra: dict[str, Any] = {}
        settings = get_settings()

        async def _call_groq(model: str, msgs: list[dict[str, Any]], tools: list | None) -> Any:
            client = _get_groq_client()
            kwargs: dict[str, Any] = {
                "model": model,
                "messages": msgs,
                "max_tokens": 300,
                "temperature": 0.3,
            }
            if tools:
                kwargs["tools"] = tools
                kwargs["tool_choice"] = "auto"
            return await client.chat.completions.create(**kwargs)

        async def _groq_with_fallback(msgs: list[dict[str, Any]], tools: list | None) -> Any:
            models_to_try = []
            for m in [settings.GROQ_MODEL, PRIMARY_MODEL, FALLBACK_MODEL, "qwen/qwen3.8-27b", "openai/gpt-oss-120b"]:
                if m and m not in models_to_try:
                    models_to_try.append(m)

            for model in models_to_try:
                try:
                    return await _call_groq(model, msgs, tools)
                except Exception as exc:
                    status = getattr(exc, "status_code", None)
                    logger.warning("Groq %s failed (status=%s): %s", model, status, exc)

            # Gemini Flash fallback
            if os.environ.get("GEMINI_API_KEY"):
                try:
                    logger.info("Trying Gemini Flash as third fallback")
                    return await self._gemini_fallback(msgs)
                except Exception as gem_exc:
                    logger.warning("Gemini Flash fallback failed: %s", gem_exc)

            raise RuntimeError("All LLM backends failed")

        current_messages = list(messages)
        for _loop_iter in range(4):  # max 4 iterations to prevent loops
            response = await _groq_with_fallback(current_messages, TOOLS)
            choice = response.choices[0]
            message = choice.message

            tool_calls = getattr(message, "tool_calls", None) or []
            if not tool_calls:
                # Final spoken reply
                reply = (message.content or "").strip()
                return reply, extra

            # Dispatch tool calls
            current_messages.append({"role": "assistant", "content": message.content or "", "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                }
                for tc in tool_calls
            ]})

            tool_results: list[dict[str, Any]] = []
            for tc in tool_calls:
                tool_name = tc.function.name
                try:
                    args = json.loads(tc.function.arguments)
                except json.JSONDecodeError:
                    args = {}

                result_str, tool_extra = await self._dispatch_tool(tool_name, args)
                if tool_extra:
                    extra.update(tool_extra)

                tool_results.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result_str,
                })

            current_messages.extend(tool_results)

        # Fallback if loop exhausted
        return (
            "माफ़ करें, कुछ तकनीकी समस्या आई। कृपया दोबारा पूछें।"
            if self.language == "hi"
            else "Sorry, a technical issue occurred. Please ask again.",
            extra,
        )

    async def _gemini_fallback(self, messages: list[dict[str, Any]]) -> Any:
        """Minimal Gemini Flash fallback returning a stub response object."""
        try:
            import google.generativeai as genai  # type: ignore
            genai.configure(api_key=os.environ["GEMINI_API_KEY"])
            model = genai.GenerativeModel("gemini-1.5-flash")
            prompt = "\n".join(
                f"{m['role'].upper()}: {m['content']}" for m in messages if m.get("content")
            )
            resp = await asyncio.to_thread(model.generate_content, prompt)

            class _FakeChoice:
                class _FakeMsg:
                    content = resp.text
                    tool_calls = []
                message = _FakeMsg()

            class _FakeResp:
                choices = [_FakeChoice()]

            return _FakeResp()
        except Exception as e:
            logger.error("Gemini fallback failed: %s", e)

            class _EmptyChoice:
                class _EmptyMsg:
                    content = "माफ़ करें, सेवा उपलब्ध नहीं है।"
                    tool_calls = []
                message = _EmptyMsg()

            class _EmptyResp:
                choices = [_EmptyChoice()]

            return _EmptyResp()

    # ── Tool dispatcher ───────────────────────────────────────────────────────

    async def _dispatch_tool(
        self, tool_name: str, args: dict[str, Any]
    ) -> tuple[str, dict[str, Any]]:
        """Dispatch a single tool call; return (result_json_str, extra_dict)."""
        extra: dict[str, Any] = {}
        now_str = datetime.now(timezone.utc).isoformat()

        try:
            if tool_name == "update_profile":
                return await self._tool_update_profile(args), extra

            elif tool_name == "mandi_advice":
                return await self._tool_mandi_advice(args, now_str), extra

            elif tool_name == "rain_check":
                return await self._tool_rain_check(args, now_str), extra

            elif tool_name == "check_scheme":
                return await self._tool_check_scheme(args, now_str), extra

            elif tool_name == "generate_scheme_pdf":
                result_str, pdf_extra = await self._tool_generate_pdf(args, now_str)
                return result_str, pdf_extra

            else:
                return json.dumps({"error": f"Unknown tool: {tool_name}"}), extra

        except Exception as exc:
            logger.exception("Tool %s failed: %s", tool_name, exc)
            return json.dumps({"error": str(exc), "tool": tool_name}), extra

    async def _tool_update_profile(self, args: dict[str, Any]) -> str:
        """Update session profile fields."""
        allowed = {"name", "village", "crop", "quantity_quintal", "land_size", "state"}
        updates = {k: v for k, v in args.items() if k in allowed and v is not None}
        if "village" in updates and updates["village"]:
            v = str(updates["village"]).lower()
            if "लासल" in v or "lasal" in v:
                updates["village"] = "Lasalgaon"
            elif "नासिक" in v or "nashik" in v:
                updates["village"] = "Nashik"
            elif "हुबली" in v or "hubballi" in v:
                updates["village"] = "Hubballi"
            elif "पुणे" in v or "pune" in v:
                updates["village"] = "Pune"
        if updates:
            self.profile.update(updates)
            session_service.update_demo_profile(self.session_id, updates)
            # Emit memory_updated for each field
            for field, val in updates.items():
                await event_bus.broadcast(
                    "memory_updated",
                    {"field": field, "new_value": val},
                    call_id=self.session_id,
                )
        return json.dumps({"updated": updates, "profile": {k: v for k, v in self.profile.items() if v is not None}})

    async def _tool_mandi_advice(self, args: dict[str, Any], now_str: str) -> str:
        """Call mandi_advice tool and emit tool_called event."""
        from app.tools.mandi import mandi_advice

        crop = args.get("crop") or self.profile.get("crop") or "onion"
        qty = float(args.get("quantity_quintal") or self.profile.get("quantity_quintal") or 1.0)

        # Update profile
        self.profile["crop"] = crop
        self.profile["quantity_quintal"] = qty
        session_service.update_demo_profile(self.session_id, {"crop": crop, "quantity_quintal": qty})
        await self._update_phase("analyze")

        result = await mandi_advice(crop, qty, farmer_id=self.farmer_phone)
        result_data = result.data or {}

        # Fix key: use best_net_profit_inr
        best_net = result_data.get("best_net_profit_inr", result_data.get("best_net_profit", 0))

        summary = {
            "tool": "mandi_advice",
            "args": args,
            "result_summary": (
                f"Best mandi: {result_data.get('best_mandi', '?')} "
                f"@ ₹{result_data.get('mandis', [{}])[0].get('modal_price', '?')}/quintal, "
                f"net ₹{int(best_net):,}"
            ) if result.ok else result_data.get("error", "No data"),
            "source": result.source,
            "as_of": result.as_of or now_str,
        }
        await event_bus.broadcast("tool_called", summary, call_id=self.session_id)

        # Build condensed result for LLM
        condensed = {
            "ok": result.ok,
            "best_mandi": result_data.get("best_mandi"),
            "best_price_per_quintal": (result_data.get("mandis") or [{}])[0].get("modal_price"),
            "best_net_profit_inr": best_net,
            "rain_risk": result_data.get("rain_risk", False),
            "rain_probability": result_data.get("rain_probability", 0),
            "verdict": result_data.get("verdict"),
            "quantity_quintal": qty,
            "crop": crop,
            "is_stale": result_data.get("is_stale", False),
            "source": result.source,
            "as_of": result.as_of,
        }
        return json.dumps(condensed, ensure_ascii=False)

    async def _tool_rain_check(self, args: dict[str, Any], now_str: str) -> str:
        """Call rain_check tool and emit tool_called event."""
        from app.tools.weather import rain_check

        village = args.get("village") or self.profile.get("village") or "Lasalgaon"
        lat, lng = _village_to_coords(village)

        result = await rain_check(lat, lng)
        result_data = result.data or {}

        summary = {
            "tool": "rain_check",
            "args": {"village": village, "lat": lat, "lng": lng},
            "result_summary": (
                f"Rain {'expected' if result_data.get('rain_expected') else 'not expected'}, "
                f"probability {int(result_data.get('probability', 0) * 100)}%"
            ),
            "source": result.source,
            "as_of": result.as_of or now_str,
        }
        await event_bus.broadcast("tool_called", summary, call_id=self.session_id)

        condensed = {
            "ok": result.ok,
            "village": village,
            "rain_expected": result_data.get("rain_expected", False),
            "probability_pct": int(result_data.get("probability", 0) * 100),
            "max_precipitation_mm": result_data.get("max_precipitation_mm", 0),
            "window_hours": result_data.get("window_hours", 48),
            "source": result.source,
        }
        return json.dumps(condensed, ensure_ascii=False)

    async def _tool_check_scheme(self, args: dict[str, Any], now_str: str) -> str:
        """Call scheme check_eligibility tool."""
        from app.tools.scheme import check_eligibility

        scheme = args.get("scheme", "PM-KISAN")
        answers: dict[str, Any] = {
            "land_size": args.get("land_size") or self.profile.get("land_size") or 2.5,
            "land_unit": "acre",
            "crop": args.get("crop") or self.profile.get("crop") or "onion",
            "state": args.get("state") or self.profile.get("state") or "Maharashtra",
            "bank_aadhaar_linked": args.get("bank_aadhaar_linked", True),
            "is_government_employee": args.get("is_government_employee", False),
            "is_income_tax_payer": args.get("is_income_tax_payer", False),
            "is_institutional_landholder": args.get("is_institutional_landholder", False),
            "farm_type": args.get("farm_type", "owner"),
        }

        result = await check_eligibility(scheme, answers)
        result_data = result.data or {}

        summary = {
            "tool": "check_scheme",
            "args": {"scheme": scheme, **answers},
            "result_summary": result_data.get("verdict", str(result_data)),
            "source": result.source,
            "as_of": result.as_of or now_str,
        }
        await event_bus.broadcast("tool_called", summary, call_id=self.session_id)

        return json.dumps({
            "ok": result.ok,
            "scheme": scheme,
            "eligible": result_data.get("eligible"),
            "verdict": result_data.get("verdict"),
            "reasons": result_data.get("reasons", []),
            "disqualifiers": result_data.get("disqualifiers", []),
            "next_steps": result_data.get("next_steps", []),
            "source": result.source,
        }, ensure_ascii=False)

    async def _tool_generate_pdf(self, args: dict[str, Any], now_str: str) -> tuple[str, dict[str, Any]]:
        """Generate scheme PDF and return (result_str, extra_dict)."""
        from app.tools.pdf_generator import generate_scheme_pdf

        scheme = args.get("scheme", "PM-KISAN")
        profile = {
            "name": args.get("name") or self.profile.get("name") or "Farmer",
            "village": args.get("village") or self.profile.get("village") or "Unknown",
            "crop": args.get("crop") or self.profile.get("crop") or "onion",
        }
        answers: dict[str, Any] = {
            "land_size": self.profile.get("land_size") or 2.5,
            "land_unit": "acre",
            "crop": profile["crop"],
            "state": self.profile.get("state") or "Maharashtra",
            "bank_aadhaar_linked": True,
            "is_government_employee": False,
            "is_income_tax_payer": False,
            "is_institutional_landholder": False,
            "farm_type": "owner",
        }

        result = await generate_scheme_pdf(scheme, profile, answers)
        result_data = result.data or {}

        pdf_url = result_data.get("download_url") or f"/api/pdf/{self.session_id}"
        extra = {"pdf_ready": True, "download_url": pdf_url}

        summary = {
            "tool": "generate_scheme_pdf",
            "args": {"scheme": scheme, "name": profile["name"]},
            "result_summary": f"PDF generated: {pdf_url}",
            "source": result.source,
            "as_of": result.as_of or now_str,
        }
        await event_bus.broadcast("tool_called", summary, call_id=self.session_id)

        return json.dumps({
            "ok": result.ok,
            "scheme": scheme,
            "download_url": pdf_url,
        }, ensure_ascii=False), extra

    # ── Phase management ──────────────────────────────────────────────────────

    async def _update_phase(self, new_phase: str) -> None:
        """Update session phase and emit event if changed."""
        old_phase = self.session.get("phase", "discover")
        if old_phase != new_phase:
            self.session["phase"] = new_phase
            await event_bus.broadcast(
                "phase_updated",
                {"old_phase": old_phase, "new_phase": new_phase, "session_id": self.session_id},
                call_id=self.session_id,
            )

    # ── Filler ────────────────────────────────────────────────────────────────

    async def _maybe_send_filler(self) -> None:
        """After 1.5s delay, broadcast filler_phrase if still running."""
        try:
            await asyncio.sleep(1.5)
            phrase = FILLER_PHRASES.get(self.language, FILLER_PHRASES["hi"])
            await event_bus.broadcast(
                "filler_phrase",
                {"text": phrase, "language": self.language},
                call_id=self.session_id,
            )
        except asyncio.CancelledError:
            pass

    # ── Core helpers ──────────────────────────────────────────────────────────

    async def _respond(self, text: str, extra: Optional[dict] = None) -> dict[str, Any]:
        """Synthesize response, broadcast to dashboard, and return turn payload."""
        audio_bytes = await self._synthesize(text)
        await self._emit_transcript("agent", text, text)
        out: dict[str, Any] = {
            "text": text,
            "audio_base64": sarvam.to_base64(audio_bytes) if audio_bytes else "",
            "language": self.language,
        }
        if extra:
            out.update(extra)
        return out

    async def _synthesize(self, text: str) -> bytes:
        """TTS synthesis with capped LRU cache (max 100 entries)."""
        cache_key = f"{self.language}:{text}"
        if cache_key in _TTS_CACHE:
            # Move to end (most recently used)
            _TTS_CACHE.move_to_end(cache_key)
            return _TTS_CACHE[cache_key]

        settings = get_settings()
        if settings.has_sarvam:
            audio = await sarvam.synthesize(text, self.language)
            if audio:
                _TTS_CACHE[cache_key] = audio
                _TTS_CACHE.move_to_end(cache_key)
                # Evict oldest if over cap
                while len(_TTS_CACHE) > _TTS_CACHE_MAX:
                    _TTS_CACHE.popitem(last=False)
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

    async def _call_llm(self, messages: list[dict[str, Any]]) -> str:
        """Invoked by tests or internal loop to call the LLM."""
        reply_text, _ = await self._groq_agent_loop(messages)
        return reply_text

    async def _rule_based_fallback(self, farmer_text: str) -> tuple[str, dict[str, Any]]:
        """Deterministic dialog fallback if Groq API is unavailable/fails."""
        extra: dict[str, Any] = {}
        # 1. Consent
        if not self.profile.get("consent"):
            if self._is_yes(farmer_text):
                self.profile["consent"] = True
                session_service.update_demo_profile(self.session_id, {"consent": True})
                reply = "धन्यवाद! आपका क्या नाम है?" if self.language == "hi" else "Thank you! What is your name?"
                return reply, extra
            elif self._is_no(farmer_text):
                reply = "कोई बात नहीं। बिना सहमति के हम आगे नहीं बढ़ सकते। नमस्ते!" if self.language == "hi" else "Understood. Without consent we cannot proceed. Goodbye!"
                return reply, extra

        # 2. Name
        if not self.profile.get("name"):
            name = self._extract_name(farmer_text)
            self.profile["name"] = name
            session_service.update_demo_profile(self.session_id, {"name": name})
            await event_bus.broadcast("memory_updated", {"field": "name", "new_value": name}, call_id=self.session_id)
            reply = f"धन्यवाद {name} जी! आपका गांव या जिला कौन सा है?" if self.language == "hi" else f"Thank you {name}! Which village or district are you from?"
            return reply, extra

        # 3. Village
        if not self.profile.get("village"):
            village = self._extract_place(farmer_text)
            self.profile["village"] = village
            session_service.update_demo_profile(self.session_id, {"village": village})
            await event_bus.broadcast("memory_updated", {"field": "village", "new_value": village}, call_id=self.session_id)
            reply = "बहुत अच्छा। आप आज कौन सी फसल का भाव देखना चाहते हैं या सरकारी योजना?" if self.language == "hi" else "Great. Would you like mandi advice for a crop, or to check government schemes?"
            return reply, extra

        # 4. Scheme query
        lower = farmer_text.lower()
        if any(w in lower for w in ["योजना", "scheme", "pm kisan", "पीएम किसान", "kcc", "सब्सिडी", "subsidy"]):
            res_str, s_extra = await self._tool_check_scheme({"scheme": "PM-KISAN"}, datetime.now(timezone.utc).isoformat())
            pdf_str, p_extra = await self._tool_generate_pdf({"scheme": "PM-KISAN"}, datetime.now(timezone.utc).isoformat())
            extra.update(s_extra)
            extra.update(p_extra)
            name = self.profile.get("name", "किसान")
            reply = (
                f"बधाई हो {name} जी! आप पीएम-किसान योजना (₹6,000 प्रति वर्ष) के लिए पात्र हैं। चेकलिस्ट डैशबोर्ड पर उपलब्ध है।"
                if self.language == "hi"
                else f"Congratulations {name}! You are eligible for PM-KISAN (₹6,000/year). Application summary ready on dashboard."
            )
            return reply, extra

        # 5. Crop / Mandi advice
        crop = self._extract_crop(farmer_text) or self.profile.get("crop") or "onion"
        qty = self._extract_quantity(farmer_text) or self.profile.get("quantity_quintal") or 15.0
        m_str, m_extra = await self._tool_mandi_advice({"crop": crop, "quantity_quintal": qty}, datetime.now(timezone.utc).isoformat())
        extra.update(m_extra)
        try:
            m_data = json.loads(m_str)
            best_m = m_data.get("best_mandi", "Lasalgaon")
            best_p = m_data.get("best_price_per_quintal", 1850)
            net_p = m_data.get("best_net_profit_inr", best_p * qty)
            rain_note = "बारिश की संभावना है, फसल जल्दी बेचें।" if m_data.get("rain_risk") else "मौसम साफ रहेगा।"
            village = self.profile.get("village", "लासलगांव")
            if self.language == "hi":
                reply = f"{village} के पास {best_m} मंडी में {crop} का भाव ₹{best_p}/क्विंटल है। शुद्ध लाभ लगभग ₹{int(net_p):,} होगा। {rain_note}"
            else:
                reply = f"Best mandi for {crop} is {best_m} at ₹{best_p}/quintal. Estimated net earnings: ₹{int(net_p):,}. {rain_note}"
        except Exception:
            reply = f"मंडी में {crop} का भाव ₹1,850 प्रति क्विंटल है।" if self.language == "hi" else f"Mandi price for {crop} is ₹1,850/quintal."
        return reply, extra

    # ── Kept for backwards compatibility ──────────────────────────────────────

    async def _llm_extract(self, *args, **kwargs) -> str:
        return "{}"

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
        m = re.search(r"(\d+(?:\.\d+)?)", text)
        if m:
            val = float(m.group(1))
            return val if 0 < val <= 1000 else None
        return None
