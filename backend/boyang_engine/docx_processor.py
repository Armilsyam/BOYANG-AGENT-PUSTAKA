"""
Modul pemroses dokumen Word (.docx) dengan penjagaan XML pada level paragraph.runs
serta penggabungan multi-dokumen menggunakan docxcompose.
"""

from __future__ import annotations

import io
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, BinaryIO, Sequence

from docx import Document
from docx.document import Document as DocxDocument
from docx.shared import Cm, Inches, Pt
from docx.text.paragraph import Paragraph
from docxcompose.composer import Composer


DocxSource = bytes | bytearray | BinaryIO | str | Path


@dataclass
class ParagraphInfo:
    """Ringkasan metadata tiap paragraf dalam dokumen Word."""

    index: int
    text: str
    style_name: str
    font_name: str
    font_size_pt: float | None
    is_heading: bool
    run_count: int


def load_docx(source: DocxSource) -> DocxDocument:
    """Muat dokumen .docx dari bytes, stream, UploadedFile, atau path file."""
    if isinstance(source, (str, Path)):
        return Document(str(source))
    if isinstance(source, (bytes, bytearray)):
        return Document(io.BytesIO(source))
    if hasattr(source, "getvalue"):
        return Document(io.BytesIO(source.getvalue()))
    if hasattr(source, "read"):
        raw = source.read()
        if hasattr(source, "seek"):
            source.seek(0)
        return Document(io.BytesIO(raw))
    raise TypeError(f"Tipe sumber dokumen tidak didukung: {type(source)!r}")


def document_to_bytes(doc: DocxDocument) -> bytes:
    """Ekspor objek Document ke byte stream .docx siap unduh."""
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()


def create_docx_from_text(
    text: str,
    title: str | None = None,
    font_name: str = "Times New Roman",
    font_size_pt: int = 12,
) -> DocxDocument:
    """
    Buat dokumen .docx berformat akademik standar dari input teks manual.
    """
    doc = Document()
    for section in doc.sections:
        section.top_margin = Cm(2.54)
        section.bottom_margin = Cm(2.54)
        section.left_margin = Cm(3.0)
        section.right_margin = Cm(2.54)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = font_name
    normal_style.font.size = Pt(font_size_pt)

    if title and title.strip():
        heading = doc.add_heading(title.strip(), level=1)
        for run in heading.runs:
            run.font.name = font_name

    blocks = [blk.strip() for blk in re.split(r"\n\s*\n", text.strip()) if blk.strip()]
    if not blocks and text.strip():
        blocks = [text.strip()]

    for block in blocks:
        clean_block = re.sub(r"\s*\n\s*", " ", block).strip()
        para = doc.add_paragraph()
        para.paragraph_format.line_spacing = 1.5
        para.paragraph_format.space_after = Pt(6)
        run = para.add_run(clean_block)
        run.font.name = font_name
        run.font.size = Pt(font_size_pt)

    return doc


def merge_docx_documents(
    sources: Sequence[DocxSource],
    add_page_breaks: bool = True,
) -> DocxDocument:
    """
    Gabungkan banyak file .docx dengan menjaga XML, gaya, dan margin dokumen induk.
    """
    if not sources:
        raise ValueError("Minimal satu dokumen .docx diperlukan untuk penggabungan.")

    master = load_docx(sources[0])
    if len(sources) == 1:
        return master

    composer = Composer(master)
    for src in sources[1:]:
        sub_doc = load_docx(src)
        if add_page_breaks:
            master.add_page_break()
        composer.append(sub_doc)
    return master


