from lore_sync import local_source


def _make_sources(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "Lore - Personen.md").write_text("Naam: Anna\nInformatie: test", encoding="utf-8")
    (tmp_path / "Tijdlijn.csv").write_text("Titel,Start Datum\nX,42", encoding="utf-8")
    (tmp_path / "sub" / "foto.png").write_bytes(b"\x89PNG")
    (tmp_path / "notitie.xyz").write_text("onbekend type", encoding="utf-8")
    return tmp_path


def test_iter_local_files_maps_extensions_and_recurses(tmp_path):
    metas = local_source.iter_local_files(_make_sources(tmp_path))
    by_name = {m["name"]: m for m in metas}
    assert by_name["Lore - Personen.md"]["mimeType"] == "application/vnd.google-apps.document"
    assert by_name["Tijdlijn.csv"]["mimeType"] == "application/vnd.google-apps.spreadsheet"
    assert by_name["foto.png"]["mimeType"] == "image/png"
    assert by_name["foto.png"]["id"] == "sub/foto.png"
    assert by_name["notitie.xyz"]["mimeType"] == "application/octet-stream"
    assert local_source.is_image_mime(by_name["foto.png"]["mimeType"])
    assert not local_source.is_image_mime(by_name["Tijdlijn.csv"]["mimeType"])


def test_iter_local_files_missing_dir(tmp_path):
    assert local_source.iter_local_files(tmp_path / "bestaat-niet") == []


def test_export_text_and_read_bytes(tmp_path):
    metas = {m["name"]: m for m in local_source.iter_local_files(_make_sources(tmp_path))}
    assert "Naam: Anna" in local_source.export_file_text(metas["Lore - Personen.md"])
    assert local_source.read_file_bytes(metas["foto.png"]) == b"\x89PNG"


def test_is_text_mime_matches_by_mime_not_extension():
    from lore_sync import local_source
    assert local_source.is_text_mime("application/vnd.google-apps.document")
    assert local_source.is_text_mime("application/vnd.google-apps.spreadsheet")
    assert not local_source.is_text_mime(".md")
    assert not local_source.is_text_mime("image/jpeg")
    assert not local_source.is_text_mime("application/octet-stream")
    assert not local_source.is_text_mime(None)
