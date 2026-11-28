"""Ask SwasthyaGrid: tool-calling over live data, through the LLM router (Bedrock on AWS) or Gemini.

Agent loop: user message -> Gemini decides which tool(s) to call -> tools
execute against services/ -> results fed back -> final natural-language answer.
Max 5 iterations with a graceful fallback if the API key/quota is unavailable
or the loop stalls.

Gemini is used for EXPLANATION only, never prediction (docs/05-ai-engine.md) —
every tool call reads already-computed forecasts/recommendations; the model
just narrates them.

Uses the `google-genai` SDK (the successor to the deprecated
`google-generativeai` package, which mishandles newer non-`AIza`-prefixed
API key formats and mistakenly sends them as OAuth bearer tokens).
"""

import json
import logging

from app.core.config import Settings
from app.logistics.protocol import InsightsQuery, LogisticsQuery
from app.prompts.system_prompt import SYSTEM_PROMPT
from app.services.district_service import DistrictService
from app.services.forecast_service import ForecastService
from app.services.recommendation_service import RecommendationService
from app.tools.v2 import build_tool_functions, build_tools

logger = logging.getLogger(__name__)

MAX_TOOL_ITERATIONS = 5

FALLBACK_MESSAGE = (
    "Ask SwasthyaGrid is unavailable right now: no language model is configured or reachable. "
    "The rest of the dashboard (forecasts, recommendations, district map) works without it."
)


class HealthAgent:
    def __init__(
        self,
        settings: Settings,
        district: DistrictService,
        forecast: ForecastService,
        recommendation: RecommendationService,
        logistics: LogisticsQuery | None = None,
        insights: InsightsQuery | None = None,
        router=None,
    ):
        self.settings = settings
        # When logistics/insights are not passed, the v2 tools resolve them
        # lazily from app.api.deps at call time (lane A provides them).
        self.tools = build_tools(district, forecast, recommendation, logistics, insights)
        self._client = None

        if settings.gemini_api_key:
            try:
                from google import genai

                self._client = genai.Client(api_key=settings.gemini_api_key)
            except Exception:  # pragma: no cover - defensive, library/env issues
                logger.exception("Failed to initialize Gemini client")
                self._client = None

        self._router = router
        self._fns = build_tool_functions(district, forecast, recommendation, logistics, insights)

    def ask(self, message: str) -> dict:
        if self.settings.bedrock_enabled or self._client is None:
            return self._ask_router(message)
        return self._ask_gemini(message)

    def _router_or_default(self):
        if self._router is None:
            from app.api.deps import get_llm_router

            self._router = get_llm_router()
        return self._router

    def _ask_router(self, message: str) -> dict:
        from app.tools.schemas import TOOL_SCHEMAS

        router = self._router_or_default()
        if not router.configured:
            return {"answer": FALLBACK_MESSAGE, "tool_calls": [], "confidence": None}
        msgs: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": message}]
        used: list[str] = []
        try:
            for _ in range(MAX_TOOL_ITERATIONS):
                res, _provider = router.complete_sync(messages=msgs, tools=TOOL_SCHEMAS, max_tokens=700, temperature=0.2)
                if not res.tool_calls:
                    return {"answer": res.content or FALLBACK_MESSAGE, "tool_calls": used, "confidence": 90 if used else 70}
                msgs.append({"role": "assistant", "content": res.content or "", "tool_calls": res.tool_calls})
                for call in res.tool_calls:
                    fn = call.get("function") or {}
                    name = str(fn.get("name") or "")
                    try:
                        args = json.loads(fn.get("arguments") or "{}")
                    except (ValueError, TypeError):
                        args = {}
                    impl = self._fns.get(name)
                    try:
                        out = impl(**args).llm if impl else {"error": f"Unknown tool '{name}'"}
                    except TypeError as exc:
                        out = {"error": f"Bad arguments for {name}: {exc}"}
                    used.append(name)
                    msgs.append({"role": "tool", "tool_call_id": call.get("id") or name, "content": json.dumps(out, default=str)[:6000]})
            return {"answer": FALLBACK_MESSAGE, "tool_calls": used, "confidence": None}
        except Exception:  # pragma: no cover - network failures
            logger.exception("Router agent loop failed")
            return {"answer": FALLBACK_MESSAGE, "tool_calls": used, "confidence": None}

    def _ask_gemini(self, message: str) -> dict:
        try:
            from google.genai import types

            chat = self._client.chats.create(
                model=self.settings.gemini_model,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    tools=self.tools,
                ),
            )
            response = chat.send_message(message)
            tool_calls = [
                part.function_call.name
                for content in chat.get_history()
                for part in (content.parts or [])
                if getattr(part, "function_call", None)
            ][:MAX_TOOL_ITERATIONS]
            return {
                "answer": response.text,
                "tool_calls": tool_calls,
                "confidence": 90 if tool_calls else 70,
            }
        except Exception:  # pragma: no cover - network/quota failures
            logger.exception("Gemini agent loop failed")
            return {"answer": FALLBACK_MESSAGE, "tool_calls": [], "confidence": None}
