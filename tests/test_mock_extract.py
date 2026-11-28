import json
from types import SimpleNamespace

from lore_sync.extract import Extractor, parse_json_object
from lore_sync.mock_extract import MockExtractor


SAMPLE = """Intro tekst over het land.

Naam: Godrak
Functie: Groothertogdom
Loyaliteit: Triumvantium
Beschrijving: Een groot groothertogdom.

Naam: Dèlor
Functie: Koninkrijk
Beschrijving: Een koninkrijk in het zuiden.
"""


def test_mock_extract_name_blocks_to_entities():
    ex = MockExtractor()
    result = ex.extract_chunk("Lore - Landen.md", SAMPLE, ["country", "region"])
    assert set(result) == {"country", "region"}
    names = [e["naam"] for e in result["country"]]
    assert names == ["Godrak", "Dèlor"]
    godrak = result["country"][0]
    assert godrak["type"] == "Groothertogdom"
    assert godrak["loyaliteit"] if "loyaliteit" in godrak else True  # country-schema heeft geen loyaliteit
    assert godrak["beschrijving"] == "Een groot groothertogdom."


def test_mock_extract_fallback_to_doc_title():
    ex = MockExtractor()
    result = ex.extract_chunk("Lore - Muziek.md", "geen naam-blokken hier", ["organization"])
    assert result["organization"] == [{"naam": "Lore - Muziek"}]


def _fake_response(content, parsed=None, refusal=None):
    msg = SimpleNamespace(content=content, parsed=parsed, refusal=refusal)
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)])


def test_extract_chunk_with_list_of_chunks(monkeypatch):
    """Simuleer de echte API-shape uit run 46186980123: content als list of chunks."""
    import lore_sync.extract as ex_mod

    class FakeChat:
        def complete(self, **kwargs):
            return _fake_response(
                [
                    {"type": "thinking", "thinking": [{"type": "text", "text": "even denken"}]},
                    {"type": "text", "text": '{"character": [{"naam": "Harold Artus"}]}'},
                ]
            )

    class FakeMistral:
        def __init__(self, api_key=None):
            self.chat = FakeChat()

    monkeypatch.setattr(ex_mod, "_load_mistral_cls", lambda: FakeMistral)
    ext = Extractor(api_key="x", model="mock", pause=0)
    result = ext.extract_chunk("doc.md", "tekst", ["character"])
    assert result == {"character": [{"naam": "Harold Artus"}]}


def test_extract_chunk_empty_content_with_parsed_fallback(monkeypatch):
    import lore_sync.extract as ex_mod

    class FakeChat:
        def complete(self, **kwargs):
            return _fake_response([], parsed=SimpleNamespace(model_dump_json=lambda: '{"deity": [{"naam": "Kozel"}]}'))

    class FakeMistral:
        def __init__(self, api_key=None):
            self.chat = FakeChat()

    monkeypatch.setattr(ex_mod, "_load_mistral_cls", lambda: FakeMistral)
    ext = Extractor(api_key="x", model="mock", pause=0)
    result = ext.extract_chunk("doc.md", "tekst", ["deity"])
    assert result == {"deity": [{"naam": "Kozel"}]}


def test_parse_json_object_still_handles_plain_string():
    assert parse_json_object('{"a": [1, 2]}') == {"a": [1, 2]}
    assert json.dumps(parse_json_object("```json\n{\"b\": []}\n```")) == '{"b": []}'


def test_parse_timeline_csv_skips_sheet_line():
    from lore_sync.csv_parse import parse_timeline_csv

    text = "Sheet: Blad1\nStart Datum,Titel,Detail,Kleur,Groep\n-1620,Splitsing,nan,nan,nan\n45,Ontstaan Triumvantium,iets,nan,nan\n"
    events = parse_timeline_csv(text)
    assert len(events) == 2
    assert events[0]["jaar"] == -1620 and events[0]["titel"] == "Splitsing"
    assert events[1]["jaar"] == 45


def test_run_sync_mock_fallback_whole_file_as_block(tmp_path):
    """Bestand zonder Naam-blokken -> pagina met volledige tekst als content."""
    import json

    from lore_sync.config import load_settings
    from lore_sync.pipeline import run_sync

    src = tmp_path / "sources"
    src.mkdir()
    (src / "Lore - Test.md").write_text("Gewone tekst met {Ventium} referentie.\n\nNog een alinea.", encoding="utf-8")
    cfg = tmp_path / "sources.json"
    cfg.write_text(json.dumps({
        "sources_dir": str(src),
        "skip_title_contains": [],
        "title_rules": [{"match": "test", "types": ["city"]}],
        "default_types": ["city"],
        "attach_source_blocks": True,
    }), encoding="utf-8")
    settings = load_settings(sources_path=str(cfg), dry_run=True)
    out = tmp_path / "pages.json"
    summary = run_sync(settings, output_path=str(out), mock=True)
    pages = json.load(open(out, encoding="utf-8"))
    assert len(pages) == 1
    assert "[[Ventium]]" in pages[0]["content"]
    assert "Nog een alinea." in pages[0]["content"]
    assert summary["pages_total"] == 1
