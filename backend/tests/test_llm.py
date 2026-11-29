from types import SimpleNamespace

import pytest

from app.config import get_settings
from app.services import llm


def test_read_image_text_refuses_without_a_configured_vision_model(monkeypatch):
    monkeypatch.setattr(get_settings(), "vision_model", "")

    with pytest.raises(ValueError, match="vision_model"):
        llm.read_image_text(b"fake png bytes")


def test_read_image_text_sends_the_image_as_a_data_url_and_returns_the_reply(monkeypatch):
    monkeypatch.setattr(get_settings(), "vision_model", "some-vision-model")
    captured = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured.update(kwargs)
            message = SimpleNamespace(content="Transcribed text")
            return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    monkeypatch.setattr(llm, "_client", lambda: fake_client)

    result = llm.read_image_text(b"fake png bytes")

    assert result == "Transcribed text"
    assert captured["model"] == "some-vision-model"
    content = captured["messages"][0]["content"]
    assert content[0] == {"type": "text", "text": llm.VISION_OCR_PROMPT}
    assert content[1]["type"] == "image_url"
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")
