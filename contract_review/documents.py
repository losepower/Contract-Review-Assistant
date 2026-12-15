"""Read actual PDFs. No CUAD labels or reference TXT are available to this module."""
import hashlib
import json
import re
from pathlib import Path

from pypdf import PdfReader


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def read_pdf(path: Path) -> dict:
    reader = PdfReader(path, strict=False)
    if reader.is_encrypted and reader.decrypt("") == 0:
        raise ValueError("Encrypted PDF requires a password")
    pages = []
    for i, page in enumerate(reader.pages):
        raw = page.extract_text() or ""
        sections = []
        for heading in re.finditer(r"(?m)^[ \t]*(\d+(?:\.\d+)*\.?)[ \t]+([A-Z][^\n]{1,65})[ \t]*$", raw):
            prefix = normalize(raw[:heading.start()])
            offset = len(prefix) + (1 if prefix else 0)
            sections.append({"start": offset, "label": normalize(heading.group(0))})
        pages.append({"page": i + 1, "text": normalize(raw), "sections": sections})
    if not pages or not any(p["text"] for p in pages):
        raise ValueError("No extractable text; OCR/manual processing required")
    return {"document_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "pages": pages}


def make_chunks(document: dict, contract_id: str, size: int = 1400, overlap: int = 250) -> list[dict]:
    if size <= 0 or overlap < 0 or overlap >= size:
        raise ValueError("Require 0 <= overlap < size")
    chunks = []
    for page in document["pages"]:
        text = page["text"]
        start = 0
        while start < len(text):
            end = min(start + size, len(text))
            if end < len(text):
                boundary = text.rfind(" ", start + size // 2, end)
                if boundary != -1:
                    end = boundary
            # Only report a common section when this chunk does not cross a heading.
            headings = page.get("sections", [])
            preceding = [s for s in headings if s["start"] <= start]
            crosses = any(start < s["start"] < end for s in headings)
            section = preceding[-1]["label"] if preceding and not crosses else None
            chunks.append({"chunk_id": f"{contract_id}:p{page['page']}:c{len(chunks)}",
                           "contract_id": contract_id, "page": page["page"], "section": section,
                           "start": start, "end": end, "text": text[start:end]})
            if end == len(text):
                break
            start = max(start + 1, end - overlap)
    return chunks


def save_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))
