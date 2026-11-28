#!/usr/bin/env python3
"""
Pencari jurnal ilmiah 5 tahun terakhir (2021-2026) untuk Boyang Agent Pustaka.

Mendukung dua jalur pencarian:
1. OpenAlex API (jurnal internasional) melalui pyalex / REST API.
2. OAI-PMH (jurnal nasional Indonesia / OJS / repository akademik).
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Iterable
from urllib.parse import urlencode
import xml.etree.ElementTree as ET

import requests

try:
    import pyalex
    from pyalex import Works

    HAS_PYALEX = True
except ImportError:  # pragma: no cover - fallback ke REST API
    pyalex = None  # type: ignore[assignment]
    Works = None  # type: ignore[assignment]
    HAS_PYALEX = False

MIN_YEAR = 2021
MAX_YEAR = 2026

OAI_NS = {
    "oai": "http://www.openarchives.org/OAI/2.0/",
    "oai_dc": "http://www.openarchives.org/OAI/2.0/oai_dc/",
    "dc": "http://purl.org/dc/elements/1.1/",
}

DEFAULT_INDONESIAN_OAI_ENDPOINTS: dict[str, str] = {
    "Jurnal Universitas Gadjah Mada (UGM)": "https://jurnal.ugm.ac.id/index.php/index/oai",
    "Jurnal IPB University (OJS)": "https://journal.ipb.ac.id/index.php/index/oai",
    "Jurnal Universitas Airlangga (UNAIR)": "https://e-journal.unair.ac.id/index.php/index/oai",
    "Jurnal Universitas Diponegoro (UNDIP)": "https://ejournal.undip.ac.id/index.php/index/oai",
    "Jurnal Institut Teknologi Bandung (ITB)": "https://journals.itb.ac.id/index.php/index/oai",
    "Jurnal Universitas Negeri Makassar (UNM)": "https://ojs.unm.ac.id/index/oai",
}

DEFAULT_TIMEOUT = 15
USER_AGENT = "BoyangAgentPustaka/1.0 (Academic Citation Assistant; mailto:pustaka@example.org)"


@dataclass
class JournalArticle:
    """Representasi terstruktur satu artikel jurnal ilmiah."""

    title: str
    authors: list[str]
    year: int
    journal: str
    abstract: str
    doi: str = ""
    url: str = ""
    source_channel: str = "OpenAlex"
    volume: str = ""
    issue: str = ""
    pages: str = ""
    cited_by_count: int = 0
    language: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Konversi artikel menjadi dictionary siap JSON."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "JournalArticle":
        """Bangun objek JournalArticle dari dictionary."""
        return cls(
            title=str(data.get("title", "")).strip(),
            authors=[str(a).strip() for a in data.get("authors", []) if str(a).strip()],
            year=int(data.get("year", 0)),
            journal=str(data.get("journal", "")).strip(),
            abstract=str(data.get("abstract", "")).strip(),
            doi=str(data.get("doi", "")).strip(),
            url=str(data.get("url", "")).strip(),
            source_channel=str(data.get("source_channel", "OpenAlex")).strip(),
            volume=str(data.get("volume", "")).strip(),
            issue=str(data.get("issue", "")).strip(),
            pages=str(data.get("pages", "")).strip(),
            cited_by_count=int(data.get("cited_by_count", 0) or 0),
            language=str(data.get("language", "")).strip(),
            extra=dict(data.get("extra", {}) or {}),
        )


def clamp_year_range(
    year_from: int = MIN_YEAR, year_to: int = MAX_YEAR
) -> tuple[int, int]:
    """Pastikan rentang tahun pencarian selalu terkunci dalam 2021-2026."""
    start = max(MIN_YEAR, min(MAX_YEAR, int(year_from)))
    end = max(MIN_YEAR, min(MAX_YEAR, int(year_to)))
    if start > end:
        start, end = end, start
    return start, end


def extract_year(raw_value: Any) -> int | None:
    """Ekstrak 4 digit tahun dari angka atau string tanggal (mis. '2024-05-12')."""
    if raw_value is None:
        return None
    if isinstance(raw_value, int):
        return raw_value if 1900 <= raw_value <= 2100 else None
    text = str(raw_value).strip()
    match = re.search(r"\b(19\d{2}|20\d{2})\b", text)
    if not match:
        return None
    return int(match.group(1))


def is_valid_year(
    year: Any, year_from: int = MIN_YEAR, year_to: int = MAX_YEAR
) -> bool:
    """Validasi ketat apakah tahun artikel berada di rentang 2021-2026."""
    parsed = extract_year(year)
    if parsed is None:
        return False
    low, high = clamp_year_range(year_from, year_to)
    return low <= parsed <= high


def reconstruct_abstract(inverted_index: dict[str, list[int]] | None) -> str:
    """Rekonstruksi teks abstrak utuh dari abstract_inverted_index OpenAlex."""
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    positioned_words: list[tuple[int, str]] = []
    for word, positions in inverted_index.items():
        if not isinstance(positions, list):
            continue
        for pos in positions:
            if isinstance(pos, int):
                positioned_words.append((pos, str(word)))
    if not positioned_words:
        return ""
    positioned_words.sort(key=lambda item: item[0])
    return re.sub(r"\s+", " ", " ".join(w for _, w in positioned_words)).strip()


def normalize_doi(raw_doi: str | None) -> str:
    """Normalisasi string DOI menjadi URL https://doi.org/... jika valid."""
    if not raw_doi:
        return ""
    cleaned = raw_doi.strip()
    cleaned = re.sub(r"^https?://(dx\.)?doi\.org/", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"^doi:\s*", "", cleaned, flags=re.IGNORECASE).strip()
    if not cleaned:
        return ""
    return f"https://doi.org/{cleaned}"


