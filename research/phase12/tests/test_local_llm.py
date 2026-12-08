import json

import pytest
from ledger_research.data import LABELS

from encoder_pilot.local_llm import request_prediction, validate_output


@pytest.mark.parametrize(
    "text,reason,expected,valid",
    [
        ('{"decision":"Food and dining"}', "stop", LABELS[0], True),
        ('{"decision":"Needs review"}', "stop", None, True),
        ('{"decision":"Other"}', "stop", "<invalid>", False),
        ('{"decision":"Income"}', "stop", "<invalid>", False),
        ('{"decision":"Needs review","extra":1}', "stop", "<invalid>", False),
        ("not json", "stop", "<invalid>", False),
        ('{"decision":"Needs review"}', "length", "<invalid>", False),
    ],
)
def test_strict_schema(text, reason, expected, valid):
    assert validate_output(text, reason) == (expected, valid)


def test_description_only_stateless_local_request(monkeypatch):
    from encoder_pilot import local_llm

    captured = []

    def fake_api(path, body, timeout=60):
        captured.append((path, body))
        return {"message": {"content": '{"decision":"Needs review"}'}, "done_reason": "stop"}

    monkeypatch.setattr(local_llm, "api", fake_api)
    config = {"system": "fixed", "schema": {"type": "object"}, "options": {"num_ctx": 2048}}
    result = request_prediction("test", "fictional", config)
    assert result["prediction"] is None and result["valid"]
    path, body = captured[0]
    assert path == "/api/chat" and body["think"] is False
    assert body["messages"] == [
        {"role": "system", "content": "fixed"},
        {"role": "user", "content": json.dumps({"description": "fictional"})},
    ]
    assert "tools" not in body and "images" not in body


def test_frozen_examples_are_training_only_and_no_labels_enter_user_payload():
    from ledger_research.data import generated

    from encoder_pilot.local_llm import PROMPT

    config = json.loads(PROMPT.read_text())
    train = {r["id"]: r for r in generated()["train"]}
    assert len(config["example_source_ids"]) == 8
    assert all(i in train for i in config["example_source_ids"])
    assert config["schema"]["additionalProperties"] is False
    assert config["schema"]["properties"]["decision"]["enum"] == [*LABELS, "Needs review"]
    assert config["options"]["num_ctx"] == 2048 and config["options"]["temperature"] == 0
