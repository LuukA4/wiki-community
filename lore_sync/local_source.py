from pathlib import Path

from .config import SPREADSHEET_MIME

TEXT_EXT_MIME = {
    ".md": "application/vnd.google-apps.document",
    ".markdown": "application/vnd.google-apps.document",
    ".txt": "application/vnd.google-apps.document",
    ".csv": SPREADSHEET_MIME,
}
IMAGE_EXT_MIME = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".bmp": "image/bmp",
}
EXPORT_MIME = dict(TEXT_EXT_MIME)
IMAGE_MIME_PREFIX = "image/"


def is_image_mime(mime) -> bool:
    return bool(mime) and mime.startswith(IMAGE_MIME_PREFIX)


def is_text_mime(mime) -> bool:
    return mime in EXPORT_MIME.values()


def iter_local_files(sources_dir) -> list:
    root = Path(sources_dir)
    metas = []
    if not root.is_dir():
        return metas
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        ext = p.suffix.lower()
        if ext in TEXT_EXT_MIME:
            mime = TEXT_EXT_MIME[ext]
        elif ext in IMAGE_EXT_MIME:
            mime = IMAGE_EXT_MIME[ext]
        else:
            mime = "application/octet-stream"
        metas.append(
            {
                "id": str(p.relative_to(root)),
                "name": p.name,
                "path": str(p),
                "mimeType": mime,
                "modifiedTime": str(p.stat().st_mtime),
            }
        )
    return metas


def export_file_text(meta) -> str:
    with open(meta["path"], "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


def read_file_bytes(meta) -> bytes:
    with open(meta["path"], "rb") as fh:
        return fh.read()
