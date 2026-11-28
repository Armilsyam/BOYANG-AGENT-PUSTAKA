"""Pengujian unit dan integrasi untuk Boyang Agent Pustaka."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from unittest.mock import MagicMock

from docx import Document
from docx.shared import Cm, Pt

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.docx_processor import (
    append_bibliography_section,
    create_docx_from_text,
    document_to_bytes,
    extract_paragraphs,
    insert_in_text_citation,
    load_docx,
    merge_docx_documents,
    replace_paragraph_text_preserving_runs,
)
from core.humanizer import compute_similarity_metrics, detect_language, humanize_paragraph
from core.verifier import (
    build_bibliography,
    format_bibliography_entry,
    format_in_text_citation,
    verify_articles_against_claim,
)

_SCRIPT_PATH = (
    ROOT_DIR
    / ".agents"
    / "skills"
    / "boyang-pustaka"
    / "scripts"
    / "openalex_api.py"
)
_spec = importlib.util.spec_from_file_location("boyang_openalex_api_test", _SCRIPT_PATH)
assert _spec is not None and _spec.loader is not None
openalex_api = importlib.util.module_from_spec(_spec)
sys.modules.setdefault("boyang_openalex_api_test", openalex_api)
_spec.loader.exec_module(openalex_api)


def _sample_oai_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8"?>
<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">
  <responseDate>2026-03-01T00:00:00Z</responseDate>
  <ListRecords>
    <record>
      <header>
        <identifier>oai:ojs.unm.ac.id:article/101</identifier>
        <datestamp>2024-07-15</datestamp>
      </header>
      <metadata>
        <oai_dc:dc xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/"
                   xmlns:dc="http://purl.org/dc/elements/1.1/">
          <dc:title>Pembelajaran Adaptif Berbasis Kecerdasan Buatan untuk Mahasiswa</dc:title>
          <dc:creator>Andi Suryani</dc:creator>
          <dc:creator>Budi Pratama</dc:creator>
          <dc:date>2024-07-15</dc:date>
          <dc:description>Penelitian ini mengkaji efektivitas pembelajaran adaptif berbasis kecerdasan buatan terhadap pemahaman konsep mahasiswa.</dc:description>
          <dc:subject>Pembelajaran adaptif; kecerdasan buatan</dc:subject>
          <dc:source>Jurnal Pendidikan Teknologi Indonesia; Vol 8, No 1 (2024); 15-28</dc:source>
          <dc:identifier>https://ojs.unm.ac.id/index/article/view/101</dc:identifier>
          <dc:identifier>10.1234/jpti.2024.101</dc:identifier>
          <dc:language>id</dc:language>
        </oai_dc:dc>
      </metadata>
    </record>
    <record>
      <header>
        <identifier>oai:ojs.unm.ac.id:article/55</identifier>
        <datestamp>2019-02-10</datestamp>
      </header>
      <metadata>
        <oai_dc:dc xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/"
                   xmlns:dc="http://purl.org/dc/elements/1.1/">
          <dc:title>Artikel Lama Tahun 2019 yang Harus Disaring</dc:title>
          <dc:creator>Penulis Lama</dc:creator>
          <dc:date>2019-02-10</dc:date>
          <dc:description>Artikel sebelum 2021.</dc:description>
        </oai_dc:dc>
      </metadata>
    </record>
  </ListRecords>
</OAI-PMH>"""


def test_openalex_abstract_reconstruction_and_strict_year_filter() -> None:
    inverted = {"Adaptive": [0], "AI": [1], "improves": [2], "learning": [3], "outcomes.": [4]}
    assert openalex_api.reconstruct_abstract(inverted) == "Adaptive AI improves learning outcomes."
    assert openalex_api.is_valid_year(2021)
    assert openalex_api.is_valid_year(2026)
    assert not openalex_api.is_valid_year(2020)
    assert not openalex_api.is_valid_year(2027)

    fake_session = MagicMock()
    fake_response = MagicMock()
    fake_response.json.return_value = {
        "results": [
            {
                "id": "https://openalex.org/W1",
                "title": "AI Feedback in Higher Education",
                "publication_year": 2023,
                "doi": "https://doi.org/10.1000/ai.2023",
                "authorships": [{"author": {"display_name": "Jane Doe"}}],
                "primary_location": {
                    "source": {"display_name": "Journal of EdTech"},
                    "landing_page_url": "https://example.org/w1",
                },
                "abstract_inverted_index": inverted,
                "biblio": {"volume": "12", "issue": "2", "first_page": "10", "last_page": "22"},
                "cited_by_count": 15,
            },
            {
                "id": "https://openalex.org/W_OLD",
                "title": "Legacy Study From 2018",
                "publication_year": 2018,
                "authorships": [{"author": {"display_name": "Old Author"}}],
            },
        ]
    }
    fake_session.get.return_value = fake_response

    results = openalex_api.search_openalex(
        "adaptive AI learning",
        limit=5,
        session=fake_session,
        use_pyalex=False,
    )
    assert len(results) == 1
    assert results[0].year == 2023
    assert results[0].pages == "10-22"
    assert results[0].abstract == "Adaptive AI improves learning outcomes."


