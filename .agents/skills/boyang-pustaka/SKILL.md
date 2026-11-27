---
name: boyang-pustaka
description: Menggabungkan file Word (.docx), memarafrasekan teks agar natural anti-plagiat, serta mencari dan menyisipkan sitasi jurnal 5 tahun terakhir (2021-2026).
---

# Instruksi Kerja Boyang Agent Pustaka

Skill ini memandu alur kerja penyusunan, penyuntingan, humanisasi, dan sitasi naskah akademik berbasis dokumen Word (`.docx`) maupun teks manual.

## 1. Penjagaan Format Dokumen Word (`.docx`)

*   Selalu gunakan modul [`core/docx_processor.py`](../../../core/docx_processor.py) untuk membaca, menggabungkan, dan memodifikasi dokumen `.docx`.
*   Saat mengubah teks paragraf, modifikasi teks pada level `paragraph.runs` (mempertahankan `rPr`: font, ukuran, warna, tebal/miring, serta margin, header/footer, dan gaya dokumen asli).
*   Saat menggabungkan banyak dokumen `.docx`, gunakan `docxcompose` (`Composer`) melalui `merge_docx_documents()` agar gaya, penomoran, dan struktur XML dokumen induk tetap terjaga.

## 2. Humanisasi & Anti-Plagiat

*   Sebelum atau sesudah mencocokkan sitasi, tulis ulang kalimat/paragraf klaim menggunakan `core/humanizer.py` (atau delegasikan ke sub-agen [`humanizer-subagent`](../../agents/humanizer.md)) agar mengalir alami seperti bahasa akademis manusia dan terhindar dari plagiarisme tanpa mengubah makna ilmiahnya.
*   Periksa kemiripan teks awal vs hasil parafrase (n-gram overlap / Jaccard similarity) agar terjadi variasi struktur kalimat yang nyata namun akurat secara terminologi.

## 3. Filter Jurnal Ketat (2021–2026)

*   Hanya ambil referensi jurnal ilmiah dari rentang tahun **2021 hingga 2026**.
*   Gunakan skrip [`scripts/openalex_api.py`](./scripts/openalex_api.py):
    *   **Jalur Internasional:** OpenAlex API (`pyalex` / REST `api.openalex.org/works`) dengan filter `publication_year:2021-2026` serta rekonstruksi `abstract_inverted_index`.
    *   **Jalur Nasional Indonesia:** Protokol **OAI-PMH** (`ListRecords` dengan `from=2021-01-01` & `until=2026-12-31`, metadata `oai_dc`) ke repository jurnal OJS Indonesia / SINTA / GARUDA yang dikonfigurasi.
*   Tolak setiap artikel yang tahun terbitnya di luar rentang `2021–2026` atau tidak memiliki judul/penulis yang valid.

## 4. Validasi Relevansi Abstrak & Sitasi Otomatis

*   Cocokkan isi abstrak jurnal dengan klaim di paragraf melalui `core/verifier.py` (atau sub-agen [`verifier-subagent`](../../agents/verifier.md)).
*   Jika relevan (skor relevansi terpenuhi dan tahun terbit valid `2021–2026`), sisipkan sitasi *in-text* dalam format **APA 7th** atau **IEEE** tepat sebelum tanda baca akhir kalimat pada `paragraph.runs`.
*   Susun bagian **Daftar Pustaka** secara terurut (alfabetis untuk APA 7th, urutan kemunculan untuk IEEE) di halaman akhir dokumen.

## 5. Pengujian & Dashboard Streamlit

*   Jalankan pengujian unit sebelum deployment atau commit:
    `pytest -v`
*   Jalankan dashboard Streamlit:
    `streamlit run app.py`
