import re

from .chunking import split_sections
from .merge import normalize_name

NAME_LINE = re.compile(r"^\s*Naam:\s*(.+?)\s*$", re.MULTILINE)
LABEL_LINE = re.compile(r"^\s*([A-Za-zÀ-ÿ0-9][\wÀ-ÿ'’\- &]{0,40}?):\s*(.*)$")


def split_name_blocks(text: str) -> dict:
    blocks = {}
    matches = list(NAME_LINE.finditer(text))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        name = m.group(1).strip()
        if not name or name == "-":
            continue
        blocks[normalize_name(name)] = text[m.start() : end]
    return blocks


def find_section_for(name: str, text: str, max_len: int = 20000):
    target = normalize_name(name)
    if not target:
        return None
    for section in split_sections(text):
        if len(section) > max_len:
            continue
        if normalize_name(section[:80]).startswith(target):
            return section
    return None


def block_to_markdown(block: str, drop_name_line: bool = True) -> str:
    out = []
    for line in block.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if drop_name_line and NAME_LINE.match(line):
            continue
        m = LABEL_LINE.match(line)
        if m:
            label, value = m.group(1).strip(), m.group(2).strip()
            out.append(f"**{label}:** {value}".rstrip())
        else:
            out.append(stripped)
    return "\n".join(out)
