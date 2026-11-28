"""
Backend FastAPI untuk Boyang Agent Pustaka pada Vercel Services (Fluid Compute Python).
"""

from __future__ import annotations

import base64
import binascii
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from boyang_engine.docx_processor import (
    _infer_document_body_font,
    append_bibliography_section,
    append_body_paragraph_preserving_style,
    create_docx_from_text,
    document_to_bytes,
    extract_paragraphs,
    insert_in_text_citation,
    load_docx,
    merge_docx_documents,
    replace_paragraph_text_preserving_runs,
)
from boyang_engine.humanizer import compute_similarity_metrics, humanize_paragraph
from boyang_engine.manual_journal import parse_uploaded_journal
from boyang_engine.openalex_api import (
    DEFAULT_INDONESIAN_OAI_ENDPOINTS,
    MAX_YEAR,
    MIN_YEAR,
    JournalArticle,
    clamp_year_range,
    inspect_oai_identify,
    search_journals,
)
from boyang_engine.verifier import (
    build_bibliography,
    format_in_text_citation,
    verify_articles_against_claim,
    verify_single_article,
)

MAX_DOC_BYTES = 3_200_000  # Menjaga margin aman di bawah batas payload 4.5 MB Vercel Function

app = FastAPI(
    title="Boyang Agent Pustaka API",
    version="1.0.0",
    description="API Pemrosesan Word XML, Humanisasi Anti-Plagiat, dan Sitasi Jurnal 2021-2026.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _decode_doc(doc_base64: str):
    try:
        raw = base64.b64decode(doc_base64)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Base64 dokumen tidak valid: {exc}") from exc
    if len(raw) > MAX_DOC_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Ukuran dokumen melampaui batas pemrosesan cepat (3.2 MB).",
        )
    try:
        return load_docx(raw)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Gagal membaca dokumen .docx: {exc}") from exc


def _serialize_doc_response(doc, filename: str) -> dict[str, Any]:
    raw_bytes = document_to_bytes(doc)
    paragraphs = [asdict(p) for p in extract_paragraphs(doc, min_chars=1, skip_headings=False)]
    dom_font, dom_size = _infer_document_body_font(doc)
    return {
        "filename": filename,
        "doc_base64": base64.b64encode(raw_bytes).decode("ascii"),
        "size_bytes": len(raw_bytes),
        "dominant_font": dom_font,
        "dominant_size_pt": dom_size,
        "paragraphs": paragraphs,
    }


class ManualTextRequest(BaseModel):
    title: str = "Naskah Kajian Ilmiah"
    text: str
    font_name: str = "Times New Roman"
    font_size_pt: int = Field(default=12, ge=9, le=18)
    filename: str = "naskah_boyang_pustaka.docx"


class HumanizeRequest(BaseModel):
    text: str
    intensity: str = "sedang"
    language: str | None = None


class MetricsRequest(BaseModel):
    original_text: str
    rewritten_text: str


class JournalSearchRequest(BaseModel):
    query: str = ""
    claim_text: str = ""
    channel: str = "both"
    limit: int = Field(default=8, ge=1, le=25)
    year_from: int = MIN_YEAR
    year_to: int = MAX_YEAR
    min_relevance: float = Field(default=0.15, ge=0.0, le=1.0)
    oai_endpoints: list[str] | None = None
    email: str | None = None


class OaiIdentifyRequest(BaseModel):
    base_url: str


class ParagraphUpdateItem(BaseModel):
    index: int
    text: str


class CitationInsertItem(BaseModel):
    paragraph_index: int
    article: dict[str, Any]


class NewParagraphItem(BaseModel):
    text: str
    article: dict[str, Any] | None = None


class ManualVerifyRequest(BaseModel):
    article: dict[str, Any]
    claim_text: str = ""
    min_relevance: float = Field(default=0.15, ge=0.0, le=1.0)
    year_from: int = MIN_YEAR
    year_to: int = MAX_YEAR


class ApplyExportRequest(BaseModel):
    doc_base64: str
    paragraph_updates: list[ParagraphUpdateItem] = Field(default_factory=list)
    citations: list[CitationInsertItem] = Field(default_factory=list)
    new_paragraphs: list[NewParagraphItem] = Field(default_factory=list)
    cited_articles: list[dict[str, Any]] = Field(default_factory=list)
    style: str = "APA"
    append_bibliography: bool = True
    filename: str = "boyang_agent_pustaka_hasil.docx"


@app.get("/api/py/health")
def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "boyang-agent-pustaka-backend",
        "year_range": [MIN_YEAR, MAX_YEAR],
        "oai_presets": DEFAULT_INDONESIAN_OAI_ENDPOINTS,
    }


