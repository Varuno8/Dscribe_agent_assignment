"""DocumentLoader: turn a patient's source files into EvidenceUnits with provenance.

Primary path: markdown sectioned by `## PAGE X - Y: TITLE` headers (the format we were
given) — page provenance comes free from the headers. Secondary path: PDF -> text via
pymupdf, so the "PDF ingestion" requirement is genuinely satisfiable for raw inputs.
"""
from __future__ import annotations

import re
from pathlib import Path

from ingest.evidence import EvidenceIndex, EvidenceUnit

_HEADER_RE = re.compile(r"^#{1,3}\s+(.*?)\s*$")
_PAGE_RE = re.compile(r"^(?:PAGE\s+)?([\d]+(?:\s*-\s*[\d]+)?)\s*[:\-]\s*(.+)$", re.IGNORECASE)


def _parse_markdown(path: Path) -> list[EvidenceUnit]:
    doc = path.name
    units: list[EvidenceUnit] = []
    cur_title: str | None = None
    cur_pages: str | None = None
    buf: list[str] = []

    def flush():
        if cur_title is not None and "".join(buf).strip():
            units.append(EvidenceUnit(doc=doc, section_title=cur_title,
                                      page_range=cur_pages, text="\n".join(buf).strip()))

    for line in path.read_text(encoding="utf-8").splitlines():
        m = _HEADER_RE.match(line)
        if m and line.startswith("## "):  # section boundary (## level)
            flush()
            buf = []
            head = m.group(1).strip()
            pm = _PAGE_RE.match(head)
            if pm:
                cur_pages = re.sub(r"\s+", "", pm.group(1))
                cur_title = pm.group(2).strip()
            else:
                cur_pages, cur_title = None, head
        elif line.startswith("# "):
            continue  # document title line — skip
        else:
            buf.append(line)
    flush()

    if not units:  # no headers — treat whole file as one unit
        units.append(EvidenceUnit(doc=doc, section_title=path.stem, page_range=None,
                                   text=path.read_text(encoding="utf-8").strip()))
    return units


def _parse_pdf(path: Path) -> list[EvidenceUnit]:
    try:
        import fitz  # pymupdf
    except Exception:
        print(f"[loader] pymupdf not installed — skipping PDF {path.name}")
        return []
    units: list[EvidenceUnit] = []
    doc = fitz.open(str(path))
    for i, page in enumerate(doc, start=1):
        text = page.get_text().strip()
        if text:
            units.append(EvidenceUnit(doc=path.name, section_title=f"PDF page {i}",
                                      page_range=str(i), text=text))
    doc.close()
    return units


def load(patient_dir: Path, fallback_file: Path | None = None) -> EvidenceIndex:
    """Load all .md and .pdf files under patient_dir into an EvidenceIndex."""
    units: list[EvidenceUnit] = []
    files: list[Path] = []
    if patient_dir.exists():
        files = sorted([p for p in patient_dir.iterdir()
                        if p.suffix.lower() in (".md", ".markdown", ".pdf")])
    if not files and fallback_file and fallback_file.exists():
        files = [fallback_file]

    for f in files:
        if f.suffix.lower() in (".md", ".markdown"):
            units.extend(_parse_markdown(f))
        elif f.suffix.lower() == ".pdf":
            units.extend(_parse_pdf(f))
    return EvidenceIndex(units=units)