def _detect_paragraph_font(paragraph: Paragraph) -> tuple[str, float | None]:
    """Ambil nama font dan ukuran font (pt) dari run dominan pada paragraf."""
    runs = list(paragraph.runs)
    non_empty = [r for r in runs if r.text.strip()]
    target_run = (
        max(non_empty, key=lambda r: len(r.text))
        if non_empty
        else (runs[0] if runs else None)
    )
    font_name = ""
    font_size_pt: float | None = None
    if target_run is not None:
        if target_run.font.name:
            font_name = target_run.font.name
        if target_run.font.size is not None:
            font_size_pt = round(float(target_run.font.size.pt), 1)
    if not font_name and paragraph.style is not None and paragraph.style.font.name:
        font_name = paragraph.style.font.name
    if (
        font_size_pt is None
        and paragraph.style is not None
        and paragraph.style.font.size is not None
    ):
        font_size_pt = round(float(paragraph.style.font.size.pt), 1)
    return font_name, font_size_pt


def extract_paragraphs(
    doc: DocxDocument,
    min_chars: int = 1,
    skip_headings: bool = False,
) -> list[ParagraphInfo]:
    """Ekstrak daftar paragraf beserta informasi gaya dan fontnya."""
    items: list[ParagraphInfo] = []
    for idx, para in enumerate(doc.paragraphs):
        raw_text = para.text.strip()
        if len(raw_text) < min_chars:
            continue
        style_name = para.style.name if para.style is not None else "Normal"
        is_heading = style_name.lower().startswith("heading") or style_name.lower() in {
            "title",
            "subtitle",
        }
        if skip_headings and is_heading:
            continue
        font_name, font_size_pt = _detect_paragraph_font(para)
        items.append(
            ParagraphInfo(
                index=idx,
                text=raw_text,
                style_name=style_name,
                font_name=font_name,
                font_size_pt=font_size_pt,
                is_heading=is_heading,
                run_count=len(para.runs),
            )
        )
    return items


def replace_paragraph_text_preserving_runs(
    paragraph: Paragraph, new_text: str
) -> None:
    """
    Ganti teks paragraf melalui level paragraph.runs (tanpa menghapus node XML
    <w:rPr> atau <w:pPr>) sehingga font, ukuran, warna, dan gaya tetap terjaga.
    """
    runs = list(paragraph.runs)
    if not runs:
        paragraph.add_run(new_text)
        return

    non_empty_runs = [r for r in runs if r.text.strip()]
    anchor_run = (
        max(non_empty_runs, key=lambda r: len(r.text))
        if non_empty_runs
        else runs[0]
    )

    for run in runs:
        if run._r is anchor_run._r:
            run.text = new_text
        else:
            run.text = ""


def insert_in_text_citation(paragraph: Paragraph, citation_text: str) -> bool:
    """
    Sisipkan sitasi in-text tepat sebelum tanda baca akhir kalimat pada level run.
    Mengembalikan True jika disisipkan, False jika sitasi sudah ada atau paragraf kosong.
    """
    clean_cit = citation_text.strip()
    if not clean_cit:
        return False

    full_text = paragraph.text
    if not full_text.strip():
        return False
    if clean_cit in full_text:
        return False

    runs = list(paragraph.runs)
    if not runs:
        paragraph.add_run(full_text)
        runs = list(paragraph.runs)

    non_empty = [r for r in runs if r.text.strip()]
    if not non_empty:
        runs[0].text = f"{clean_cit}"
        return True

    last_run = non_empty[-1]
    original = last_run.text
    match = re.match(r"^(.*?)([.!?]+)(\s*)$", original, flags=re.DOTALL)
    if match:
        body, punct, trailing_ws = match.groups()
        spacer = "" if (not body or body.endswith(" ")) else " "
        last_run.text = f"{body}{spacer}{clean_cit}{punct}{trailing_ws}"
    else:
        rstrip_text = original.rstrip()
        trailing_ws = original[len(rstrip_text) :]
        last_run.text = f"{rstrip_text} {clean_cit}{trailing_ws}"
    return True