@app.post("/api/py/docx/merge")
async def merge_docx_endpoint(
    files: list[UploadFile] = File(...),
    add_page_breaks: bool = Form(default=True),
) -> dict[str, Any]:
    if not files:
        raise HTTPException(status_code=400, detail="Minimal satu file .docx diperlukan.")

    raw_docs: list[bytes] = []
    total_size = 0
    for item in files:
        content = await item.read()
        total_size += len(content)
        if total_size > MAX_DOC_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Total ukuran file .docx melebihi batas 3.2 MB untuk fungsi serverless.",
            )
        raw_docs.append(content)

    try:
        merged = merge_docx_documents(raw_docs, add_page_breaks=add_page_breaks)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Gagal menggabungkan file .docx: {exc}") from exc

    first_name = files[0].filename or "naskah.docx"
    stem = Path(first_name).stem or "naskah"
    return _serialize_doc_response(merged, f"{stem}_terproses.docx")


@app.post("/api/py/docx/from-text")
def create_docx_endpoint(payload: ManualTextRequest) -> dict[str, Any]:
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="Teks naskah tidak boleh kosong.")
    doc = create_docx_from_text(
        text=payload.text,
        title=payload.title,
        font_name=payload.font_name,
        font_size_pt=payload.font_size_pt,
    )
    return _serialize_doc_response(doc, payload.filename)


@app.post("/api/py/humanize/offline")
def humanize_offline_endpoint(payload: HumanizeRequest) -> dict[str, Any]:
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="Teks paragraf kosong.")
    res = humanize_paragraph(
        payload.text,
        intensity=payload.intensity,
        language=payload.language,
        llm_provider="offline",
    )
    return asdict(res)


@app.post("/api/py/humanize/metrics")
def humanize_metrics_endpoint(payload: MetricsRequest) -> dict[str, Any]:
    return compute_similarity_metrics(payload.original_text, payload.rewritten_text)


@app.post("/api/py/journals/search")
def journals_search_endpoint(payload: JournalSearchRequest) -> dict[str, Any]:
    claim = payload.claim_text.strip() or payload.query.strip()
    effective_query = payload.query.strip() or " ".join(claim.split()[:10])
    if not effective_query:
        raise HTTPException(status_code=400, detail="Kata kunci atau klaim paragraf diperlukan.")

    low_year, high_year = clamp_year_range(payload.year_from, payload.year_to)
    raw = search_journals(
        query=effective_query,
        channel=payload.channel,
        limit=payload.limit,
        year_from=low_year,
        year_to=high_year,
        oai_endpoints=payload.oai_endpoints,
        email=payload.email,
    )
    candidates = [JournalArticle.from_dict(item) for item in raw["articles"]]
    verified = verify_articles_against_claim(
        claim_text=claim,
        articles=candidates,
        min_score=payload.min_relevance,
        year_from=low_year,
        year_to=high_year,
    )
    return {
        "query": effective_query,
        "year_range": [low_year, high_year],
        "count": len(verified),
        "warnings": raw.get("warnings", []),
        "results": [
            {
                "article": vr.article.to_dict(),
                "relevance_score": vr.relevance_score,
                "matched_terms": vr.matched_terms,
                "year_valid": vr.year_valid,
                "is_relevant": vr.is_relevant,
                "reason": vr.reason,
                "in_text_apa": format_in_text_citation(vr.article, style="APA"),
            }
            for vr in verified
        ],
    }


@app.post("/api/py/oai/identify")
def oai_identify_endpoint(payload: OaiIdentifyRequest) -> dict[str, str]:
    if not payload.base_url.strip():
        raise HTTPException(status_code=400, detail="URL OAI-PMH tidak boleh kosong.")
    try:
        return inspect_oai_identify(payload.base_url.strip())
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Gagal menghubungi endpoint OAI-PMH: {exc}") from exc


