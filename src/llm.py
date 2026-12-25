"""The only file that talks to the LLM (Google Gemini)."""
import os
from typing import TypeVar

import httpx2
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import BaseModel

from src.config import ROOT

MODEL = "gemini-3.5-flash-lite"
T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """A problem with the LLM, with a message that can be shown to the user."""


def ask_llm(system: str, user: str, answer_type: type[T]) -> T:
    """Send one question and get back an object with fixed fields."""
    load_dotenv(ROOT / ".env")
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        raise LLMError("No Gemini API key found. Add GEMINI_API_KEY to .env.")
    # Busy or over the per-minute limit: wait and try again, 4 tries in total.
    options = types.HttpOptions(timeout=60_000, retry_options=types.HttpRetryOptions(
        attempts=4, initial_delay=5))
    try:
        with genai.Client(api_key=key, vertexai=False, http_options=options) as client:
            response = client.models.generate_content(
                model=MODEL,
                contents=user,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    response_mime_type="application/json",
                    response_schema=answer_type,
                    thinking_config=types.ThinkingConfig(thinking_level="medium"),
                    max_output_tokens=16000,
                ),
            )
    except errors.APIError as error:
        message = error.message or "unknown problem"
        if error.code in (401, 403) or "api key" in message.lower():
            raise LLMError("The Gemini API key is not valid. Check GEMINI_API_KEY in .env.")
        if error.code == 429:
            raise LLMError("The free limit is reached. Wait a minute, or try again tomorrow.")
        raise LLMError(f"Gemini API error {error.code}: {message}")
    except httpx2.HTTPError:
        raise LLMError("No connection to the Gemini API. Check the internet connection.")
    reason = response.candidates[0].finish_reason if response.candidates else None
    if reason != types.FinishReason.STOP or not isinstance(response.parsed, answer_type):
        raise LLMError(f"The LLM gave no usable answer ({reason.value if reason else 'blocked'}).")
    return response.parsed
