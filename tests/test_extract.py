import json

from lore_sync.extract import build_user_prompt, parse_json_object
from lore_sync.schemas import ITEM_SCHEMAS, build_extract_schema, schema_json


def test_parse_json_object_plain_and_fenced():
    assert parse_json_object('{"a": 1}') == {"a": 1}
    assert parse_json_object('```json\n{"a": [1, 2]}\n```') == {"a": [1, 2]}
    assert parse_json_object("tekst ervoor {\"b\": true} tekst erna") == {"b": True}
    assert parse_json_object("geen json hier") == {}
    assert parse_json_object("") == {}


def test_build_extract_schema_contains_requested_types_only():
    schema = build_extract_schema(["character", "timeline_event"])
    assert set(schema["properties"].keys()) == {"character", "timeline_event"}
    assert schema["properties"]["character"]["items"] == ITEM_SCHEMAS["character"]
    json.dumps(schema)


def test_build_extract_schema_rejects_unknown_type():
    try:
        build_extract_schema(["draak"])
    except ValueError:
        return
    raise AssertionError("ValueError verwacht voor onbekend type")


def test_schema_json_is_valid_json():
    parsed = json.loads(schema_json(["city"]))
    assert "city" in parsed["properties"]


def test_build_user_prompt_contains_title_schema_and_text():
    prompt = build_user_prompt("Lore - Personen", "Naam: X\n", ["character"])
    assert "Lore - Personen" in prompt
    assert "Naam: X" in prompt
    assert '"character"' in prompt


def test_load_mistral_cls_returns_callable():
    from lore_sync.extract import _load_mistral_cls

    cls = _load_mistral_cls()
    assert callable(cls)
    assert cls.__name__ == "Mistral"


def test_content_to_text_handles_list_parts():
    from lore_sync.extract import content_to_text

    assert content_to_text(None) == ""
    assert content_to_text("abc") == "abc"
    assert content_to_text([{"type": "text", "text": '{"a": 1}'}]) == '{"a": 1}'
    assert content_to_text(["x", {"type": "text", "text": "y"}]) == "x\ny"
    assert content_to_text([{"type": "image", "image_url": "..."}]) == ""
    assert content_to_text(123) == "123"


def test_parse_json_object_with_list_content():
    from lore_sync.extract import parse_json_object

    assert parse_json_object([{"type": "text", "text": '{"character": []}'}]) == {"character": []}
    assert parse_json_object([{"type": "text", "text": '```json\n{"a": 2}\n```'}]) == {"a": 2}
    assert parse_json_object([]) == {}
    assert parse_json_object(None) == {}


def test_content_to_text_handles_thinking_chunks():
    from lore_sync.extract import content_to_text

    assert content_to_text([{"type": "thinking", "thinking": "even nadenken"}]) == "even nadenken"
    assert content_to_text([{"type": "thinking", "thinking": [{"type": "text", "text": "abc"}]}]) == "abc"
    assert content_to_text([{"type": "text", "text": '{"a":1}'}, {"type": "thinking", "thinking": "x"}]) == '{"a":1}\nx'
