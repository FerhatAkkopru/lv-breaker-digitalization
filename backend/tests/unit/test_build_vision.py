"""Which vision LLM the reading worker gets: none, or the Pydantic AI adapter named by LLM_MODEL."""

import pytest
from pydantic_ai.exceptions import UserError

from app.adapters.outbound.llm.pydantic_ai_vision_reader import PydanticAiVisionReader
from app.main import build_vision
from app.settings import Settings

BASE = {"DATABASE_URL": "postgresql+psycopg://user:pw@localhost/db"}


def test_no_model_means_no_second_opinion():
    assert build_vision(Settings.from_env(BASE)) is None


def test_a_named_model_gets_the_pydantic_ai_adapter(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test-not-real")
    settings = Settings.from_env({**BASE, "LLM_MODEL": "openrouter:openrouter/free"})
    assert isinstance(build_vision(settings), PydanticAiVisionReader)


def test_a_missing_key_stops_the_worker_at_start_up_naming_the_variable(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    settings = Settings.from_env({**BASE, "LLM_MODEL": "openrouter:openrouter/free"})
    with pytest.raises(UserError, match="OPENROUTER_API_KEY"):
        build_vision(settings)
