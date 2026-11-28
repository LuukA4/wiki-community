"""Mock-extractor: offline testmodus voor de pipeline (geen Mistral-API nodig).

Gebruik: `python -m lore_sync sync --dry-run --mock --output /tmp/pages.json`

De mock extraheert entiteiten regelgebaseerd uit de `Naam:`-blokken in de bron
(dezelfde blokken die de pipeline als bronblokken aan pagina's hangt), zodat je de
hele pipeline lokaal kunt testdraaien zonder API-key.
"""

import logging
import re

from . import rawblocks
from .merge import normalize_name
from .schemas import ITEM_SCHEMAS, name_field

log = logging.getLogger(__name__)

LABEL_RE = re.compile(r"^\s*([A-Za-zÀ-ÿ][\wÀ-ÿ \-/&']{1,40}?)\s*:\s*(.+)$", re.MULTILINE)

# label (genormaliseerd) -> schema-veld, voor labels die niet 1-op-1 matchen
LABEL_ALIASES = {
    "eigendom van": "eigenaar",
    "functie": "type",
    "symbool": "embleem",
    "titel": "titels",
    "broers & zussen": "broers_zussen",
    "broers/zussen": "broers_zussen",
    "echtegenote": "echtgenoot",
    "geboorte": "geboortedatum",
    "sterfte": "sterfdatum",
    "locatie": "geboorteplaats",
    "staat/land/rijk": "geboorteplaats",
    "leider": "heerser",
    "leden": "leden",
}


def _label_to_field(label: str, props: set) -> str | None:
    norm = re.sub(r"\s+", "_", label.strip().lower().rstrip(":"))
    if norm in props:
        return norm
    return LABEL_ALIASES.get(norm.replace("_", " ")) or LABEL_ALIASES.get(norm)


class MockExtractor:
    """Vervanger voor Extractor met dezelfde interface, zonder netwerk."""

    def __init__(self, model: str = "mock", pause: float = 0.0):
        self.model = model
        self.pause = pause

    def extract_chunk(self, title: str, text: str, types) -> dict:
        result = {t: [] for t in types}
        if not types:
            return result
        primary = types[0]
        nf = name_field(primary)
        props = set(ITEM_SCHEMAS[primary].get("properties", {}).keys())
        blocks = rawblocks.split_name_blocks(text)
        for m in rawblocks.NAME_LINE.finditer(text):
            name = m.group(1).strip()
            if not name or name == "-":
                continue
            block = blocks.get(normalize_name(name))
            if block is None:
                continue
            item = {nf: name}
            for m in LABEL_RE.finditer(block):
                label = m.group(1).strip()
                value = m.group(2).strip()
                if value in ("-", "{-}", ""):
                    continue
                field = _label_to_field(label, props)
                if field and field != nf:
                    item.setdefault(field, value)
            result[primary].append(item)
        if not blocks:
            # geen Naam-blokken: maak één entiteit van de documenttitel
            doc_name = re.sub(r"\.(md|txt|csv)$", "", title).strip() or "Naamloos"
            result[primary].append({nf: doc_name})
        counts = {t: len(v) for t, v in result.items() if v}
        log.info("mock extract %s: %s", title, counts)
        return result
