import json
import logging
import re
import time

from .schemas import build_extract_schema, schema_json

log = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "Je bent een extractie-assistent voor een fantasy-wiki. Je krijgt tekst uit een lore-bronbestand "
    "(Nederlands) en een JSON-schema. Haal ALLE entiteiten op die expliciet in de tekst "
    "voorkomen en zet ze in het gevraagde JSON-formaat. Verzin niets: alleen entiteiten die in de tekst "
    "staan. Gebruik null of [] voor missende velden. Verwijder wiki-link tekens {} uit namen. "
    "Geef bij 'jaar' een getal (negatief = vóór jaar 0). Antwoord met ALLEEN geldige JSON, geen tekst eromheen."
)


def build_user_prompt(title: str, text: str, types) -> str:
    return (
        f"Document: {title}\n\n"
        f"Extraheer de volgende entiteitstypes als arrays in één JSON-object: {', '.join(types)}\n"
        f"JSON-schema:\n{schema_json(types)}\n\n"
        f"TEKST:\n{text}"
    )


def content_to_text(content) -> str:
    """Normaliseer message.content naar platte tekst.

    Bij structured output (json_schema) geeft de Mistral-API content soms
    terug als een LIST van content-parts, bijv.
    [{"type": "text", "text": "{...}"}] — daar mag geen .strip() op.
    """
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict):
                # TextChunk: {"type": "text", "text": "..."}
                text = part.get("text")
                if text:
                    parts.append(str(text))
                    continue
                # ThinkChunk: {"type": "thinking", "thinking": "..." of [{"text": ...}]}
                thinking = part.get("thinking")
                if isinstance(thinking, str):
                    parts.append(thinking)
                elif isinstance(thinking, list):
                    for t in thinking:
                        if isinstance(t, str):
                            parts.append(t)
                        elif isinstance(t, dict) and t.get("text"):
                            parts.append(str(t["text"]))
        return "\n".join(parts)
    return str(content)


def parse_json_object(raw) -> dict:
    text = content_to_text(raw)
    if not text:
        return {}
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if not match:
            return {}
        try:
            data = json.loads(match.group(0))
        except json.JSONDecodeError:
            return {}
    return data if isinstance(data, dict) else {}


def _load_mistral_cls():
    """Import de Mistral-clientklasse over mistralai-versies heen.

    mistralai 1.x/2.x: `from mistralai import Mistral`.
    mistralai 3.x heeft geen top-level __init__.py meer; de klasse staat in
    `mistralai.client` (anders: ImportError "unknown location").
    """
    try:
        from mistralai import Mistral

        return Mistral
    except ImportError:
        from mistralai.client import Mistral

        return Mistral


class Extractor:
    def __init__(self, api_key: str, model: str, pause: float = 0.5):
        Mistral = _load_mistral_cls()

        self.client = Mistral(api_key=api_key)
        self.model = model
        self.pause = pause

    def extract_chunk(self, title: str, text: str, types) -> dict:
        schema = build_extract_schema(types)
        response = self.client.chat.complete(
            model=self.model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": build_user_prompt(title, text, types)},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {"name": "lore_extract", "schema": schema, "strict": False},
            },
            temperature=0,
        )
        time.sleep(self.pause)
        message = response.choices[0].message
        raw = message.content
        refusal = getattr(message, "refusal", None)
        if refusal:
            log.warning("extract %s: model weigerde (refusal): %s", title, refusal)
        text = content_to_text(raw)
        parsed = parse_json_object(raw)
        if not parsed:
            # SDK kan bij json_schema ook een geparsed object vullen (message.parsed)
            message_parsed = getattr(message, "parsed", None)
            if message_parsed is not None:
                try:
                    parsed = json.loads(message_parsed.model_dump_json()) if hasattr(message_parsed, "model_dump_json") else dict(message_parsed)
                except Exception:
                    parsed = {}
        counts = {k: len(v) for k, v in parsed.items() if isinstance(v, list)}
        log.info(
            "extract %s: content_type=%s len=%d parsed_counts=%s raw_repr=%r",
            title,
            type(raw).__name__,
            len(text),
            counts,
            repr(raw)[:500],
        )
        if not counts and text:
            log.warning("extract %s: parse leverde niets op, text_head=%r", title, text[:500])
        result = {}
        for t in types:
            items = parsed.get(t)
            if isinstance(items, list):
                result[t] = items
        return result
