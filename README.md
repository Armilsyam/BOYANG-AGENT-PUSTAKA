# Boyang Agent Pustaka

Platform asisten naskah akademik profesional berbasis **Next.js + Tailwind CSS**, **FastAPI Python (Vercel Services)**, **Vercel AI Gateway**, dan **Google Antigravity** untuk menggabungkan dokumen Word (`.docx`), melakukan humanisasi/parafrase anti-plagiat tanpa merusak format XML Word, mencari jurnal ilmiah mutakhir **5 tahun terakhir (2021–2026)** melalui **OpenAlex** dan **OAI-PMH Indonesia**, serta menyisipkan sitasi otomatis (APA 7th / IEEE) beserta **Daftar Pustaka**.

## Arsitektur Produksi (Vercel Services & Lokal)

- **Frontend Web Profesional (`frontend/`):** Next.js App Router (`TypeScript` + `Tailwind CSS`) dengan alur kerja 4 tahap (Upload & Merge `.docx`, Humanisasi Anti-Plagiat, Riset Jurnal 2021–2026, Ekspor `.docx`) dan route `/api/humanize` yang terhubung ke **Vercel AI Gateway** (autentikasi otomatis via `VERCEL_OIDC_TOKEN` / `AI_GATEWAY_API_KEY`, lengkap dengan fallback otomatis ke mesin akademis lokal dan Custom Metrics `@vercel/functions`).
- **Backend Python (`backend/`):** FastAPI (`main.py`) pada Vercel Fluid Compute Python 3.12–3.14 (`/api/py/*`) yang menjalankan mesin inti `backend/boyang_engine/`:
  - `docx_processor.py` — merge multi-`.docx` (`docxcompose`), penjagaan XML `paragraph.runs`, penyisipan sitasi *in-text*, dan penyusunan **Daftar Pustaka**.
  - `humanizer.py` — parafrase akademis lokal (Bahasa Indonesia & Inggris), perlindungan token angka/sitasi, serta perhitungan kemiripan *3-gram overlap* & *Word Jaccard*.
  - `openalex_api.py` — pencarian jurnal terfilter ketat tahun `2021–2026` via OpenAlex API dan harvester **OAI-PMH** (`oai_dc`) ke portal OJS Indonesia (`UGM`, `IPB`, `UNAIR`, `UNDIP`, `ITB`, `UNM`, atau URL kustom).
  - `verifier.py` — validasi relevansi klaim paragraf terhadap abstrak jurnal serta pemformatan **APA 7th** & **IEEE**.
- **Dashboard Lokal Streamlit (`app.py`):** Tetap tersedia untuk eksekusi lokal cepat (`streamlit run app.py`) dengan berbagi mesin yang sama via wrapper `core/`.
- **Konfigurasi Agen Antigravity (`.agents/`):**
  - Skill utama: [`.agents/skills/boyang-pustaka/SKILL.md`](.agents/skills/boyang-pustaka/SKILL.md)
  - Custom subagent parafrase: [`.agents/agents/humanizer.md`](.agents/agents/humanizer.md)
  - Custom subagent verifikasi abstrak: [`.agents/agents/verifier.md`](.agents/agents/verifier.md)

## Menjalankan Pengujian & Pengembangan Lokal

### 1. Jalankan Seluruh Unit & Integration Test Python (`pytest`)

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r backend/requirements.txt
pytest -v
```

### 2. Jalankan Mode Full-Stack (Next.js + FastAPI)

Terminal 1 (FastAPI Backend):

```bash
cd backend
uvicorn main:app --reload --port 8000
```

Terminal 2 (Next.js Frontend):

```bash
cd frontend
npm install
npm run dev
```

### 3. Jalankan Dashboard Streamlit Lokal

```bash
streamlit run app.py
```

### 4. Penggunaan CLI Pencari Jurnal

```bash
python .agents/skills/boyang-pustaka/scripts/openalex_api.py --query "pembelajaran adaptif" --channel both --limit 8 --json
```