def _clean_text(value: str | None) -> str:
    """Bersihkan tag HTML/XML ringan dan spasi berlebih pada metadata teks."""
    if not value:
        return ""
    no_tags = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", no_tags).strip()


def _parse_openalex_work(
    work: dict[str, Any], year_from: int = MIN_YEAR, year_to: int = MAX_YEAR
) -> JournalArticle | None:
    """Konversi satu item hasil OpenAlex menjadi JournalArticle tervalidasi."""
    year = extract_year(work.get("publication_year") or work.get("publication_date"))
    if not is_valid_year(year, year_from, year_to) or year is None:
        return None

    title = _clean_text(work.get("title") or work.get("display_name"))
    if not title:
        return None

    authors: list[str] = []
    for authorship in work.get("authorships") or []:
        author_obj = authorship.get("author") or {}
        name = _clean_text(author_obj.get("display_name"))
        if name:
            authors.append(name)

    primary_location = work.get("primary_location") or {}
    source_obj = primary_location.get("source") or {}
    journal = _clean_text(
        source_obj.get("display_name")
        or (work.get("host_venue") or {}).get("display_name")
        or "OpenAlex Journal"
    )

    abstract = _clean_text(work.get("abstract"))
    if not abstract:
        abstract = reconstruct_abstract(work.get("abstract_inverted_index"))

    biblio = work.get("biblio") or {}
    first_page = _clean_text(biblio.get("first_page"))
    last_page = _clean_text(biblio.get("last_page"))
    if first_page and last_page and first_page != last_page:
        pages = f"{first_page}-{last_page}"
    else:
        pages = first_page or last_page

    doi = normalize_doi(work.get("doi"))
    landing_url = _clean_text(primary_location.get("landing_page_url") or work.get("id"))
    url = doi or landing_url

    return JournalArticle(
        title=title,
        authors=authors,
        year=year,
        journal=journal,
        abstract=abstract,
        doi=doi,
        url=url,
        source_channel="OpenAlex",
        volume=_clean_text(biblio.get("volume")),
        issue=_clean_text(biblio.get("issue")),
        pages=pages,
        cited_by_count=int(work.get("cited_by_count") or 0),
        language=_clean_text(work.get("language")),
        extra={"openalex_id": work.get("id", "")},
    )


