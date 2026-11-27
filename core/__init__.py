"""Boyang Agent Pustaka core package."""

from core.docx_processor import (
    ParagraphInfo,
    append_bibliography_section,
    create_docx_from_text,
    document_to_bytes,
    extract_paragraphs,
    insert_in_text_citation,
    load_docx,
    merge_docx_documents,
    replace_paragraph_text_preserving_runs,
)
from core.humanizer import (
    HumanizeResult,
    compute_similarity_metrics,
    detect_language,
    humanize_paragraph,
)
from core.verifier import (
    VerificationResult,
    build_bibliography,
    format_bibliography_entry,
    format_in_text_citation,
    verify_articles_against_claim,
    verify_single_article,
)

__all__ = [
    "HumanizeResult",
    "ParagraphInfo",
    "VerificationResult",
    "append_bibliography_section",
    "build_bibliography",
    "compute_similarity_metrics",
    "create_docx_from_text",
    "detect_language",
    "document_to_bytes",
    "extract_paragraphs",
    "format_bibliography_entry",
    "format_in_text_citation",
    "humanize_paragraph",
    "insert_in_text_citation",
    "load_docx",
    "merge_docx_documents",
    "replace_paragraph_text_preserving_runs",
    "verify_articles_against_claim",
    "verify_single_article",
]
