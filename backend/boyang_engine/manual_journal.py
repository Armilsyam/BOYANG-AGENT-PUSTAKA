"""
Parser upload jurnal manual (.pdf, .docx, .bib, .ris, .txt) untuk ekstraksi metadata,
abstrak, kutipan kalimat siap parafrase, dan validasi sitasi Boyang Agent Pustaka.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from docx import Document
from pypdf import PdfReader

from boyang_engine.openalex_api import (
    MAX_YEAR,
    MIN_YEAR,
    JournalArticle,
    extract_year,
    is_valid_year,
    normalize_doi,
)


@dataclass
class ParsedUploadedJournal:
    """Hasil ekstraksi metadata & kutipan dari file jurnal yang diunggah manual."""

    article: JournalArticle
    excerpts: list[str]
    file_format: str
    year_valid: bool
    warnings: list[str]


def _clean_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _split_authors(raw_authors: str) -> list[str]:
    """Pisahkan string daftar penulis dengan koma, titik koma, 'and', atau '&'."""
    cleaned = re.sub(r"\d+|\*|\u2020", "", raw_authors).strip()
    if not cleaned:
        return []
    if " and " in cleaned.lower():
        parts = re.split(r"\s+and\s+", cleaned, flags=re.IGNORECASE)
    elif ";" in cleaned:
        parts = cleaned.split(";")
    elif " & " in cleaned:
        parts = cleaned.split(" & ")
    else:
        # Pisahkan koma hanya jika tidak terlihat seperti format tunggal "Surname, I."
        comma_parts = [p.strip() for p in cleaned.split(",") if p.strip()]
        if len(comma_parts) == 2 and len(comma_parts[1].split()) <= 2 and "." in comma_parts[1]:
            parts = [cleaned]
        else:
            parts = comma_parts
    result = [_clean_whitespace(p).strip(" ,.;") for p in parts if _clean_whitespace(p)]
    return [a for a in result if 2 <= len(a) <= 80][:12]


def _extract_excerpts(text: str, max_items: int = 8) -> list[str]:
    """Ekstrak kalimat akademis utuh yang cocok untuk diparafrasekan dan disitasi."""
    normalized = re.sub(r"\r\n?", "\n", text)
    # Gabungkan line break tengah kalimat agar kalimat PDF terbaca utuh
    joined = re.sub(r"(?<![.!?:\n])\n(?=[a-z0-9(\[])", " ", normalized)
    joined = re.sub(r"\s+", " ", joined)
    raw_sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])", joined)

    excerpts: list[str] = []
    seen: set[str] = set()
    noise_prefixes = (
        "doi:", "http", "issn", "e-issn", "p-issn", "keywords", "kata kunci",
        "copyright", "received", "accepted", "published", "email:", "corresponding",
    )
    for sent in raw_sentences:
        clean = sent.strip()
        if len(clean) < 55 or len(clean) > 480:
            continue
        low = clean.lower()
        if any(low.startswith(prefix) for prefix in noise_prefixes):
            continue
        if sum(c.isalpha() for c in clean) < 35:
            continue
        key = low[:80]
        if key in seen:
            continue
        seen.add(key)
        excerpts.append(clean)
        if len(excerpts) >= max_items:
            break
    return excerpts


def _extract_metadata_from_raw_text(
    raw_text: str,
    fallback_title: str,
    meta_title: str = "",
    meta_author: str = "",
    meta_year: int | None = None,
) -> tuple[JournalArticle, list[str], list[str]]:
    """Ekstrak judul, penulis, tahun, jurnal, DOI, abstrak, dan kutipan dari teks mentah."""
    warnings: list[str] = []
    lines = [_clean_whitespace(ln) for ln in raw_text.splitlines() if _clean_whitespace(ln)]

    # 1. DOI
    doi = ""
    doi_match = re.search(
        r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)\b",
        raw_text,
    )
    if doi_match:
        doi = normalize_doi(doi_match.group(1).rstrip(".,;)"))

    # 2. Tahun (prioritaskan 2021-2026 di header teks, lalu tahun lain, lalu metadata)
    head_text = "\n".join(lines[:35])
    years_in_head = [int(y) for y in re.findall(r"\b(20\d{2}|19\d{2})\b", head_text)]
    recent_years = [y for y in years_in_head if MIN_YEAR <= y <= MAX_YEAR]
    if recent_years:
        year = recent_years[0]
    elif years_in_head:
        year = years_in_head[0]
    elif meta_year is not None:
        year = meta_year
    else:
        year = 2024
        warnings.append("Tahun terbit tidak terdeteksi otomatis; harap verifikasi kolom Tahun.")

    # 3. Judul
    title = meta_title.strip()
    if not title or title.lower().startswith(("microsoft word", "untitled", "document")):
        title_candidates = [
            ln
            for ln in lines[:12]
            if 15 <= len(ln) <= 220
            and not re.search(r"\b(vol\.?|no\.?|issn|doi:|abstract|abstrak|jurnal|journal)\b", ln.lower())
        ]
        title = title_candidates[0] if title_candidates else fallback_title

    # 4. Abstrak
    abstract = ""
    abs_match = re.search(
        r"(?:^|\n)\s*(?:ABSTRACT|ABSTRAK)\s*[:\-–]?\s*(.+?)(?=\n\s*(?:Keywords?|Kata\s+Kunci|INTRODUCTION|PENDAHULUAN|1\.|\Z))",
        raw_text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if abs_match:
        abstract = _clean_whitespace(abs_match.group(1))[:2500]

    # 5. Penulis
    authors: list[str] = []
    if meta_author.strip():
        authors = _split_authors(meta_author)
    if not authors:
        for ln in lines[1:12]:
            if ln == title:
                continue
            if re.search(r"\b(abstract|abstrak|universit|institut|fakultas|department)\b", ln.lower()):
                break
            if 4 <= len(ln) <= 160 and not re.search(r"\d{4}|issn|doi", ln.lower()):
                candidate_authors = _split_authors(ln)
                if candidate_authors:
                    authors = candidate_authors
                    break
    if not authors:
        warnings.append("Daftar penulis tidak terdeteksi otomatis; harap isi atau periksa sebelum sitasi.")

    # 6. Nama Jurnal / Volume / Issue / Pages
    journal = ""
    volume = ""
    issue = ""
    pages = ""
    for ln in lines[:20]:
        if re.search(r"\b(jurnal|journal|proceedings|prosiding|bulletin|buletin)\b", ln.lower()):
            journal = re.sub(r"\b(e-?issn|p-?issn|issn)\s*[:\-]?\s*[\d\-X]+", "", ln, flags=re.IGNORECASE).strip(" |,;:-")
            break
    if not journal:
        journal = "Jurnal Unggahan Manual"

    m_vol = re.search(r"\bVol\.?\s*(\d+)", head_text, flags=re.IGNORECASE)
    m_no = re.search(r"\bNo\.?\s*(\d+)", head_text, flags=re.IGNORECASE)
    m_pp = re.search(r"\b(?:pp\.?|hal\.?)\s*(\d+\s*[-–]\s*\d+)", head_text, flags=re.IGNORECASE)
    if m_vol:
        volume = m_vol.group(1)
    if m_no:
        issue = m_no.group(1)
    if m_pp:
        pages = m_pp.group(1).replace(" ", "")

    excerpts = _extract_excerpts(abstract + "\n" + raw_text if abstract else raw_text)
    if not abstract and excerpts:
        abstract = " ".join(excerpts[:2])

    article = JournalArticle(
        title=title,
        authors=authors,
        year=year,
        journal=journal,
        abstract=abstract,
        doi=doi,
        url=doi,
        source_channel="Upload Manual",
        volume=volume,
        issue=issue,
        pages=pages,
        language="id" if re.search(r"\b(penelitian|hasil|pembelajaran|yang|dan)\b", raw_text.lower()) else "en",
    )
    return article, excerpts, warnings


def parse_bibtex_entries(bib_text: str) -> list[JournalArticle]:
    """Parse satu atau banyak entri dari file BibTeX (.bib)."""
    entries: list[JournalArticle] = []
    blocks = re.split(r"(?=@\w+\s*\{)", bib_text.strip())
    for blk in blocks:
        blk = blk.strip()
        if not blk.startswith("@"):
            continue

        def _get_field(name: str) -> str:
            pat = rf"\b{name}\s*=\s*(?:\{{([^{{}}]*(?:\{{[^{{}}]*\}}[^{{}}]*)*)\}}|\"([^\"]*)\"|(\d+))"
            m = re.search(pat, blk, flags=re.IGNORECASE | re.DOTALL)
            if not m:
                return ""
            val = m.group(1) or m.group(2) or m.group(3) or ""
            val = val.replace("{", "").replace("}", "")
            return _clean_whitespace(val)

        title = _get_field("title")
        if not title:
            continue
        raw_authors = _get_field("author")
        authors = _split_authors(raw_authors) if raw_authors else []
        year = extract_year(_get_field("year")) or 2024
        journal = _get_field("journal") or _get_field("booktitle") or "Jurnal BibTeX"
        doi = normalize_doi(_get_field("doi"))
        url = _get_field("url") or doi
        entries.append(
            JournalArticle(
                title=title,
                authors=authors,
                year=year,
                journal=journal,
                abstract=_get_field("abstract"),
                doi=doi,
                url=url,
                source_channel="Upload BibTeX",
                volume=_get_field("volume"),
                issue=_get_field("number"),
                pages=_get_field("pages").replace("--", "-"),
            )
        )
    return entries


def parse_ris_entries(ris_text: str) -> list[JournalArticle]:
    """Parse satu atau banyak entri dari file RIS (.ris)."""
    entries: list[JournalArticle] = []
    records = re.split(r"\nER\s*-", ris_text)
    for rec in records:
        if not rec.strip():
            continue
        fields: dict[str, list[str]] = {}
        for line in rec.splitlines():
            m = re.match(r"^([A-Z0-9]{2})\s*-\s*(.+)$", line.strip())
            if m:
                tag, val = m.groups()
                fields.setdefault(tag, []).append(_clean_whitespace(val))

        title = (fields.get("TI") or fields.get("T1") or [""])[0]
        if not title:
            continue
        authors = fields.get("AU") or fields.get("A1") or []
        year_raw = (fields.get("PY") or fields.get("Y1") or [""])[0]
        year = extract_year(year_raw) or 2024
        journal = (fields.get("JO") or fields.get("JF") or fields.get("T2") or ["Jurnal RIS"])[0]
        doi = normalize_doi((fields.get("DO") or [""])[0])
        url = (fields.get("UR") or [doi])[0]
        sp = (fields.get("SP") or [""])[0]
        ep = (fields.get("EP") or [""])[0]
        pages = f"{sp}-{ep}" if sp and ep else (sp or ep)
        abstract = (fields.get("AB") or fields.get("N2") or [""])[0]
        entries.append(
            JournalArticle(
                title=title,
                authors=authors,
                year=year,
                journal=journal,
                abstract=abstract,
                doi=doi,
                url=url,
                source_channel="Upload RIS",
                volume=(fields.get("VL") or [""])[0],
                issue=(fields.get("IS") or [""])[0],
                pages=pages,
            )
        )
    return entries


def parse_uploaded_journal(filename: str, content: bytes) -> list[ParsedUploadedJournal]:
    """
    Parse file jurnal yang diunggah manual (.pdf, .docx, .bib, .ris, .txt) menjadi
    daftar ParsedUploadedJournal beserta kutipan kalimat siap parafrase.
    """
    suffix = Path(filename or "jurnal.txt").suffix.lower()
    stem = Path(filename or "Jurnal Unggahan").stem.replace("_", " ").replace("-", " ").strip()

    if suffix == ".pdf":
        reader = PdfReader(io.BytesIO(content))
        meta = reader.metadata or {}
        meta_title = str(meta.get("/Title") or "").strip()
        meta_author = str(meta.get("/Author") or "").strip()
        meta_year = extract_year(meta.get("/CreationDate"))
        pages_text = [page.extract_text() or "" for page in reader.pages[:6]]
        raw_text = "\n".join(pages_text)
        article, excerpts, warnings = _extract_metadata_from_raw_text(
            raw_text,
            fallback_title=stem or "Artikel PDF",
            meta_title=meta_title,
            meta_author=meta_author,
            meta_year=meta_year,
        )
        article.source_channel = "Upload PDF"
        if not is_valid_year(article.year):
            warnings.append(
                f"Tahun terdeteksi ({article.year}) berada di luar rentang ketat 2021–2026."
            )
        return [
            ParsedUploadedJournal(
                article=article,
                excerpts=excerpts,
                file_format="pdf",
                year_valid=is_valid_year(article.year),
                warnings=warnings,
            )
        ]

    if suffix == ".docx":
        doc = Document(io.BytesIO(content))
        props = doc.core_properties
        raw_text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        meta_year = props.created.year if props.created else None
        article, excerpts, warnings = _extract_metadata_from_raw_text(
            raw_text,
            fallback_title=stem or "Artikel Word",
            meta_title=props.title or "",
            meta_author=props.author or "",
            meta_year=meta_year,
        )
        article.source_channel = "Upload DOCX"
        if not is_valid_year(article.year):
            warnings.append(
                f"Tahun terdeteksi ({article.year}) berada di luar rentang ketat 2021–2026."
            )
        return [
            ParsedUploadedJournal(
                article=article,
                excerpts=excerpts,
                file_format="docx",
                year_valid=is_valid_year(article.year),
                warnings=warnings,
            )
        ]

    decoded = content.decode("utf-8", errors="replace")

    if suffix == ".bib":
        bib_articles = parse_bibtex_entries(decoded)
        results: list[ParsedUploadedJournal] = []
        for art in bib_articles:
            warns: list[str] = []
            if not is_valid_year(art.year):
                warns.append(f"Tahun {art.year} di luar rentang ketat 2021–2026.")
            excerpts = _extract_excerpts(art.abstract or art.title)
            results.append(
                ParsedUploadedJournal(
                    article=art,
                    excerpts=excerpts,
                    file_format="bib",
                    year_valid=is_valid_year(art.year),
                    warnings=warns,
                )
            )
        return results

    if suffix == ".ris":
        ris_articles = parse_ris_entries(decoded)
        results = []
        for art in ris_articles:
            warns = []
            if not is_valid_year(art.year):
                warns.append(f"Tahun {art.year} di luar rentang ketat 2021–2026.")
            excerpts = _extract_excerpts(art.abstract or art.title)
            results.append(
                ParsedUploadedJournal(
                    article=art,
                    excerpts=excerpts,
                    file_format="ris",
                    year_valid=is_valid_year(art.year),
                    warnings=warns,
                )
            )
        return results

    # Fallback .txt / .md
    article, excerpts, warnings = _extract_metadata_from_raw_text(
        decoded,
        fallback_title=stem or "Artikel Teks",
    )
    article.source_channel = "Upload Teks"
    if not is_valid_year(article.year):
        warnings.append(
            f"Tahun terdeteksi ({article.year}) berada di luar rentang ketat 2021–2026."
        )
    return [
        ParsedUploadedJournal(
            article=article,
            excerpts=excerpts,
            file_format=suffix.lstrip(".") or "txt",
            year_valid=is_valid_year(article.year),
            warnings=warnings,
        )
    ]