def _infer_document_body_font(doc: DocxDocument) -> tuple[str, float]:
    """Deteksi font dan ukuran huruf yang paling dominan di seluruh paragraf isi."""
    font_counter: Counter[str] = Counter()
    size_counter: Counter[float] = Counter()
    for para in doc.paragraphs:
        if not para.text.strip():
            continue
        style_name = (para.style.name if para.style else "").lower()
        if style_name.startswith("heading"):
            continue
        font_name, font_size = _detect_paragraph_font(para)
        if font_name:
            font_counter[font_name] += len(para.text)
        if font_size is not None:
            size_counter[font_size] += len(para.text)

    dominant_font = font_counter.most_common(1)[0][0] if font_counter else "Times New Roman"
    dominant_size = size_counter.most_common(1)[0][0] if size_counter else 12.0
    return dominant_font, dominant_size


def _find_bibliography_heading_index(doc: DocxDocument) -> int | None:
    """Cari indeks paragraf judul Daftar Pustaka / References jika sudah ada."""
    targets = {"daftar pustaka", "references", "daftar referensi", "bibliography"}
    for idx, para in enumerate(doc.paragraphs):
        normalized = re.sub(r"[:\s]+", " ", para.text.strip().lower())
        if normalized in targets:
            return idx
    return None


def append_bibliography_section(
    doc: DocxDocument,
    entries: Sequence[str],
    heading_text: str = "Daftar Pustaka",
    style: str = "APA",
    replace_existing: bool = True,
    add_page_break: bool = True,
) -> int:
    """
    Susun bagian Daftar Pustaka di halaman akhir dokumen dengan menjaga font
    dan gaya dokumen induk serta indentasi gantung (hanging indent).
    """
    clean_entries = [e.strip() for e in entries if e and e.strip()]
    if not clean_entries:
        return 0

    body_font, body_size = _infer_document_body_font(doc)
    existing_idx = _find_bibliography_heading_index(doc)

    if existing_idx is not None and replace_existing:
        # Hapus paragraf lama di bawah judul Daftar Pustaka yang sudah ada
        to_remove = doc.paragraphs[existing_idx:]
        for para in to_remove:
            element = para._element
            parent = element.getparent()
            if parent is not None:
                parent.remove(element)

    if add_page_break and doc.paragraphs:
        doc.add_page_break()

    heading = doc.add_heading(heading_text, level=1)
    for run in heading.runs:
        run.font.name = body_font

    indent_inches = 0.5 if style.strip().upper() != "IEEE" else 0.35
    for entry in clean_entries:
        para = doc.add_paragraph()
        para.paragraph_format.left_indent = Inches(indent_inches)
        para.paragraph_format.first_line_indent = Inches(-indent_inches)
        para.paragraph_format.space_after = Pt(6)
        para.paragraph_format.line_spacing = 1.15
        run = para.add_run(entry)
        run.font.name = body_font
        run.font.size = Pt(body_size)

    return len(clean_entries)


def append_body_paragraph_preserving_style(
    doc: DocxDocument,
    text: str,
    insert_before_bibliography: bool = True,
) -> int:
    """
    Tambahkan paragraf baru dengan menjaga font dan ukuran dominan dokumen asli.
    Jika bagian Daftar Pustaka sudah ada dan insert_before_bibliography=True,
    paragraf disisipkan tepat sebelum judul Daftar Pustaka.
    """
    clean_text = re.sub(r"\s+", " ", text).strip()
    if not clean_text:
        raise ValueError("Teks paragraf baru tidak boleh kosong.")

    body_font, body_size = _infer_document_body_font(doc)
    bib_idx = _find_bibliography_heading_index(doc) if insert_before_bibliography else None

    if bib_idx is not None and 0 <= bib_idx < len(doc.paragraphs):
        anchor_para = doc.paragraphs[bib_idx]
        new_para = anchor_para.insert_paragraph_before()
    else:
        new_para = doc.add_paragraph()

    new_para.paragraph_format.line_spacing = 1.5
    new_para.paragraph_format.space_after = Pt(6)
    run = new_para.add_run(clean_text)
    run.font.name = body_font
    run.font.size = Pt(body_size)

    for idx, p in enumerate(doc.paragraphs):
        if p._p is new_para._p:
            return idx
    return len(doc.paragraphs) - 1