def search_openalex(
    query: str,
    limit: int = 10,
    year_from: int = MIN_YEAR,
    year_to: int = MAX_YEAR,
    email: str | None = None,
    language: str | None = None,
    work_type: str | None = "article",
    session: requests.Session | None = None,
    use_pyalex: bool = True,
) -> list[JournalArticle]:
    """
    Cari jurnal internasional melalui OpenAlex API dengan filter ketat 2021-2026.
    """
    clean_query = query.strip()
    if not clean_query:
        return []

    low_year, high_year = clamp_year_range(year_from, year_to)
    per_page = max(1, min(50, int(limit) * 2))
    raw_works: list[dict[str, Any]] = []

    if use_pyalex and HAS_PYALEX and Works is not None and session is None:
        if email:
            pyalex.config.email = email
        try:
            filters: dict[str, Any] = {
                "publication_year": f"{low_year}-{high_year}",
            }
            if work_type:
                filters["type"] = work_type
            if language:
                filters["language"] = language
            raw_works = list(
                Works().search(clean_query).filter(**filters).get(per_page=per_page)
            )
        except Exception:
            raw_works = []

    if not raw_works:
        http = session or requests.Session()
        filter_parts = [f"publication_year:{low_year}-{high_year}"]
        if work_type:
            filter_parts.append(f"type:{work_type}")
        if language:
            filter_parts.append(f"language:{language}")
        params: dict[str, Any] = {
            "search": clean_query,
            "filter": ",".join(filter_parts),
            "per-page": per_page,
            "sort": "relevance_score:desc",
        }
        if email:
            params["mailto"] = email
        response = http.get(
            "https://api.openalex.org/works",
            params=params,
            headers={"User-Agent": USER_AGENT},
            timeout=DEFAULT_TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()
        raw_works = list(payload.get("results") or [])

    articles: list[JournalArticle] = []
    for item in raw_works:
        parsed = _parse_openalex_work(item, year_from=low_year, year_to=high_year)
        if parsed is not None:
            articles.append(parsed)
    # Prioritaskan artikel yang memiliki daftar penulis & abstrak lengkap
    articles.sort(
        key=lambda a: (bool(a.authors), bool(a.abstract), a.cited_by_count),
        reverse=True,
    )
    return articles[:limit]


def _parse_ojs_source(sources: list[str]) -> tuple[str, str, str, str]:
    """Ekstrak nama jurnal, volume, nomor, dan halaman dari tag dc:source OJS."""
    clean_sources = [s for s in sources if s and not re.fullmatch(r"[\d\-X]+", s)]
    raw_source = clean_sources[0] if clean_sources else ""
    if not raw_source:
        return "", "", "", ""
    parts = [p.strip() for p in raw_source.split(";")]
    journal = parts[0]
    volume = ""
    issue = ""
    pages = ""
    for part in parts[1:]:
        m_vol = re.search(r"\bVol\.?\s*(\d+)", part, flags=re.IGNORECASE)
        m_no = re.search(r"\bNo\.?\s*(\d+)", part, flags=re.IGNORECASE)
        if m_vol:
            volume = m_vol.group(1)
        if m_no:
            issue = m_no.group(1)
        if re.fullmatch(r"\d+\s*[-–]\s*\d+", part):
            pages = part.replace(" ", "")
    return journal, volume, issue, pages


def parse_oai_pmh_xml(
    xml_text: str,
    base_url: str = "",
    year_from: int = MIN_YEAR,
    year_to: int = MAX_YEAR,
) -> tuple[list[JournalArticle], str | None]:
    """
    Parse respons XML OAI-PMH (ListRecords / oai_dc) dan kembalikan
    (daftar JournalArticle tervalidasi 2021-2026, resumptionToken jika ada).
    """
    if not xml_text or not xml_text.strip():
        return [], None

    root = ET.fromstring(xml_text)

    error_el = root.find("oai:error", OAI_NS)
    if error_el is not None:
        code = error_el.attrib.get("code", "")
        if code == "noRecordsMatch":
            return [], None
        msg = _clean_text(error_el.text) or code or "OAI-PMH error"
        raise ValueError(f"OAI-PMH error ({code}): {msg}")

    articles: list[JournalArticle] = []
    records = root.findall(".//oai:ListRecords/oai:record", OAI_NS)
    for record in records:
        header = record.find("oai:header", OAI_NS)
        if header is not None and header.attrib.get("status") == "deleted":
            continue

        dc = record.find(".//oai_dc:dc", OAI_NS)
        if dc is None:
            continue

        titles = [_clean_text(el.text) for el in dc.findall("dc:title", OAI_NS)]
        titles = [t for t in titles if t]
        if not titles:
            continue
        title = titles[0]

        authors = [_clean_text(el.text) for el in dc.findall("dc:creator", OAI_NS)]
        authors = [a for a in authors if a]

        dates = [_clean_text(el.text) for el in dc.findall("dc:date", OAI_NS)]
        datestamp_el = header.find("oai:datestamp", OAI_NS) if header is not None else None
        if datestamp_el is not None and datestamp_el.text:
            dates.append(_clean_text(datestamp_el.text))

        year: int | None = None
        for d in dates:
            candidate = extract_year(d)
            if candidate is not None:
                year = candidate
                break

        if not is_valid_year(year, year_from, year_to) or year is None:
            continue

        descriptions = [
            _clean_text(el.text) for el in dc.findall("dc:description", OAI_NS)
        ]
        descriptions = [desc for desc in descriptions if desc]
        abstract = max(descriptions, key=len) if descriptions else ""

        subjects = [_clean_text(el.text) for el in dc.findall("dc:subject", OAI_NS)]
        subjects = [s for s in subjects if s]

        sources = [_clean_text(el.text) for el in dc.findall("dc:source", OAI_NS)]
        publishers = [_clean_text(el.text) for el in dc.findall("dc:publisher", OAI_NS)]
        parsed_journal, parsed_vol, parsed_issue, parsed_pages = _parse_ojs_source(sources)
        journal = parsed_journal or next(
            (p for p in publishers if p), "Jurnal OAI-PMH Indonesia"
        )

        identifiers = [
            _clean_text(el.text) for el in dc.findall("dc:identifier", OAI_NS)
        ]
        doi = ""
        url = ""
        for ident in identifiers:
            if not doi and ("10." in ident and ("doi.org" in ident.lower() or ident.lower().startswith("10.") or ident.lower().startswith("doi:"))):
                doi = normalize_doi(ident)
            elif not url and ident.lower().startswith(("http://", "https://")):
                url = ident
        if not url and doi:
            url = doi

        languages = [_clean_text(el.text) for el in dc.findall("dc:language", OAI_NS)]
        oai_id_el = header.find("oai:identifier", OAI_NS) if header is not None else None
        oai_id = _clean_text(oai_id_el.text) if oai_id_el is not None else ""

        articles.append(
            JournalArticle(
                title=title,
                authors=authors,
                year=year,
                journal=journal,
                abstract=abstract,
                doi=doi,
                url=url,
                source_channel="OAI-PMH",
                volume=parsed_vol,
                issue=parsed_issue,
                pages=parsed_pages,
                language=languages[0] if languages else "id",
                extra={
                    "oai_identifier": oai_id,
                    "oai_base_url": base_url,
                    "subjects": subjects,
                },
            )
        )

    token_el = root.find(".//oai:ListRecords/oai:resumptionToken", OAI_NS)
    token = _clean_text(token_el.text) if token_el is not None else None
    return articles, (token or None)


def _query_match_score(query: str, article: JournalArticle) -> float:
    """Hitung skor kecocokan query sederhana untuk menyaring hasil OAI-PMH."""
    tokens = [t for t in re.findall(r"[a-zA-Z0-9\u00C0-\u024F]{2,}", query.lower())]
    if not tokens:
        return 1.0
    subjects_text = " ".join(article.extra.get("subjects", []) or [])
    haystack = f"{article.title} {article.abstract} {article.journal} {subjects_text}".lower()
    hits = sum(1 for tok in set(tokens) if tok in haystack)
    return hits / len(set(tokens))


def inspect_oai_identify(
    base_url: str, session: requests.Session | None = None
) -> dict[str, str]:
    """Periksa ketersediaan endpoint OAI-PMH Indonesia via verb=Identify."""
    http = session or requests.Session()
    resp = http.get(
        base_url.strip(),
        params={"verb": "Identify"},
        headers={"User-Agent": USER_AGENT},
        timeout=DEFAULT_TIMEOUT,
    )
    resp.raise_for_status()
    root = ET.fromstring(resp.text)
    identify = root.find("oai:Identify", OAI_NS)
    if identify is None:
        return {"status": "invalid", "repositoryName": ""}
    repo_name = identify.findtext("oai:repositoryName", default="", namespaces=OAI_NS)
    earliest = identify.findtext("oai:earliestDatestamp", default="", namespaces=OAI_NS)
    return {
        "status": "ok",
        "repositoryName": _clean_text(repo_name),
        "earliestDatestamp": _clean_text(earliest),
    }


def search_oai_pmh(
    query: str,
    endpoints: Iterable[str] | None = None,
    limit: int = 10,
    year_from: int = MIN_YEAR,
    year_to: int = MAX_YEAR,
    max_pages: int = 2,
    set_spec: str | None = None,
    session: requests.Session | None = None,
) -> tuple[list[JournalArticle], list[str]]:
    """
    Ambil jurnal dari endpoint OAI-PMH (OJS Indonesia) dalam rentang 2021-2026.

    Mengembalikan tuple (articles, errors) agar kegagalan satu server OJS tidak
    menghentikan server lain.
    """
    low_year, high_year = clamp_year_range(year_from, year_to)
    target_endpoints = list(endpoints or DEFAULT_INDONESIAN_OAI_ENDPOINTS.values())
    http = session or requests.Session()

    collected: list[tuple[float, JournalArticle]] = []
    errors: list[str] = []

    for endpoint in target_endpoints:
        base_url = endpoint.strip()
        if not base_url:
            continue

        params: dict[str, str] = {
            "verb": "ListRecords",
            "metadataPrefix": "oai_dc",
            "from": f"{low_year}-01-01",
            "until": f"{high_year}-12-31",
        }
        if set_spec:
            params["set"] = set_spec.strip()

        token: str | None = None
        for page in range(max_pages):
            req_params = (
                {"verb": "ListRecords", "resumptionToken": token}
                if token and page > 0
                else params
            )
            try:
                resp = http.get(
                    f"{base_url}?{urlencode(req_params)}",
                    headers={"User-Agent": USER_AGENT},
                    timeout=DEFAULT_TIMEOUT,
                )
                resp.raise_for_status()
                batch, token = parse_oai_pmh_xml(
                    resp.text,
                    base_url=base_url,
                    year_from=low_year,
                    year_to=high_year,
                )
            except Exception as exc:
                errors.append(f"{base_url}: {exc}")
                break

            for article in batch:
                score = _query_match_score(query, article)
                if not query.strip() or score > 0:
                    collected.append((score, article))

            if not token or len(collected) >= limit * 3:
                break

    collected.sort(key=lambda pair: (pair[0], pair[1].year), reverse=True)
    return [article for _, article in collected[:limit]], errors


def deduplicate_articles(articles: Iterable[JournalArticle]) -> list[JournalArticle]:
    """Hilangkan artikel duplikat berdasarkan DOI atau judul yang dinormalisasi."""
    seen_keys: set[str] = set()
    unique: list[JournalArticle] = []
    for article in articles:
        doi_key = article.doi.lower().strip()
        title_key = re.sub(r"[^a-z0-9]+", "", article.title.lower())
        key = doi_key or title_key
        if not key or key in seen_keys:
            continue
        seen_keys.add(key)
        unique.append(article)
    return unique


def search_journals(
    query: str,
    channel: str = "both",
    limit: int = 10,
    year_from: int = MIN_YEAR,
    year_to: int = MAX_YEAR,
    oai_endpoints: Iterable[str] | None = None,
    email: str | None = None,
) -> dict[str, Any]:
    """
    Fungsi utama pencarian jurnal terpadu (OpenAlex Internasional + OAI-PMH Indonesia)
    dengan pengaman tahun ketat 2021-2026.
    """
    low_year, high_year = clamp_year_range(year_from, year_to)
    mode = channel.lower().strip()
    results: list[JournalArticle] = []
    warnings: list[str] = []

    if mode in ("both", "all", "openalex"):
        try:
            oa_articles = search_openalex(
                query=query,
                limit=limit,
                year_from=low_year,
                year_to=high_year,
                email=email,
            )
            results.extend(oa_articles)
        except Exception as exc:
            warnings.append(f"OpenAlex: {exc}")

    if mode in ("both", "all", "oai_pmh", "oai"):
        oai_articles, oai_errors = search_oai_pmh(
            query=query,
            endpoints=oai_endpoints,
            limit=limit,
            year_from=low_year,
            year_to=high_year,
        )
        results.extend(oai_articles)
        warnings.extend(oai_errors)

    filtered = [
        art
        for art in deduplicate_articles(results)
        if is_valid_year(art.year, low_year, high_year)
    ]
    return {
        "query": query,
        "year_range": [low_year, high_year],
        "count": len(filtered[:limit]),
        "articles": [art.to_dict() for art in filtered[:limit]],
        "warnings": warnings,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Pencari Jurnal 2021-2026 (OpenAlex & OAI-PMH Indonesia) untuk Boyang Agent Pustaka"
    )
    parser.add_argument("--query", "-q", required=True, help="Kata kunci topik atau klaim")
    parser.add_argument(
        "--channel",
        "-c",
        default="openalex",
        choices=["openalex", "oai_pmh", "both"],
        help="Jalur pencarian: openalex, oai_pmh, atau both",
    )
    parser.add_argument("--limit", "-n", type=int, default=8, help="Jumlah maksimal artikel")
    parser.add_argument("--year-from", type=int, default=MIN_YEAR, help="Tahun awal (>= 2021)")
    parser.add_argument("--year-to", type=int, default=MAX_YEAR, help="Tahun akhir (<= 2026)")
    parser.add_argument(
        "--oai-url",
        action="append",
        dest="oai_urls",
        help="Tambahan URL endpoint OAI-PMH (dapat diulang)",
    )
    parser.add_argument("--email", help="Email polite-pool untuk OpenAlex")
    parser.add_argument("--json", action="store_true", help="Keluarkan output JSON")

    args = parser.parse_args()
    payload = search_journals(
        query=args.query,
        channel=args.channel,
        limit=args.limit,
        year_from=args.year_from,
        year_to=args.year_to,
        oai_endpoints=args.oai_urls,
        email=args.email,
    )

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return

    print(
        f"Hasil untuk '{payload['query']}' ({payload['year_range'][0]}-{payload['year_range'][1]}): "
        f"{payload['count']} artikel"
    )
    for idx, item in enumerate(payload["articles"], start=1):
        authors = ", ".join(item["authors"][:3]) or "Anonim"
        print(f"{idx}. [{item['year']}] {item['title']} — {authors} ({item['journal']})")
        if item["doi"] or item["url"]:
            print(f"   Link: {item['doi'] or item['url']}")
    if payload["warnings"]:
        print("\nPeringatan:")
        for warn in payload["warnings"]:
            print(f" - {warn}")


if __name__ == "__main__":
    main()
