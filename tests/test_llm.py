"""Tests for src/llm.py with a fake Gemini client, so no real call is made."""
import httpx2
import pytest
from google.genai import errors, types

from src import llm
from src.audit_note import Note

GOOD = '{"what_happened": "Paid early.", "what_to_check": "The receipt."}'


@pytest.fixture
def gemini(monkeypatch):
    """gemini(x) makes the fake client return the text x, or raise the error x."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    def setup(outcome, reason="STOP"):
        class FakeClient:
            def __init__(self, **kwargs):
                self.models = self

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return None

            def generate_content(self, model, contents, config):
                if isinstance(outcome, Exception):
                    raise outcome
                body = {"candidates": [{"finishReason": reason, "content": {"parts": [{"text": outcome}]}}]}
                return types.GenerateContentResponse._from_response(
                    response=body, kwargs={"config": {"response_schema": config.response_schema}})
        monkeypatch.setattr(llm.genai, "Client", FakeClient)
    return setup


def test_good_answer_has_the_fixed_fields(gemini):
    gemini(GOOD)
    assert llm.ask_llm("s", "u", Note) == Note(what_happened="Paid early.", what_to_check="The receipt.")


def api_error(code, message):
    return errors.APIError(code, {"error": {"message": message, "status": "X"}})


@pytest.mark.parametrize("outcome, reason, expected", [
    (api_error(400, "API key not valid."), "STOP", "key is not valid"),
    (api_error(429, "Quota exceeded"), "STOP", "free limit"),
    (api_error(503, "Overloaded"), "STOP", "error 503"),
    (httpx2.ConnectError("down"), "STOP", "No connection"),
    ('{"what_happened": "Paid', "MAX_TOKENS", "no usable answer"),
    ('{"wrong": 1}', "STOP", "no usable answer"),
])
def test_problems_give_a_clear_message(gemini, outcome, reason, expected):
    gemini(outcome, reason)
    with pytest.raises(llm.LLMError, match=expected):
        llm.ask_llm("s", "u", Note)


def test_missing_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    with pytest.raises(llm.LLMError, match="No Gemini API key"):
        llm.ask_llm("s", "u", Note)
