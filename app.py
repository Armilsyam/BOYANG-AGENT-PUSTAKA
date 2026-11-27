"""
Dashboard Web Streamlit untuk Boyang Agent Pustaka.

Mendukung:
1. Upload & penggabungan banyak file Word (.docx) tanpa merusak format XML asli.
2. Input teks manual yang dikonversi ke .docx terstruktur.
3. Humanisasi & parafrase akademis anti-plagiat pada level paragraph.runs.
4. Pencarian jurnal 5 tahun terakhir (2021-2026) via OpenAlex & OAI-PMH Indonesia.
5. Verifikasi relevansi abstrak terhadap klaim + sitasi in-text & Daftar Pustaka APA/IEEE.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import streamlit as st

ROOT_DIR = Path(__file__).resolve().parent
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
from core.humanizer import humanize_paragraph
from core.verifier import (
    build_bibliography,
    format_in_text_citation,
    verify_articles_against_claim,
)

_OPENALEX_SCRIPT = (
    ROOT_DIR
    / ".agents"
    / "skills"
    / "boyang-pustaka"
    / "scripts"
    / "openalex_api.py"
)
if "boyang_openalex_api" in sys.modules:
    openalex_api = sys.modules["boyang_openalex_api"]
else:
    _spec = importlib.util.spec_from_file_location("boyang_openalex_api", _OPENALEX_SCRIPT)
    if _spec is None or _spec.loader is None:
        raise ImportError(f"Gagal memuat modul skrip {_OPENALEX_SCRIPT}")
    openalex_api = importlib.util.module_from_spec(_spec)
    sys.modules["boyang_openalex_api"] = openalex_api
    _spec.loader.exec_module(openalex_api)

JournalArticle = openalex_api.JournalArticle
DEFAULT_INDONESIAN_OAI_ENDPOINTS = openalex_api.DEFAULT_INDONESIAN_OAI_ENDPOINTS


SAMPLE_DRAFT_TEXT = (
    "Penerapan kecerdasan buatan dalam pembelajaran adaptif membantu siswa dalam memahami "
    "konsep kompleks secara efektif. Penelitian ini bertujuan untuk mengevaluasi dampak "
    "umpan balik otomatis terhadap hasil belajar mahasiswa perguruan tinggi.\n\n"
    "Selain itu, integrasi model bahasa besar pada sistem manajemen pustaka digunakan untuk "
    "mempercepat verifikasi referensi ilmiah. Berdasarkan hal tersebut, validasi abstrak "
    "jurnal mutakhir menjadi sangat penting dalam menjaga integritas akademik."
)


def _init_session_state() -> None:
    defaults = {
        "doc_bytes": None,
        "doc_name": "naskah_boyang_pustaka.docx",
        "search_results": [],
        "search_warnings": [],
        "cited_articles": [],
        "humanize_preview": None,
        "oai_status": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _get_active_document():
    if not st.session_state.get("doc_bytes"):
        return None
    return load_docx(st.session_state["doc_bytes"])


def _save_active_document(doc) -> None:
    st.session_state["doc_bytes"] = document_to_bytes(doc)


def _add_cited_article(article: JournalArticle) -> int:
    """Tambahkan artikel ke daftar sitasi aktif dan kembalikan indeks 1-based (untuk IEEE)."""
    cited: list[dict] = st.session_state["cited_articles"]
    target_key = (article.doi or article.title).strip().lower()
    for idx, existing in enumerate(cited, start=1):
        existing_key = (existing.get("doi") or existing.get("title", "")).strip().lower()
        if existing_key == target_key:
            return idx
    cited.append(article.to_dict())
    return len(cited)


def main() -> None:
    st.set_page_config(
        page_title="Boyang Agent Pustaka",
        page_icon="📚",
        layout="wide",
    )
    _init_session_state()

    st.title("📚 Boyang Agent Pustaka")
    st.caption(
        "Asisten Penggabungan Dokumen Word (.docx), Humanisasi Anti-Plagiat, "
        "dan Sitasi Jurnal Terverifikasi Tahun 2021–2026 (OpenAlex & OAI-PMH Indonesia)"
    )

    with st.sidebar:
        st.header("⚙️ Konfigurasi Sistem")
        citation_style = st.selectbox(
            "Gaya Sitasi & Daftar Pustaka",
            options=["APA", "IEEE"],
            index=0,
        )
        year_range = st.slider(
            "Filter Ketat Tahun Jurnal",
            min_value=2021,
            max_value=2026,
            value=(2021, 2026),
        )
        search_channel_label = st.radio(
            "Jalur Pencarian Jurnal",
            options=[
                "OpenAlex (Internasional)",
                "OAI-PMH (Jurnal Indonesia)",
                "Keduanya (OpenAlex + OAI-PMH)",
            ],
            index=0,
        )
        channel_map = {
            "OpenAlex (Internasional)": "openalex",
            "OAI-PMH (Jurnal Indonesia)": "oai_pmh",
            "Keduanya (OpenAlex + OAI-PMH)": "both",
        }
        selected_channel = channel_map[search_channel_label]

        min_relevance = st.slider(
            "Ambang Relevansi Abstrak",
            min_value=0.05,
            max_value=0.60,
            value=0.15,
            step=0.05,
        )
        max_results = st.number_input(
            "Maksimal Hasil Jurnal",
            min_value=3,
            max_value=25,
            value=8,
        )

        with st.expander("🌐 Pengaturan OAI-PMH Indonesia", expanded=False):
            selected_presets = st.multiselect(
                "Portal OJS Preset",
                options=list(DEFAULT_INDONESIAN_OAI_ENDPOINTS.keys()),
                default=list(DEFAULT_INDONESIAN_OAI_ENDPOINTS.keys())[:2],
            )
            custom_oai = st.text_input(
                "URL OAI-PMH Kustom (opsional)",
                placeholder="https://ejournal.kampus.ac.id/index.php/jurnal/oai",
            )
            if st.button("Uji Endpoint OAI-PMH", use_container_width=True):
                target_test = custom_oai.strip() or (
                    DEFAULT_INDONESIAN_OAI_ENDPOINTS[selected_presets[0]]
                    if selected_presets
                    else ""
                )
                if target_test:
                    try:
                        info = openalex_api.inspect_oai_identify(target_test)
                        st.session_state["oai_status"] = ("ok", f"{target_test}: {info}")
                    except Exception as exc:
                        st.session_state["oai_status"] = ("err", f"{target_test}: {exc}")
            if st.session_state.get("oai_status"):
                status_kind, status_msg = st.session_state["oai_status"]
                if status_kind == "ok":
                    st.success(status_msg)
                else:
                    st.warning(status_msg)

        with st.expander("🧠 Mesin Humanisasi & LLM", expanded=False):
            humanize_intensity = st.select_slider(
                "Intensitas Parafrase",
                options=["ringan", "sedang", "mendalam"],
                value="sedang",
            )
            llm_provider = st.selectbox(
                "Mesin Parafrase",
                options=["offline", "gemini", "openai"],
                format_func=lambda v: {
                    "offline": "Lokal Akademis (Offline)",
                    "gemini": "Gemini API (Opsional)",
                    "openai": "OpenAI-Compatible (Opsional)",
                }[v],
            )
            llm_api_key = ""
            llm_model = ""
            if llm_provider != "offline":
                llm_api_key = st.text_input(
                    "API Key",
                    type="password",
                    help="Opsional. Kosongkan untuk fallback ke mesin lokal.",
                )
                llm_model = st.text_input(
                    "Nama Model",
                    value="gemini-2.5-flash" if llm_provider == "gemini" else "gpt-4o-mini",
                )
            openalex_email = st.text_input(
                "Email OpenAlex Polite Pool (opsional)",
                placeholder="peneliti@kampus.ac.id",
            )

    active_oai_endpoints = [
        DEFAULT_INDONESIAN_OAI_ENDPOINTS[name] for name in selected_presets
    ]
    if custom_oai.strip():
        active_oai_endpoints.insert(0, custom_oai.strip())

    doc = _get_active_document()
    paragraphs = extract_paragraphs(doc, min_chars=15, skip_headings=False) if doc else []

    col_m1, col_m2, col_m3, col_m4 = st.columns(4)
    col_m1.metric("Dokumen Aktif", "Siap" if doc else "Belum Ada")
    col_m2.metric("Paragraf Terdeteksi", len(paragraphs))
    col_m3.metric("Sitasi Terpasang", len(st.session_state["cited_articles"]))
    col_m4.metric("Rentang Tahun", f"{year_range[0]}–{year_range[1]}")

    tab_doc, tab_humanize, tab_cite, tab_export = st.tabs(
        [
            "📄 1. Dokumen & Merge",
            "✍️ 2. Humanisasi Anti-Plagiat",
            "🔎 3. Cari & Verifikasi Jurnal",
            "📥 4. Daftar Pustaka & Unduh",
        ]
    )

    with tab_doc:
        st.subheader("Sumber Naskah Akademik")
        input_mode = st.radio(
            "Pilih metode input dokumen:",
            options=["Upload & Merge File .docx", "Input Teks Manual"],
            horizontal=True,
        )

        if input_mode == "Upload & Merge File .docx":
            uploaded_files = st.file_uploader(
                "Unggah satu atau beberapa file .docx untuk digabungkan",
                type=["docx"],
                accept_multiple_files=True,
            )
            add_breaks = st.checkbox(
                "Tambahkan pemisah halaman (page break) antar file yang digabung",
                value=True,
            )
            c_btn1, c_btn2 = st.columns(2)
            with c_btn1:
                if st.button(
                    "Gabungkan & Muat Dokumen .docx",
                    type="primary",
                    disabled=not uploaded_files,
                    use_container_width=True,
                ):
                    try:
                        merged = merge_docx_documents(
                            uploaded_files, add_page_breaks=add_breaks
                        )
                        _save_active_document(merged)
                        first_stem = Path(uploaded_files[0].name).stem
                        st.session_state["doc_name"] = f"{first_stem}_terproses.docx"
                        st.success(
                            f"Berhasil menggabungkan {len(uploaded_files)} file .docx "
                            "dengan menjaga gaya, font, dan margin asli."
                        )
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Gagal memproses file .docx: {exc}")
            with c_btn2:
                if st.button("Muat Naskah Contoh Demo", use_container_width=True):
                    demo_doc = create_docx_from_text(
                        SAMPLE_DRAFT_TEXT,
                        title="Draf Kajian Pembelajaran Adaptif Berbasis AI",
                    )
                    _save_active_document(demo_doc)
                    st.session_state["doc_name"] = "contoh_naskah_boyang.docx"
                    st.success("Naskah contoh berhasil dimuat ke workspace.")
                    st.rerun()
        else:
            manual_title = st.text_input(
                "Judul Naskah (opsional)",
                value="Naskah Kajian Ilmiah",
            )
            manual_text = st.text_area(
                "Tulis atau tempel teks naskah (pisahkan paragraf dengan baris kosong)",
                value=SAMPLE_DRAFT_TEXT,
                height=220,
            )
            c_font1, c_font2 = st.columns(2)
            with c_font1:
                manual_font = st.selectbox(
                    "Jenis Font Dokumen",
                    options=["Times New Roman", "Calibri", "Arial", "Georgia"],
                )
            with c_font2:
                manual_size = st.number_input("Ukuran Font (pt)", min_value=9, max_value=16, value=12)

            if st.button("Buat Dokumen Word (.docx) dari Teks", type="primary"):
                if not manual_text.strip():
                    st.warning("Isi teks terlebih dahulu.")
                else:
                    created = create_docx_from_text(
                        manual_text,
                        title=manual_title,
                        font_name=manual_font,
                        font_size_pt=int(manual_size),
                    )
                    _save_active_document(created)
                    st.session_state["doc_name"] = "naskah_manual_boyang.docx"
                    st.success("Dokumen .docx berhasil dibuat dari input manual.")
                    st.rerun()

        if doc and paragraphs:
            st.markdown("#### Struktur Paragraf Terdeteksi")
            for p_info in paragraphs:
                font_desc = p_info.font_name or "Default Style"
                size_desc = f"{p_info.font_size_pt} pt" if p_info.font_size_pt else "Default"
                st.markdown(
                    f"- **Paragraf #{p_info.index + 1}** (`{p_info.style_name}` | "
                    f"Font: `{font_desc}`, `{size_desc}`, `{p_info.run_count}` runs): "
                    f"{p_info.text}"
                )

    with tab_humanize:
        st.subheader("Humanisasi & Parafrase Anti-Plagiat (Level `paragraph.runs`)")
        body_paragraphs = [p for p in paragraphs if not p.is_heading]
        if not body_paragraphs:
            st.info("Muat atau buat dokumen terlebih dahulu di Tab 1.")
        else:
            para_labels = {
                p.index: f"Paragraf #{p.index + 1}: {p.text[:90]}..."
                for p in body_paragraphs
            }
            selected_idx = st.selectbox(
                "Pilih Paragraf untuk Diparafrasekan",
                options=list(para_labels.keys()),
                format_func=lambda idx: para_labels[idx],
            )
            current_para = next(p for p in body_paragraphs if p.index == selected_idx)
            st.text_area(
                "Teks Asli Paragraf",
                value=current_para.text,
                height=130,
                disabled=True,
                key=f"orig_para_{selected_idx}",
            )

            col_h1, col_h2 = st.columns(2)
            with col_h1:
                if st.button("✨ Generate Parafrase Anti-Plagiat", type="primary", use_container_width=True):
                    res = humanize_paragraph(
                        current_para.text,
                        intensity=humanize_intensity,
                        llm_provider=llm_provider,
                        api_key=llm_api_key,
                        llm_model=llm_model or None,
                    )
                    st.session_state["humanize_preview"] = {
                        "index": selected_idx,
                        "text": res.humanized_text,
                        "engine": res.engine,
                        "language": res.language,
                        "metrics": res.metrics,
                        "notes": res.notes,
                    }
            with col_h2:
                if st.button("⚡ Humanisasi Seluruh Paragraf Isi Sekaligus", use_container_width=True):
                    updated_count = 0
                    for p_info in body_paragraphs:
                        res = humanize_paragraph(
                            p_info.text,
                            intensity=humanize_intensity,
                            llm_provider=llm_provider,
                            api_key=llm_api_key,
                            llm_model=llm_model or None,
                        )
                        if res.humanized_text and res.humanized_text != p_info.text:
                            replace_paragraph_text_preserving_runs(
                                doc.paragraphs[p_info.index], res.humanized_text
                            )
                            updated_count += 1
                    _save_active_document(doc)
                    st.success(
                        f"Selesai memarafrasekan {updated_count} paragraf dengan menjaga "
                        "format XML runs asli."
                    )
                    st.rerun()

            preview = st.session_state.get("humanize_preview")
            if preview and preview.get("index") == selected_idx:
                m = preview["metrics"]
                mc1, mc2, mc3, mc4 = st.columns(4)
                mc1.metric("Kebaruan Frasa", f"{m['uniqueness_gain_pct']}%")
                mc2.metric("Overlap 3-Gram", f"{m['trigram_overlap_pct']}%")
                mc3.metric("Kemiripan Kata", f"{m['word_jaccard_pct']}%")
                mc4.metric("Angka Utuh", "Ya" if m["preserved_numbers_ok"] else "Cek Ulang")
                st.caption(f"Engine: `{preview['engine']}` | Bahasa: `{preview['language']}` — {preview['notes']}")

                edited_humanized = st.text_area(
                    "Pratinjau & Penyuntingan Hasil Parafrase",
                    value=preview["text"],
                    height=140,
                    key=f"edit_humanized_{selected_idx}",
                )
                if st.button("💾 Terapkan ke Dokumen (Jaga Format Word)", type="primary"):
                    replace_paragraph_text_preserving_runs(
                        doc.paragraphs[selected_idx], edited_humanized.strip()
                    )
                    _save_active_document(doc)
                    st.session_state["humanize_preview"] = None
                    st.success("Paragraf berhasil diperbarui pada level paragraph.runs.")
                    st.rerun()

    with tab_cite:
        st.subheader("Pencarian Jurnal 2021–2026 & Verifikasi Relevansi Abstrak")
        body_paragraphs = [p for p in paragraphs if not p.is_heading]

        if body_paragraphs:
            cite_para_labels = {
                p.index: f"Paragraf #{p.index + 1}: {p.text[:90]}..."
                for p in body_paragraphs
            }
            target_para_idx = st.selectbox(
                "Target Paragraf untuk Disisipi Sitasi",
                options=list(cite_para_labels.keys()),
                format_func=lambda idx: cite_para_labels[idx],
                key="cite_target_para",
            )
            claim_text = next(
                p.text for p in body_paragraphs if p.index == target_para_idx
            )
            st.info(f"**Klaim Paragraf Terpilih:** {claim_text}")
        else:
            target_para_idx = None
            claim_text = st.text_area(
                "Masukkan kalimat klaim atau topik penelitian",
                value="Adaptive artificial intelligence feedback improves student learning outcomes",
            )

        query_input = st.text_input(
            "Kata Kunci Pencarian Jurnal (kosongkan untuk menggunakan inti kalimat klaim)",
            value="",
            placeholder="contoh: adaptive AI learning feedback higher education",
        )

        if st.button("🔍 Cari & Verifikasi Jurnal (2021–2026)", type="primary"):
            effective_query = query_input.strip() or " ".join(claim_text.split()[:10])
            with st.spinner("Mengambil referensi dari OpenAlex / OAI-PMH Indonesia dan memverifikasi abstrak..."):
                response = openalex_api.search_journals(
                    query=effective_query,
                    channel=selected_channel,
                    limit=int(max_results),
                    year_from=year_range[0],
                    year_to=year_range[1],
                    oai_endpoints=active_oai_endpoints,
                    email=openalex_email.strip() or None,
                )
                candidates = [
                    JournalArticle.from_dict(item) for item in response["articles"]
                ]
                verified = verify_articles_against_claim(
                    claim_text=claim_text,
                    articles=candidates,
                    min_score=float(min_relevance),
                    year_from=year_range[0],
                    year_to=year_range[1],
                )
                st.session_state["search_results"] = [
                    {
                        "article": vr.article.to_dict(),
                        "relevance_score": vr.relevance_score,
                        "matched_terms": vr.matched_terms,
                        "year_valid": vr.year_valid,
                        "is_relevant": vr.is_relevant,
                        "reason": vr.reason,
                    }
                    for vr in verified
                ]
                st.session_state["search_warnings"] = response.get("warnings", [])

        for warn in st.session_state.get("search_warnings", []):
            st.warning(warn)

        results_data = st.session_state.get("search_results", [])
        if results_data:
            st.markdown(f"#### Ditemukan {len(results_data)} Kandidat Artikel (2021–2026)")
            for idx, item in enumerate(results_data):
                art = JournalArticle.from_dict(item["article"])
                status_badge = "✅ Terverifikasi" if item["is_relevant"] else "⚠️ Relevansi Rendah"
                authors_preview = ", ".join(art.authors[:3]) or "Anonim"
                with st.container(border=True):
                    st.markdown(
                        f"**{idx + 1}. {art.title}**  \n"
                        f"{status_badge} | Jalur: `{art.source_channel}` | Tahun: `{art.year}` | "
                        f"Skor Abstrak: `{item['relevance_score']:.0%}`"
                    )
                    st.caption(
                        f"Penulis: {authors_preview} | Jurnal: {art.journal} | "
                        f"{art.doi or art.url or 'Tanpa tautan'}"
                    )
                    st.caption(item["reason"])
                    with st.expander("Lihat Abstrak Jurnal"):
                        st.write(art.abstract or "_Abstrak tidak disediakan oleh metadata sumber._")

                    if target_para_idx is not None and doc is not None:
                        next_ieee_idx = len(st.session_state["cited_articles"]) + 1
                        cit_preview = format_in_text_citation(
                            art, style=citation_style, index=next_ieee_idx
                        )
                        if st.button(
                            f"➕ Sisipkan Sitasi {cit_preview} ke Paragraf #{target_para_idx + 1}",
                            key=f"insert_cit_{idx}",
                        ):
                            assigned_idx = _add_cited_article(art)
                            cit_text = format_in_text_citation(
                                art, style=citation_style, index=assigned_idx
                            )
                            inserted = insert_in_text_citation(
                                doc.paragraphs[target_para_idx], cit_text
                            )
                            _save_active_document(doc)
                            if inserted:
                                st.success(f"Sitasi {cit_text} berhasil disisipkan pada paragraf.")
                            else:
                                st.info(f"Sitasi {cit_text} sudah ada pada paragraf tersebut.")
                            st.rerun()

    with tab_export:
        st.subheader("Daftar Pustaka & Ekspor Dokumen Word (.docx)")
        cited_dicts = st.session_state.get("cited_articles", [])
        cited_objs = [JournalArticle.from_dict(item) for item in cited_dicts]

        if not cited_objs:
            st.info(
                "Belum ada sitasi terpasang. Gunakan Tab 3 untuk mencari dan menyisipkan "
                "referensi jurnal tahun 2021–2026."
            )
        else:
            bib_entries = build_bibliography(cited_objs, style=citation_style)
            st.markdown(f"#### Pratinjau Daftar Pustaka ({citation_style})")
            for entry in bib_entries:
                st.markdown(f"- {entry}")

            c_bib1, c_bib2 = st.columns(2)
            with c_bib1:
                if st.button(
                    "📑 Susun Daftar Pustaka ke Halaman Akhir .docx",
                    type="primary",
                    disabled=doc is None,
                    use_container_width=True,
                ):
                    count = append_bibliography_section(
                        doc,
                        bib_entries,
                        heading_text="Daftar Pustaka",
                        style=citation_style,
                        replace_existing=True,
                        add_page_break=True,
                    )
                    _save_active_document(doc)
                    st.success(f"{count} entri Daftar Pustaka berhasil disusun di halaman akhir.")
                    st.rerun()
            with c_bib2:
                if st.button("🗑️ Bersihkan Daftar Sitasi", use_container_width=True):
                    st.session_state["cited_articles"] = []
                    st.rerun()

        if doc is not None:
            st.markdown("#### Pratinjau Teks Dokumen Saat Ini")
            all_paras = extract_paragraphs(doc, min_chars=1, skip_headings=False)
            preview_text = "\n\n".join(p.text for p in all_paras)
            st.text_area(
                "Konten Dokumen Akhir",
                value=preview_text,
                height=240,
                disabled=True,
            )
            st.download_button(
                label="⬇️ Unduh Dokumen Hasil Akhir (.docx)",
                data=st.session_state["doc_bytes"],
                file_name=st.session_state["doc_name"],
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                type="primary",
                use_container_width=True,
            )


if __name__ == "__main__":
    main()