def test_oai_pmh_parser_filters_out_pre_2021_records() -> None:
    articles, token = openalex_api.parse_oai_pmh_xml(
        _sample_oai_xml(),
        base_url="https://ojs.unm.ac.id/index/oai",
    )
    assert token is None
    assert len(articles) == 1
    art = articles[0]
    assert art.year == 2024
    assert art.source_channel == "OAI-PMH"
    assert art.journal == "Jurnal Pendidikan Teknologi Indonesia"
    assert art.volume == "8"
    assert art.issue == "1"
    assert art.pages == "15-28"
    assert art.doi == "https://doi.org/10.1234/jpti.2024.101"
    assert art.authors == ["Andi Suryani", "Budi Pratama"]


def test_docx_merge_and_run_level_formatting_preservation() -> None:
    doc1 = Document()
    doc1.sections[0].left_margin = Cm(3.5)
    p1 = doc1.add_paragraph()
    r1 = p1.add_run("Penelitian ini bertujuan untuk mengukur efektivitas model baru.")
    r1.font.name = "Georgia"
    r1.font.size = Pt(11.5)
    r1.bold = True

    doc2 = create_docx_from_text("Paragraf kedua dari dokumen tambahan.", font_name="Georgia", font_size_pt=11)

    merged = merge_docx_documents(
        [document_to_bytes(doc1), document_to_bytes(doc2)],
        add_page_breaks=False,
    )
    assert round(merged.sections[0].left_margin.cm, 1) == 3.5

    target_para = merged.paragraphs[0]
    replace_paragraph_text_preserving_runs(
        target_para,
        "Kajian ini diarahkan untuk mengevaluasi efektivitas pendekatan baru.",
    )
    assert target_para.runs[0].font.name == "Georgia"
    assert target_para.runs[0].font.size == Pt(11.5)
    assert target_para.runs[0].bold is True

    inserted = insert_in_text_citation(target_para, "(Suryani & Pratama, 2024)")
    assert inserted is True
    assert target_para.text.endswith("(Suryani & Pratama, 2024).")

    reloaded = load_docx(document_to_bytes(merged))
    paras = extract_paragraphs(reloaded)
    assert len(paras) >= 2
    assert "(Suryani & Pratama, 2024)." in paras[0].text


def test_humanizer_preserves_numbers_and_citations() -> None:
    src = (
        "Penelitian ini bertujuan untuk membuktikan bahwa pembelajaran adaptif (Suryani, 2024) "
        "meningkatkan kemampuan siswa sebesar 84,5% secara signifikan."
    )
    assert detect_language(src) == "id"
    result = humanize_paragraph(src, intensity="sedang")
    assert "(Suryani, 2024)" in result.humanized_text
    assert "84,5%" in result.humanized_text
    assert result.humanized_text != src
    assert result.metrics["preserved_numbers_ok"] is True
    assert result.metrics["uniqueness_gain_pct"] > 0.0

    metrics = compute_similarity_metrics(src, result.humanized_text)
    assert 0.0 <= metrics["trigram_overlap_pct"] <= 100.0