@app.post("/api/py/journals/upload")
async def upload_manual_journals_endpoint(
    files: list[UploadFile] = File(...),
    claim_text: str = Form(default=""),
    min_relevance: float = Form(default=0.15),
    year_from: int = Form(default=MIN_YEAR),
    year_to: int = Form(default=MAX_YEAR),
) -> dict[str, Any]:
    if not files:
        raise HTTPException(status_code=400, detail="Minimal satu file jurnal diperlukan.")

    low_year, high_year = clamp_year_range(year_from, year_to)
    parsed_items: list[dict[str, Any]] = []
    total_size = 0

    for item in files:
        content = await item.read()
        total_size += len(content)
        if total_size > MAX_DOC_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Total ukuran file jurnal melebihi batas 3.2 MB untuk pemrosesan serverless.",
            )
        try:
            entries = parse_uploaded_journal(item.filename or "jurnal.txt", content)
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail=f"Gagal membaca file jurnal '{item.filename}': {exc}",
            ) from exc

        for parsed in entries:
            target_claim = claim_text.strip() or parsed.article.title
            ver = verify_single_article(
                claim_text=target_claim,
                article=parsed.article,
                min_score=min_relevance,
                year_from=low_year,
                year_to=high_year,
            )
            parsed_items.append(
                {
                    "article": parsed.article.to_dict(),
                    "excerpts": parsed.excerpts,
                    "file_format": parsed.file_format,
                    "warnings": parsed.warnings,
                    "relevance_score": ver.relevance_score,
                    "matched_terms": ver.matched_terms,
                    "year_valid": ver.year_valid,
                    "is_relevant": ver.is_relevant,
                    "reason": ver.reason,
                    "in_text_apa": format_in_text_citation(parsed.article, style="APA"),
                    "source_filename": item.filename or "jurnal",
                }
            )

    return {"count": len(parsed_items), "items": parsed_items}


@app.post("/api/py/journals/verify-manual")
def verify_manual_journal_endpoint(payload: ManualVerifyRequest) -> dict[str, Any]:
    low_year, high_year = clamp_year_range(payload.year_from, payload.year_to)
    art = JournalArticle.from_dict(payload.article)
    target_claim = payload.claim_text.strip() or art.title
    ver = verify_single_article(
        claim_text=target_claim,
        article=art,
        min_score=payload.min_relevance,
        year_from=low_year,
        year_to=high_year,
    )
    return {
        "article": ver.article.to_dict(),
        "relevance_score": ver.relevance_score,
        "matched_terms": ver.matched_terms,
        "year_valid": ver.year_valid,
        "is_relevant": ver.is_relevant,
        "reason": ver.reason,
        "in_text_apa": format_in_text_citation(ver.article, style="APA"),
    }


@app.post("/api/py/docx/apply-export")
def apply_export_endpoint(payload: ApplyExportRequest) -> dict[str, Any]:
    doc = _decode_doc(payload.doc_base64)
    style = payload.style.strip().upper()

    for upd in payload.paragraph_updates:
        if 0 <= upd.index < len(doc.paragraphs):
            replace_paragraph_text_preserving_runs(doc.paragraphs[upd.index], upd.text.strip())

    # Kelola daftar sitasi unik untuk penomoran IEEE yang konsisten
    unique_articles: list[JournalArticle] = []
    key_to_idx: dict[str, int] = {}

    def _register_article(art_dict: dict[str, Any]) -> tuple[JournalArticle, int]:
        art = JournalArticle.from_dict(art_dict)
        key = (art.doi or art.title).strip().lower()
        if key in key_to_idx:
            return art, key_to_idx[key]
        unique_articles.append(art)
        idx = len(unique_articles)
        key_to_idx[key] = idx
        return art, idx

    for item in payload.cited_articles:
        _register_article(item)

    for cit in payload.citations:
        if 0 <= cit.paragraph_index < len(doc.paragraphs):
            art, ref_idx = _register_article(cit.article)
            cit_text = format_in_text_citation(art, style=style, index=ref_idx)
            insert_in_text_citation(doc.paragraphs[cit.paragraph_index], cit_text)

    for new_p in payload.new_paragraphs:
        if not new_p.text.strip():
            continue
        new_idx = append_body_paragraph_preserving_style(
            doc, new_p.text.strip(), insert_before_bibliography=True
        )
        if new_p.article is not None:
            art, ref_idx = _register_article(new_p.article)
            cit_text = format_in_text_citation(art, style=style, index=ref_idx)
            insert_in_text_citation(doc.paragraphs[new_idx], cit_text)

    bib_entries: list[str] = []
    if unique_articles:
        bib_entries = build_bibliography(unique_articles, style=style)
        if payload.append_bibliography:
            append_bibliography_section(
                doc,
                bib_entries,
                heading_text="Daftar Pustaka",
                style=style,
                replace_existing=True,
                add_page_break=True,
            )

    result = _serialize_doc_response(doc, payload.filename)
    result["bibliography_entries"] = bib_entries
    result["cited_articles"] = [art.to_dict() for art in unique_articles]
    return result


@app.post("/api/py/docx/download")
def download_docx_endpoint(payload: ApplyExportRequest) -> Response:
    processed = apply_export_endpoint(payload)
    raw = base64.b64decode(processed["doc_base64"])
    safe_name = Path(payload.filename).name or "boyang_agent_pustaka_hasil.docx"
    return Response(
        content=raw,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )
