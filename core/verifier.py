"""
Modul verifikasi relevansi abstrak jurnal (2021-2026) dan format sitasi ilmiah (APA 7th & IEEE).
"""

from __future__ import annotations

import importlib.util
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

# Muat JournalArticle & validator tahun dari skrip skill agar menjadi single source of truth.
_SCRIPT_PATH = (
    Path(__file__).resolve().parent.parent
    / ".agents"
    / "skills"
    / "boyang-pustaka"
    / "scripts"
    / "openalex_api.py"
)


def _load_openalex_module():
    spec = importlib.util.spec_from_file_location("boyang_openalex_api", _SCRIPT_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"Tidak dapat memuat { _SCRIPT_PATH }")
    module = importlib.util.module_from_spec(spec)
    import sys

    sys.modules.setdefault("boyang_openalex_api", module)
    spec.loader.exec_module(module)
    return module


_openalex_mod = _load_openalex_module()
JournalArticle = _openalex_mod.JournalArticle
MIN_YEAR = _openalex_mod.MIN_YEAR
MAX_YEAR = _openalex_mod.MAX_YEAR
is_valid_year = _openalex_mod.is_valid_year

STOPWORDS = {
    # Bahasa Indonesia
    "yang", "dan", "di", "ke", "dari", "pada", "dalam", "untuk", "dengan",
    "adalah", "ini", "itu", "oleh", "sebagai", "bahwa", "atau", "juga",
    "tersebut", "dapat", "akan", "telah", "serta", "secara", "lebih",
    "antara", "melalui", "terhadap", "karena", "namun", "sehingga", "hal",
    "penelitian", "studi", "kajian", "hasil", "metode", "berdasarkan",
    "menggunakan", "menunjukkan", "salah", "satu", "bagi", "agar", "saat",
    "sudah", "belum", "tidak", "bukan", "sangat", "cukup", "maupun",
    # English
    "the", "and", "for", "with", "that", "this", "from", "into", "their",
    "have", "has", "been", "were", "was", "are", "is", "can", "could",
    "also", "such", "more", "most", "using", "based", "study", "research",
    "results", "show", "shows", "showed", "between", "through", "about",
    "these", "those", "which", "while", "where", "when", "than", "over",
}


@dataclass
class VerificationResult:
    """Hasil pemeriksaan kecocokan klaim paragraf dengan abstrak artikel jurnal."""

    article: JournalArticle
    relevance_score: float
    matched_terms: list[str]
    year_valid: bool
    is_relevant: bool
    reason: str


def _tokenize(text: str) -> list[str]:
    """Tokenisasi kata bermakna dengan pembuangan stopword ID/EN."""
    words = re.findall(r"[a-zA-Z0-9\u00C0-\u024F]{3,}", text.lower())
    return [w for w in words if w not in STOPWORDS]


def _cosine_similarity(tokens_a: Sequence[str], tokens_b: Sequence[str]) -> float:
    """Hitung cosine similarity berbobot sublinear TF antar dua daftar token."""
    if not tokens_a or not tokens_b:
        return 0.0
    counts_a = Counter(tokens_a)
    counts_b = Counter(tokens_b)
    vocab = set(counts_a) & set(counts_b)
    if not vocab:
        return 0.0

    def _weight(freq: int) -> float:
        return 1.0 + math.log(freq)

    dot = sum(_weight(counts_a[t]) * _weight(counts_b[t]) for t in vocab)
    norm_a = math.sqrt(sum(_weight(c) ** 2 for c in counts_a.values()))
    norm_b = math.sqrt(sum(_weight(c) ** 2 for c in counts_b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def compute_claim_abstract_relevance(
    claim_text: str, article: JournalArticle
) -> tuple[float, list[str]]:
    """
    Hitung skor relevansi [0.0, 1.0] antara klaim paragraf dengan judul+abstrak artikel.
    """
    claim_tokens = _tokenize(claim_text)
    if not claim_tokens:
        return 0.0, []

    title_tokens = _tokenize(article.title)
    abstract_tokens = _tokenize(article.abstract)
    combined_tokens = title_tokens * 2 + abstract_tokens
    if not combined_tokens:
        return 0.0, []

    cosine = _cosine_similarity(claim_tokens, combined_tokens)

    unique_claim = set(claim_tokens)
    unique_target = set(combined_tokens)
    matched = sorted(unique_claim & unique_target)
    coverage = len(matched) / len(unique_claim)

    # Bonus jika ada kecocokan frasa 2 kata (bigram).
    claim_bigrams = {
        f"{claim_tokens[i]} {claim_tokens[i + 1]}"
        for i in range(len(claim_tokens) - 1)
    }
    target_bigrams = {
        f"{combined_tokens[i]} {combined_tokens[i + 1]}"
        for i in range(len(combined_tokens) - 1)
    }
    bigram_bonus = 0.0
    if claim_bigrams and target_bigrams:
        bigram_hits = len(claim_bigrams & target_bigrams)
        bigram_bonus = min(0.15, (bigram_hits / len(claim_bigrams)) * 0.30)

    score = min(1.0, 0.50 * cosine + 0.35 * coverage + bigram_bonus)
    return round(score, 4), matched


def verify_single_article(
    claim_text: str,
    article: JournalArticle,
    min_score: float = 0.15,
    year_from: int = MIN_YEAR,
    year_to: int = MAX_YEAR,
) -> VerificationResult:
    """Validasi tahun terbit (2021-2026) dan relevansi substansi abstrak terhadap klaim."""
    year_ok = is_valid_year(article.year, year_from=year_from, year_to=year_to)
    score, matched = compute_claim_abstract_relevance(claim_text, article)

    if not year_ok:
        return VerificationResult(
            article=article,
            relevance_score=score,
            matched_terms=matched,
            year_valid=False,
            is_relevant=False,
            reason=f"Ditolak: tahun {article.year} di luar rentang {MIN_YEAR}-{MAX_YEAR}.",
        )

    if not article.title.strip():
        return VerificationResult(
            article=article,
            relevance_score=score,
            matched_terms=matched,
            year_valid=True,
            is_relevant=False,
            reason="Ditolak: judul artikel kosong.",
        )

    if not article.abstract.strip():
        # Jika abstrak kosong, tetap bisa ditolak bila tidak ada kecocokan judul sama sekali.
        if score < min_score:
            return VerificationResult(
                article=article,
                relevance_score=score,
                matched_terms=matched,
                year_valid=True,
                is_relevant=False,
                reason="Ditolak: abstrak tidak tersedia dan kecocokan judul terlalu rendah.",
            )

    if score < min_score:
        return VerificationResult(
            article=article,
            relevance_score=score,
            matched_terms=matched,
            year_valid=True,
            is_relevant=False,
            reason=(
                f"Relevansi rendah ({score:.0%} < ambang {min_score:.0%}). "
                f"Istilah cocok: {', '.join(matched[:5]) or 'tidak ada'}."
            ),
        )

    return VerificationResult(
        article=article,
        relevance_score=score,
        matched_terms=matched,
        year_valid=True,
        is_relevant=True,
        reason=(
            f"Terverifikasi (tahun {article.year}, relevansi {score:.0%}, "
            f"kecocokan: {', '.join(matched[:5])})."
        ),
    )


def verify_articles_against_claim(
    claim_text: str,
    articles: Iterable[JournalArticle],
    min_score: float = 0.15,
    year_from: int = MIN_YEAR,
    year_to: int = MAX_YEAR,
) -> list[VerificationResult]:
    """Evaluasi dan urutkan daftar kandidat artikel dari yang paling relevan."""
    results = [
        verify_single_article(
            claim_text=claim_text,
            article=article,
            min_score=min_score,
            year_from=year_from,
            year_to=year_to,
        )
        for article in articles
    ]
    results.sort(
        key=lambda res: (res.is_relevant, res.year_valid, res.relevance_score),
        reverse=True,
    )
    return results


def _extract_surname_and_initials(author_name: str) -> tuple[str, str]:
    """Ekstrak nama belakang dan inisial nama depan penulis."""
    cleaned = re.sub(
        r"(?:^|[\s,])(?:Prof|Dr|Ir|S\.Pd|M\.Pd|M\.Kom|M\.Si|Ph\.?D)\.?(?=$|[\s,])",
        " ",
        author_name,
        flags=re.IGNORECASE,
    ).strip(" ,.")
    if not cleaned:
        return "Anonim", ""

    if "," in cleaned:
        surname, rest = [part.strip() for part in cleaned.split(",", 1)]
        initials = " ".join(f"{tok[0].upper()}." for tok in rest.split() if tok)
        return surname or "Anonim", initials

    parts = cleaned.split()
    if len(parts) == 1:
        return parts[0], ""
    surname = parts[-1]
    initials = " ".join(f"{tok[0].upper()}." for tok in parts[:-1] if tok)
    return surname, initials


def format_in_text_citation(
    article: JournalArticle, style: str = "APA", index: int | None = None
) -> str:
    """Format sitasi in-text dalam gaya APA 7th atau IEEE."""
    style_norm = style.strip().upper()
    if style_norm == "IEEE":
        ref_num = index if index is not None and index > 0 else 1
        return f"[{ref_num}]"

    authors = article.authors
    if not authors:
        lead = article.journal.split()[0] if article.journal else "Anonim"
        return f"({lead}, {article.year})"

    surnames = [_extract_surname_and_initials(a)[0] for a in authors]
    if len(surnames) == 1:
        return f"({surnames[0]}, {article.year})"
    if len(surnames) == 2:
        return f"({surnames[0]} & {surnames[1]}, {article.year})"
    return f"({surnames[0]} et al., {article.year})"


def format_bibliography_entry(
    article: JournalArticle, style: str = "APA", index: int | None = None
) -> str:
    """Susun satu entri Daftar Pustaka berformat APA 7th atau IEEE."""
    style_norm = style.strip().upper()
    link = article.doi or article.url

    if style_norm == "IEEE":
        ref_num = index if index is not None and index > 0 else 1
        formatted_authors: list[str] = []
        for author in article.authors:
            surname, initials = _extract_surname_and_initials(author)
            formatted_authors.append(f"{initials} {surname}".strip())
        if not formatted_authors:
            author_str = "Anonim"
        elif len(formatted_authors) == 1:
            author_str = formatted_authors[0]
        elif len(formatted_authors) == 2:
            author_str = f"{formatted_authors[0]} and {formatted_authors[1]}"
        else:
            author_str = ", ".join(formatted_authors[:-1]) + f", and {formatted_authors[-1]}"

        details = [f'"{article.title},"', article.journal]
        if article.volume:
            details.append(f"vol. {article.volume}")
        if article.issue:
            details.append(f"no. {article.issue}")
        if article.pages:
            details.append(f"pp. {article.pages}")
        details.append(str(article.year))
        entry = f"[{ref_num}] {author_str}, " + ", ".join(d for d in details if d) + "."
        if link:
            entry += f" [Online]. Available: {link}"
        return entry

    # Default: APA 7th Edition
    apa_authors: list[str] = []
    for author in article.authors[:20]:
        surname, initials = _extract_surname_and_initials(author)
        apa_authors.append(f"{surname}, {initials}".strip(" ,"))
    if not apa_authors:
        author_block = article.journal or "Anonim"
    elif len(apa_authors) == 1:
        author_block = apa_authors[0]
    elif len(apa_authors) <= 20:
        author_block = ", ".join(apa_authors[:-1]) + f", & {apa_authors[-1]}"
    else:
        author_block = ", ".join(apa_authors[:19]) + f", ... {apa_authors[-1]}"

    title_clean = article.title.rstrip(".")
    vol_issue = ""
    if article.volume and article.issue:
        vol_issue = f", {article.volume}({article.issue})"
    elif article.volume:
        vol_issue = f", {article.volume}"
    pages_part = f", {article.pages}" if article.pages else ""
    journal_part = f"{article.journal}{vol_issue}{pages_part}".strip()

    entry = f"{author_block} ({article.year}). {title_clean}. {journal_part}."
    if link:
        entry += f" {link}"
    return re.sub(r"\s+", " ", entry).strip()


def build_bibliography(
    articles: Sequence[JournalArticle], style: str = "APA"
) -> list[str]:
    """Bangun daftar pustaka terurut tanpa duplikat."""
    seen: set[str] = set()
    unique_articles: list[JournalArticle] = []
    for art in articles:
        key = (art.doi or re.sub(r"[^a-z0-9]+", "", art.title.lower())).strip()
        if not key or key in seen:
            continue
        seen.add(key)
        unique_articles.append(art)

    style_norm = style.strip().upper()
    if style_norm == "IEEE":
        return [
            format_bibliography_entry(art, style="IEEE", index=idx)
            for idx, art in enumerate(unique_articles, start=1)
        ]

    entries = [format_bibliography_entry(art, style="APA") for art in unique_articles]
    entries.sort(key=lambda item: item.lower())
    return entries
