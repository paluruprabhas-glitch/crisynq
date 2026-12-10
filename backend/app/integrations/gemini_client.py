import json
import logging
from typing import Any, Dict, Optional

from app.core.config import get_settings
from app.security.guardrails import sanitize_untrusted_dict

settings = get_settings()
logger = logging.getLogger(__name__)


async def invoke_gemini_json(system_instruction: str, prompt_payload: Dict[str, Any]) -> tuple[Optional[Dict[str, Any]], str]:
    """
    Call Google Gemini API with structured JSON output when GEMINI_API_KEY is configured.
    All responses are treated as untrusted input, parsed safely, and sanitized.
    Returns (parsed_dict_or_none, mode_label).
    """
    api_key = settings.GEMINI_API_KEY.strip()
    if not api_key:
        return None, "deterministic_engine"

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        prompt_text = (
            f"{system_instruction}\n\n"
            f"Respond strictly with valid JSON matching the requested schema. "
            f"Do not include markdown fences.\n\nINPUT_DATA:\n{json.dumps(prompt_payload, default=str)}"
        )
        response = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=prompt_text,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.2,
            ),
        )
        raw_text = (response.text or "").strip()
        if not raw_text:
            return None, "deterministic_fallback_empty_gemini"
        parsed = json.loads(raw_text)
        if not isinstance(parsed, dict):
            return None, "deterministic_fallback_non_dict"
        return sanitize_untrusted_dict(parsed), f"gemini:{settings.GEMINI_MODEL}"
    except Exception as exc:
        logger.warning("Gemini API call failed (%s); falling back to deterministic engine.", type(exc).__name__)
        return None, "deterministic_fallback_api_error"