def test_verifier_and_bibliography_formatting() -> None:
    articles = [
        openalex_api.JournalArticle(
            title="Pembelajaran Adaptif Berbasis Kecerdasan Buatan untuk Mahasiswa",
            authors=["Andi Suryani", "Budi Pratama"],
            year=2024,
            journal="Jurnal Pendidikan Teknologi Indonesia",
            abstract="Pembelajaran adaptif berbasis kecerdasan buatan meningkatkan pemahaman mahasiswa.",
            doi="https://doi.org/10.1234/jpti.2024.101",
            volume="8",
            issue="1",
            pages="15-28",
        ),
        openalex_api.JournalArticle(
            title="Biologi Kelautan Terumbu Karang Tropis",
            authors=["Citra Lestari"],
            year=2023,
            journal="Jurnal Kelautan",
            abstract="Ekosistem terumbu karang di perairan timur Indonesia mengalami pemutihan.",
        ),
        openalex_api.JournalArticle(
            title="Artificial Intelligence in Education Old Paper",
            authors=["John Smith"],
            year=2019,
            journal="Legacy EdTech",
            abstract="Artificial intelligence adaptive learning.",
        ),
    ]
    claim = "Pembelajaran adaptif berbasis kecerdasan buatan meningkatkan pemahaman mahasiswa."
    verified = verify_articles_against_claim(claim, articles, min_score=0.15)
    assert verified[0].is_relevant is True
    assert verified[0].article.year == 2024
    assert all(not v.is_relevant for v in verified[1:])

    assert format_in_text_citation(articles[0], style="APA") == "(Suryani & Pratama, 2024)"
    assert format_in_text_citation(articles[0], style="IEEE", index=2) == "[2]"

    apa_entry = format_bibliography_entry(articles[0], style="APA")
    assert "Suryani, A., & Pratama, B. (2024)." in apa_entry
    assert "https://doi.org/10.1234/jpti.2024.101" in apa_entry

    titled_author_art = openalex_api.JournalArticle(
        title="Strategi Pembelajaran",
        authors=["M.Pd. Esti Regina Boiliu"],
        year=2024,
        journal="Real Kiddos",
        abstract="Strategi pembelajaran adaptif.",
    )
    assert format_bibliography_entry(titled_author_art, style="APA").startswith("Boiliu, E. R. (2024).")

    bib = build_bibliography([articles[0]], style="APA")
    doc = create_docx_from_text("Paragraf uji.")
    added = append_bibliography_section(doc, bib, style="APA")
    assert added == 1
    assert any("Daftar Pustaka" in p.text for p in doc.paragraphs)


def test_streamlit_dashboard_app_end_to_end(monkeypatch) -> None:
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT_DIR / "app.py"), default_timeout=15)
    at.run()
    assert not at.exception

    # Klik tombol "Muat Naskah Contoh Demo" di Tab 1
    demo_btn = next(b for b in at.button if "Muat Naskah Contoh Demo" in b.label)
    demo_btn.click().run()
    assert not at.exception
    assert at.session_state["doc_bytes"] is not None

    # Jalankan Generate Parafrase Anti-Plagiat di Tab 2
    humanize_btn = next(b for b in at.button if "Generate Parafrase" in b.label)
    humanize_btn.click().run()
    assert not at.exception
    assert at.session_state["humanize_preview"] is not None

    apply_btn = next(b for b in at.button if "Terapkan ke Dokumen" in b.label)
    apply_btn.click().run()
    assert not at.exception

    # Uji pencarian jurnal ter-mock & sisipkan sitasi + susun Daftar Pustaka
    sample_article = {
        "title": "Adaptive AI Feedback Systems in Higher Education",
        "authors": ["Andi Suryani", "Budi Pratama"],
        "year": 2024,
        "journal": "Journal of Educational AI",
        "abstract": "Kecerdasan buatan pembelajaran adaptif umpan balik otomatis hasil belajar mahasiswa perguruan tinggi.",
        "doi": "https://doi.org/10.1234/jeai.2024.01",
        "url": "https://doi.org/10.1234/jeai.2024.01",
        "source_channel": "OpenAlex",
        "volume": "5",
        "issue": "2",
        "pages": "10-20",
        "cited_by_count": 12,
        "language": "id",
        "extra": {},
    }
    monkeypatch.setattr(
        sys.modules["boyang_openalex_api"],
        "search_journals",
        lambda **kwargs: {
            "query": kwargs.get("query", ""),
            "year_range": [2021, 2026],
            "count": 1,
            "articles": [sample_article],
            "warnings": [],
        },
    )

    search_btn = next(b for b in at.button if "Cari & Verifikasi Jurnal" in b.label)
    search_btn.click().run()
    assert not at.exception
    assert len(at.session_state["search_results"]) == 1

    insert_btn = next(b for b in at.button if "Sisipkan Sitasi" in b.label)
    insert_btn.click().run()
    assert not at.exception
    assert len(at.session_state["cited_articles"]) == 1

    bib_btn = next(b for b in at.button if "Susun Daftar Pustaka" in b.label)
    bib_btn.click().run()
    assert not at.exception

    final_doc = load_docx(at.session_state["doc_bytes"])
    full_text = "\n".join(p.text for p in final_doc.paragraphs)
    assert "(Suryani & Pratama, 2024)" in full_text
    assert "Daftar Pustaka" in full_text


