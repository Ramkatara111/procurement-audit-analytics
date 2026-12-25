"""The only file that talks to the LLM (Claude)."""
import os
from typing import TypeVar

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

from src.config import ROOT

MODEL = "claude-opus-5-6"
T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """A problem with the LLM, with a message that can be shown to the user."""


def ask_llm(system: str, user: str, answer_type: type[T]) -> T:
    """Send one question and get back an object with fixed fields."""
    load_dotenv(ROOT / ".env")
    if os.getenv("ANTHROPIC_API_KEY") == "":
        del os.environ["ANTHROPIC_API_KEY"]  # empty in .env means "not set"
    try:
        response = anthropic.Anthropic(timeout=120).beta.messages.parse(
            model=MODEL,
            max_tokens=16000,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_format=answer_type,
            output_config={"effort": "medium"},
            # If the model declines a harmless request, another model answers it.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError:
        raise LLMError("The Claude API key is not valid. Check ANTHROPIC_API_KEY in .env.")
    except anthropic.RateLimitError:
        raise LLMError("Too many requests. Wait a minute and try again.")
    except anthropic.APIStatusError as error:
        raise LLMError(f"Claude API error: {error.message}")
    except anthropic.APIConnectionError:
        raise LLMError("No connection to the Claude API. Check the internet connection.")
    except ValidationError:
        raise LLMError("The LLM gave an incomplete answer. Try again.")
    except (anthropic.AnthropicError, TypeError):
        # The SDK found no login at all.
        raise LLMError("No Claude API key found. Add ANTHROPIC_API_KEY to .env.")
    if response.stop_reason != "end_turn" or response.parsed_output is None:
        raise LLMError(f"The LLM gave no usable answer ({response.stop_reason}).")
    return response.parsed_output
