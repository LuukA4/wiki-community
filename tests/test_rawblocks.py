from lore_sync.rawblocks import block_to_markdown, find_section_for, split_name_blocks

PERSONEN_SAMPLE = (
    "Inleiding over personen.\r\n\r\n"
    "\tNaam: Krastus Suyckerbuyck I\r\n"
    "Familie: Suyckerbuyck\r\n"
    "Functie: Koning\r\n"
    "\tInformatie: \r\n"
    "Koning Krastus, was vroeger hertog van {Koringland}.\r\n"
    "Hij groeide op in Ventium.\r\n\r\n"
    "\tNaam: -\r\n"
    "Familie: -\r\n\r\n"
    "\tNaam: {Anna} de Voorbeeldige\r\n"
    "Informatie: Kent {Bollet}.\r\n"
)

KAUR_SAMPLE = (
    "Baronie Kaurum (ook wel \"Het Land van Kaur\") is een baronie van Castavonië.\r\n"
    "Kaurum kiest de kant van Ursihr.\r\n\r\n"
    "Het hertogdom Ursihr ontstond na een interne breuk.\r\n"
)


def test_split_name_blocks_maps_normalized_names():
    blocks = split_name_blocks(PERSONEN_SAMPLE)
    assert set(blocks) == {"krastus suyckerbuyck i", "anna de voorbeeldige"}
    assert "Koning Krastus" in blocks["krastus suyckerbuyck i"]
    assert "Kent {Bollet}." in blocks["anna de voorbeeldige"]


def test_find_section_for_prose_docs():
    section = find_section_for("Baronie Kaurum", KAUR_SAMPLE)
    assert section is not None
    assert "baronie van Castavonië" in section
    assert find_section_for("Onbestaand", KAUR_SAMPLE) is None


def test_block_to_markdown_bolds_labels_and_drops_name_line():
    block = split_name_blocks(PERSONEN_SAMPLE)["krastus suyckerbuyck i"]
    md = block_to_markdown(block)
    assert "Naam:" not in md
    assert "**Familie:** Suyckerbuyck" in md
    assert "**Informatie:**" in md
    assert "Koning Krastus, was vroeger hertog van {Koringland}." in md
    assert "{Koringland}" in md  # linkconversie gebeurt later in page_builder
