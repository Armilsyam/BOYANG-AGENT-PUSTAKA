# Boyang Agent Pustaka

Sistem asisten naskah akademik berbasis **Google Antigravity**, **Python**, dan **Streamlit** untuk menggabungkan dokumen Word (`.docx`), melakukan humanisasi/parafrase anti-plagiat tanpa merusak format XML Word, mencari jurnal ilmiah mutakhir **5 tahun terakhir (2021–2026)** melalui **OpenAlex** dan **OAI-PMH Indonesia**, serta menyisipkan sitasi otomatis (APA 7th / IEEE) beserta **Daftar Pustaka**.

## Fitur Utama

- **Merge & Penjaga Format XML `.docx` (`core/docx_processor.py`):**
  - Menggabungkan banyak file `.docx` menggunakan `docxcompose` dengan menjaga gaya, margin, header/footer, dan struktur dokumen induk.
  - Memodifikasi teks pada level `paragraph.runs` sehingga font, ukuran huruf, warna, dan cetak tebal/miring tetap utuh.
  - Mendukung konversi input teks manual menjadi dokumen `.docx` terstruktur dan ekspor hasil akhir.
- **Humanisasi & Pemeriksa Anti-Plagiat (`core/humanizer.py`):**
  - Parafrase akademis Bahasa Indonesia & Inggris dengan perlindungan token angka, persentase, dan sitasi *in-text*.
  - Menghitung metrik kemiripan *3-gram overlap*, *Word Jaccard*, dan *uniqueness gain*.
  - Mendukung mode lokal (offline) maupun integrasi opsional Gemini / OpenAI-compatible API.
- **Pencari Jurnal 2021–2026 (`.agents/skills/boyang-pustaka/scripts/openalex_api.py`):**
  - **OpenAlex API (`pyalex` / REST):** pencarian jurnal internasional terfilter ketat tahun `2021–2026` dengan rekonstruksi abstrak otomatis.
  - **OAI-PMH (`oai_dc`):** pengambilan metadata jurnal nasional Indonesia / OJS (dengan dukungan endpoint preset maupun URL `/oai` kustom).
- **Verifikasi Abstrak & Sitasi Otomatis (`core/verifier.py`):**
  - Mencocokkan klaim paragraf terhadap judul dan abstrak jurnal untuk menyaring referensi yang relevan saja.
  - Format sitasi *in-text* dan Daftar Pustaka otomatis dalam gaya **APA 7th** maupun **IEEE**.
- **Konfigurasi Agen Antigravity (`.agents/`):**
  - Skill utama: [`.agents/skills/boyang-pustaka/SKILL.md`](.agents/skills/boyang-pustaka/SKILL.md)
  - Custom subagent parafrase: [`.agents/agents/humanizer.md`](.agents/agents/humanizer.md)
  - Custom subagent verifikasi abstrak: [`.agents/agents/verifier.md`](.agents/agents/verifier.md)

## Struktur Proyek

```text
BOYANG-AGENT-PUSTAKA/
├── .agents/
│   ├── skills/
│   │   └── boyang-pustaka/
│   │       ├── SKILL.md
│   │       └── scripts/
│   │           └── openalex_api.py
│   └── agents/
│       ├── humanizer.md
│       └── verifier.md
├── .streamlit/
│   └── config.toml
├── core/
│   ├── __init__.py
│   ├── docx_processor.py
│   ├── humanizer.py
│   └── verifier.py
├── tests/
│   └── test_boyang_pustaka.py
├── app.py
├── requirements.txt
└── README.md
```

## Instalasi & Menjalankan Dashboard

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Jalankan Unit Test

```bash
pytest -v
```

### Jalankan Dashboard Streamlit

```bash
streamlit run app.py
```

### Penggunaan CLI Pencari Jurnal

```bash
python .agents/skills/boyang-pustaka/scripts/openalex_api.py --query "adaptive AI learning" --channel both --limit 8 --json
```