def test_fastapi_backend_endpoints_and_docx_export(monkeypatch) -> None:
    from fastapi.testclient import TestClient

    backend_dir = ROOT_DIR / "backend"
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))

    import main as backend_main

    client = TestClient(backend_main.app)

    health = client.get("/api/py/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["year_range"] == [2021, 2026]

    created = client.post(
        "/api/py/docx/from-text",
        json={
            "title": "Kajian Sistem Pustaka",
            "text": "Penelitian ini bertujuan untuk meningkatkan kualitas sitasi akademik secara signifikan.",
            "font_name": "Georgia",
            "font_size_pt": 11,
        },
    )
    assert created.status_code == 200
    doc_data = created.json()
    assert doc_data["dominant_font"] == "Georgia"
    assert len(doc_data["paragraphs"]) >= 2

    humanized = client.post(
        "/api/py/humanize/offline",
        json={
            "text": "Penelitian ini bertujuan untuk meningkatkan kualitas sitasi akademik secara signifikan.",
            "intensity": "sedang",
        },
    )
    assert humanized.status_code == 200
    h_data = humanized.json()
    assert h_data["humanized_text"] != h_data["original_text"]

    sample_article = {
        "title": "Kualitas Sitasi Akademik di Perguruan Tinggi",
        "authors": ["Andi Suryani"],
        "year": 2025,
        "journal": "Jurnal Ilmu Informasi",
        "abstract": "Kualitas sitasi akademik dan verifikasi jurnal mutakhir.",
        "doi": "https://doi.org/10.1234/jii.2025.02",
        "url": "https://doi.org/10.1234/jii.2025.02",
        "source_channel": "OpenAlex",
        "volume": "4",
        "issue": "1",
        "pages": "1-12",
        "cited_by_count": 3,
        "language": "id",
        "extra": {},
    }
    monkeypatch.setattr(
        backend_main,
        "search_journals",
        lambda **kwargs: {
            "query": kwargs.get("query", ""),
            "year_range": [2021, 2026],
            "count": 1,
            "articles": [sample_article],
            "warnings": [],
        },
    )
    searched = client.post(
        "/api/py/journals/search",
        json={"query": "kualitas sitasi akademik", "channel": "openalex", "limit": 5},
    )
    assert searched.status_code == 200
    assert searched.json()["results"][0]["is_relevant"] is True

    exported = client.post(
        "/api/py/docx/download",
        json={
            "doc_base64": doc_data["doc_base64"],
            "paragraph_updates": [
                {"index": 1, "text": h_data["humanized_text"]}
            ],
            "citations": [
                {"paragraph_index": 1, "article": sample_article}
            ],
            "cited_articles": [sample_article],
            "style": "APA",
            "append_bibliography": True,
            "filename": "hasil_uji.docx",
        },
    )
    assert exported.status_code == 200
    assert (
        exported.headers["content-type"]
        == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    final_doc = load_docx(exported.content)
    final_text = "\n".join(p.text for p in final_doc.paragraphs)
    assert "(Suryani, 2025)" in final_text
    assert "Daftar Pustaka" in final_text


def _build_minimal_pdf_bytes(lines: list[str], title: str = "", author: str = "") -> bytes:
    """Bangun file PDF valid minimal berisi teks untuk uji parser upload PDF."""
    import io
    from pypdf import PdfWriter

    content_cmds = ["BT", "/F1 12 Tf", "50 750 Td", "16 TL"]
    for idx, ln in enumerate(lines):
        escaped = ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if idx == 0:
            content_cmds.append(f"({escaped}) Tj")
        else:
            content_cmds.append(f"T* ({escaped}) Tj")
    content_cmds.append("ET")
    stream_data = "\n".join(content_cmds).encode("latin-1", errors="ignore")

    writer = PdfWriter()
    page = writer.add_blank_page(width=595, height=842)

    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    font_dict = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_ref = writer._add_object(font_dict)
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
    )
    stream_obj = DecodedStreamObject()
    stream_obj.set_data(stream_data)
    page[NameObject("/Contents")] = writer._add_object(stream_obj)

    meta = {}
    if title:
        meta["/Title"] = title
    if author:
        meta["/Author"] = author
    if meta:
        writer.add_metadata(meta)

    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_manual_journal_upload_pdf_bibtex_ris_and_append_paragraph() -> None:
    from fastapi.testclient import TestClient

    backend_dir = ROOT_DIR / "backend"
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))

    import main as backend_main
    from boyang_engine.manual_journal import parse_uploaded_journal

    pdf_bytes = _build_minimal_pdf_bytes(
        lines=[
            "Pembelajaran Adaptif Berbasis AI di Indonesia",
            "Jurnal Teknologi Pendidikan Indonesia Vol. 9 No. 2 (2025) pp. 45-58",
            "DOI: 10.5555/jtpi.2025.092",
            "ABSTRACT",
            "Penelitian ini bertujuan untuk mengevaluasi efektivitas pembelajaran adaptif berbasis kecerdasan buatan pada mahasiswa secara signifikan.",
        ],
        title="Pembelajaran Adaptif Berbasis AI di Indonesia",
        author="Siti Rahmawati; Budi Santoso",
    )

    parsed_pdf = parse_uploaded_journal("jurnal_ai_2025.pdf", pdf_bytes)
    assert len(parsed_pdf) == 1
    assert parsed_pdf[0].year_valid is True
    assert parsed_pdf[0].article.year == 2025
    assert parsed_pdf[0].article.authors == ["Siti Rahmawati", "Budi Santoso"]
    assert parsed_pdf[0].article.doi == "https://doi.org/10.5555/jtpi.2025.092"
    assert len(parsed_pdf[0].excerpts) >= 1

    bib_bytes = (
        "@article{putra2024,\n"
        "  title={Adaptive Learning Analytics in Higher Education},\n"
        "  author={Rakha Putra and Dina Lestari},\n"
        "  journal={Journal of Learning Systems},\n"
        "  year={2024},\n"
        "  volume={12},\n"
        "  number={3},\n"
        "  pages={101--115},\n"
        "  doi={10.1000/jls.2024.12},\n"
        "  abstract={Adaptive learning analytics improves student feedback and retention.}\n"
        "}"
    ).encode("utf-8")
    parsed_bib = parse_uploaded_journal("refs.bib", bib_bytes)
    assert len(parsed_bib) == 1
    assert parsed_bib[0].article.year == 2024
    assert parsed_bib[0].article.pages == "101-115"

    client = TestClient(backend_main.app)
    up_resp = client.post(
        "/api/py/journals/upload",
        files={"files": ("jurnal_ai_2025.pdf", pdf_bytes, "application/pdf")},
        data={
            "claim_text": "Efektivitas pembelajaran adaptif berbasis kecerdasan buatan pada mahasiswa",
            "min_relevance": "0.10",
        },
    )
    assert up_resp.status_code == 200
    up_data = up_resp.json()
    assert up_data["count"] == 1
    assert up_data["items"][0]["year_valid"] is True
    assert up_data["items"][0]["relevance_score"] > 0.1

    created = client.post(
        "/api/py/docx/from-text",
        json={
            "title": "Naskah Uji Upload Manual",
            "text": "Paragraf pembuka penelitian akademik.",
            "font_name": "Georgia",
            "font_size_pt": 12,
        },
    ).json()

    exported = client.post(
        "/api/py/docx/apply-export",
        json={
            "doc_base64": created["doc_base64"],
            "new_paragraphs": [
                {
                    "text": "Kajian ini diarahkan untuk mengevaluasi efektivitas pembelajaran adaptif berbasis kecerdasan buatan pada mahasiswa.",
                    "article": up_data["items"][0]["article"],
                }
            ],
            "style": "APA",
            "append_bibliography": True,
            "filename": "hasil_manual.docx",
        },
    )
    assert exported.status_code == 200
    exp_json = exported.json()
    final_doc = load_docx(exported.json()["doc_base64"].encode("ascii")) if False else None
    import base64

    reloaded = load_docx(base64.b64decode(exp_json["doc_base64"]))
    full_text = "\n".join(p.text for p in reloaded.paragraphs)
    assert "(Rahmawati & Santoso, 2025)." in full_text
    assert "Daftar Pustaka" in full_text
    assert final_doc is None



