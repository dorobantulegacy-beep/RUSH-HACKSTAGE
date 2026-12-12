import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from pydantic import BaseModel, Field, ValidationError

from ai_engine import cli
from ai_engine import client as gemini
from ai_engine.schemas import ReelEDL
from ai_engine.validators import validate_and_clamp_edl


def test_vertex_uses_project_adc_even_when_studio_key_is_provided(monkeypatch):
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "true")
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "rush-517508")
    monkeypatch.delenv("GOOGLE_CLOUD_LOCATION", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "studio-test-key")
    with patch.object(gemini.genai, "Client") as factory:
        assert gemini.get_gemini_client(api_key="explicit-test-key") is factory.return_value
    factory.assert_called_once_with(vertexai=True, project="rush-517508", location="global")


def test_vertex_request_uses_inclusive_minimum_with_local_edl_validation():
    proposed = {
        "target_duration_sec": 17,
        "segments": [
            {"file_id": "original", "source": "livestream", "start_sec": 0.0, "end_sec": 0.0, "reason": "Test"}
        ],
    }
    generate = Mock(return_value=SimpleNamespace(parsed=proposed))
    active_client = SimpleNamespace(vertexai=True, models=SimpleNamespace(generate_content=generate))
    edl = gemini.generate_structured(
        contents=["Test"],
        response_schema=ReelEDL,
        system_instruction="Test",
        client=active_client,
    )
    schema = generate.call_args.kwargs["config"].response_schema
    assert "exclusiveMinimum" not in json.dumps(schema)
    assert schema["$defs"]["ReelSegment"]["properties"]["end_sec"]["minimum"] == 0.0
    assert edl.segments[0].end_sec == 0.0
    validated = validate_and_clamp_edl(edl, {"original": 60.0}, {"original": "livestream"})
    assert validated.segments
    assert all(0 <= segment.start_sec < segment.end_sec <= 60 for segment in validated.segments)


def test_vertex_schema_converts_nested_exclusive_bounds_without_weakening_local_validation():
    class StrictSegment(BaseModel):
        end_sec: float = Field(gt=0.0)

    class StrictReel(BaseModel):
        segments: list[StrictSegment]

    schema = gemini._vertex_response_schema(StrictReel)
    assert "exclusiveMinimum" not in json.dumps(schema)
    assert schema["$defs"]["StrictSegment"]["properties"]["end_sec"]["minimum"] == 0.0
    with pytest.raises(ValidationError):
        StrictReel(segments=[{"end_sec": 0.0}])


def test_cli_check_key_keeps_expected_vertex_model_and_reply(monkeypatch, capsys):
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "true")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.8-flash")
    generate = Mock(return_value=SimpleNamespace(text="RUSH_OK\n"))
    monkeypatch.setattr(cli, "get_gemini_client", lambda: SimpleNamespace(models=SimpleNamespace(generate_content=generate)))
    assert cli.main(["--check-key"]) == 0
    assert capsys.readouterr().out == "Mode=Vertex AI (ADC) | Model=gemini-3.8-flash | Reply=RUSH_OK\n"
    generate.assert_called_once_with(model="gemini-3.8-flash", contents="Răspunde cu un singur cuvânt: RUSH_OK")
