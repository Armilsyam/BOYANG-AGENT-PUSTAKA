"""
Modul humanisasi dan parafrase akademis anti-plagiat (Bahasa Indonesia & Inggris)
dengan perlindungan angka/sitasi serta dukungan opsional LLM API.
"""

from __future__ import annotations

import difflib
import os
import re
from dataclasses import dataclass
from typing import Any

import requests


@dataclass
class HumanizeResult:
    """Hasil parafrase akademis beserta metrik kemiripan anti-plagiat."""

    original_text: str
    humanized_text: str
    language: str
    engine: str
    metrics: dict[str, Any]
    notes: str = ""


_ID_MARKERS = {
    "yang", "dan", "dalam", "untuk", "dengan", "pada", "dari", "adalah",
    "penelitian", "hasil", "menunjukkan", "bahwa", "tersebut", "dapat",
    "secara", "sebagai", "melalui", "berdasarkan", "pembelajaran", "siswa",
}

_EN_MARKERS = {
    "the", "and", "that", "with", "from", "research", "results", "show",
    "shows", "demonstrates", "between", "through", "however", "therefore",
    "moreover", "study", "analysis", "students", "learning", "significant",
}

# Aturan pemetaan frasa untuk memperhalus gaya akademis tanpa merubah makna ilmiah.
_ID_PHRASE_RULES: list[tuple[str, str]] = [
    (r"\bpenelitian ini bertujuan untuk\b", "kajian ini diarahkan untuk"),
    (r"\bpenelitian ini bertujuan\b", "studi ini berfokus"),
    (r"\bhasil penelitian menunjukkan bahwa\b", "temuan empiris mengindikasikan bahwa"),
    (r"\bmenunjukkan bahwa\b", "mengindikasikan bahwa"),
    (r"\bmemiliki pengaruh yang signifikan terhadap\b", "memberikan kontribusi nyata terhadap"),
    (r"\bberpengaruh signifikan terhadap\b", "berkaitan erat dan berdampak pada"),
    (r"\bselain itu,\b", "di samping itu,"),
    (r"\bole[h]? karena itu,\b", "dengan demikian,"),
    (r"\bberdasarkan hal tersebut,\b", "mengacu pada uraian tersebut,"),
    (r"\bdigunakan untuk\b", "dimanfaatkan guna"),
    (r"\bmenggunakan metode\b", "menerapkan pendekatan"),
    (r"\bsecara signifikan\b", "secara bermakna"),
    (r"\bmeningkatkan kemampuan\b", "mendorong penguatan kapabilitas"),
    (r"\bmeningkatkan kualitas\b", "memperbaiki mutu"),
    (r"\bmerupakan salah satu\b", "menjadi bagian penting dari"),
    (r"\bhal ini disebabkan oleh\b", "kondisi tersebut dipicu oleh"),
    (r"\bsangat penting dalam\b", "berperan krusial pada"),
    (r"\bmembantu siswa dalam\b", "memfasilitasi peserta didik untuk"),
    (r"\bpara siswa\b", "peserta didik"),
    (r"\bsecara efektif\b", "secara optimal dan terukur"),
]

_ID_DEEP_RULES: list[tuple[str, str]] = [
    (r"\bdapat dilihat bahwa\b", "tampak jelas bahwa"),
    (r"\bberbagai penelitian\b", "sejumlah kajian terdahulu"),
    (r"\bsecara keseluruhan,\b", "secara komprehensif,"),
    (r"\bmengalami peningkatan\b", "menunjukkan tren kenaikan"),
    (r"\bmengalami penurunan\b", "menunjukkan kecenderungan menurun"),
    (r"\bmemberikan dampak positif\b", "menghasilkan implikasi konstruktif"),
    (r"\bsejalan dengan\b", "selaras dengan"),
    (r"\bmemiliki potensi besar\b", "menyimpan peluang strategis"),
    (r"\btantangan utama\b", "kendala mendasar"),
    (r"\bmenjadi faktor penentu\b", "berfungsi sebagai determinan utama"),
]

_EN_PHRASE_RULES: list[tuple[str, str]] = [
    (r"\bthis study aims to\b", "this investigation seeks to"),
    (r"\bthe results show that\b", "empirical evidence indicates that"),
    (r"\bdemonstrates that\b", "indicates that"),
    (r"\bhas a significant impact on\b", "exerts a measurable influence on"),
    (r"\bfurthermore,\b", "in addition,"),
    (r"\bmoreover,\b", "beyond this,"),
    (r"\btherefore,\b", "consequently,"),
    (r"\bbased on these findings,\b", "drawing from these observations,"),
    (r"\bin order to\b", "so as to"),
    (r"\bis used to\b", "serves to"),
    (r"\bplays an important role in\b", "fulfills a central function in"),
    (r"\ba large number of\b", "numerous"),
    (r"\bsignificantly improves\b", "substantially strengthens"),
    (r"\bdue to the fact that\b", "largely because"),
    (r"\bstudents\b", "learners"),
]

_EN_DEEP_RULES: list[tuple[str, str]] = [
    (r"\bprevious studies have shown\b", "prior scholarship has established"),
    (r"\bin conclusion,\b", "taken together,"),
    (r"\bstrongly suggests\b", "points convincingly toward"),
    (r"\bcan be seen that\b", "becomes evident that"),
    (r"\beffectively enhances\b", "meaningfully elevates"),
]


def detect_language(text: str) -> str:
    """Deteksi bahasa dominan teks ('id' atau 'en')."""
    tokens = re.findall(r"[a-zA-Z]+", text.lower())
    if not tokens:
        return "id"
    id_hits = sum(1 for t in tokens if t in _ID_MARKERS)
    en_hits = sum(1 for t in tokens if t in _EN_MARKERS)
    return "en" if en_hits > id_hits else "id"


def _protect_tokens(text: str) -> tuple[str, dict[str, str]]:
    """Lindungi sitasi (Author, 2024), [1], angka, dan persentase selama parafrase."""
    placeholders: dict[str, str] = {}
    counter = 0

    def _stash(match: re.Match[str]) -> str:
        nonlocal counter
        key = f"__PROTECTED_{counter}__"
        placeholders[key] = match.group(0)
        counter += 1
        return key

    # Lindungi sitasi dalam kurung (mis. (Suryani & Pratama, 2024)) dan kurung siku ([1], [1-3])
    protected = re.sub(
        r"\([A-Z][A-Za-z\s.&,\-']+?\b20\d{2}[a-z]?\)",
        _stash,
        text,
    )
    protected = re.sub(r"\[\d+(?:\s*[-,]\s*\d+)*\]", _stash, protected)
    # Lindungi angka desimal/persen/tahun berdiri sendiri
    protected = re.sub(r"\b\d+(?:[.,]\d+)?%?", _stash, protected)
    return protected, placeholders


def _restore_tokens(text: str, placeholders: dict[str, str]) -> str:
    """Kembalikan seluruh token sitasi dan angka yang sebelumnya dilindungi."""
    restored = text
    for key, value in placeholders.items():
        restored = restored.replace(key, value)
    return restored


def _preserve_case_replace(text: str, pattern: str, replacement: str) -> str:
    """Ganti pola regex dengan mempertahankan kapitalisasi huruf pertama jika awal kalimat."""

    def _repl(match: re.Match[str]) -> str:
        matched = match.group(0)
        if matched and matched[0].isupper():
            return replacement[0].upper() + replacement[1:]
        return replacement

    return re.sub(pattern, _repl, text, flags=re.IGNORECASE)


def _split_sentences(text: str) -> list[str]:
    """Pecah paragraf menjadi kalimat utuh tanpa merusak singkatan umum."""
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9_\"'(])", cleaned)
    return [p.strip() for p in parts if p.strip()]


def _restructure_sentence(sentence: str, language: str, intensity: str) -> str:
    """Lakukan variasi struktur kalimat ringan-sedang secara deterministik."""
    if intensity == "ringan":
        return sentence

    if language == "id":
        # Contoh: "X dapat meningkatkan Y secara signifikan." -> variasi klausa depan
        m_cause = re.match(
            r"^([A-Z][^,]{12,70})\s+karena\s+([^.!?]{12,90})([.!?])$",
            sentence,
        )
        if m_cause:
            effect, cause, punct = m_cause.groups()
            effect_lower = effect[0].lower() + effect[1:]
            cause_cap = cause[0].upper() + cause[1:]
            return f"Mengingat {cause_cap.lower()}, {effect_lower}{punct}"

        # Variasi pembuka kalimat dengan "Dalam konteks ini," untuk kalimat kedua/ketiga panjang
        if intensity == "mendalam" and re.match(
            r"^Penggunaan\s+([^,]{6,50})\s+(mampu|dapat)\s+(.+)$",
            sentence,
        ):
            m_use = re.match(
                r"^Penggunaan\s+([^,]{6,50})\s+(mampu|dapat)\s+(.+)$",
                sentence,
            )
            if m_use:
                subj, modal, rest = m_use.groups()
                return f"Melalui pemanfaatan {subj}, hal tersebut {modal} {rest}"
    else:
        m_cause = re.match(
            r"^([A-Z][^,]{12,70})\s+because\s+([^.!?]{12,90})([.!?])$",
            sentence,
        )
        if m_cause:
            effect, cause, punct = m_cause.groups()
            effect_lower = effect[0].lower() + effect[1:]
            return f"Given that {cause}, {effect_lower}{punct}"

    return sentence


def _humanize_offline(text: str, language: str, intensity: str) -> str:
    """Jalankan parafrase akademis berbasis aturan tanpa bergantung pada API eksternal."""
    protected, stash = _protect_tokens(text)
    rules = list(_ID_PHRASE_RULES if language == "id" else _EN_PHRASE_RULES)
    if intensity in ("sedang", "mendalam"):
        rules.extend(_ID_DEEP_RULES if language == "id" else _EN_DEEP_RULES)

    sentences = _split_sentences(protected)
    rewritten_sentences: list[str] = []
    for sent in sentences:
        current = sent
        for pattern, replacement in rules:
            current = _preserve_case_replace(current, pattern, replacement)
        current = _restructure_sentence(current, language=language, intensity=intensity)
        if current and current[0].islower():
            current = current[0].upper() + current[1:]
        rewritten_sentences.append(current)

    joined = " ".join(rewritten_sentences)
    joined = re.sub(r"\s+([,.;:!?])", r"\1", joined)
    joined = re.sub(r"\s{2,}", " ", joined).strip()
    return _restore_tokens(joined, stash)


def _humanize_with_gemini(
    text: str, language: str, intensity: str, api_key: str, model: str
) -> str:
    """Panggil Gemini REST API untuk parafrase akademis bila API key tersedia."""
    lang_label = "Bahasa Indonesia akademis baku" if language == "id" else "formal academic English"
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        f"?key={api_key.strip()}"
    )
    prompt = (
        f"Anda adalah editor naskah ilmiah. Tulis ulang paragraf berikut dalam {lang_label} "
        f"dengan tingkat parafrase '{intensity}' agar mengalir alami seperti tulisan manusia "
        "dan terhindar dari plagiarisme. JANGAN mengubah makna ilmiah, angka statistik, nama metode, "
        "maupun sitasi in-text seperti (Penulis, 2024) atau [1]. Kembalikan HANYA teks paragraf hasil "
        "parafrase tanpa penjelasan tambahan.\n\nParagraf:\n"
        f"{text}"
    )
    resp = requests.post(
        url,
        json={"contents": [{"parts": [{"text": prompt}]}]},
        timeout=25,
    )
    resp.raise_for_status()
    data = resp.json()
    candidates = data.get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
    output = "".join(str(p.get("text", "")) for p in parts).strip()
    if not output:
        raise ValueError("Respons Gemini kosong.")
    return output


def _humanize_with_openai_compatible(
    text: str,
    language: str,
    intensity: str,
    api_key: str,
    base_url: str,
    model: str,
) -> str:
    """Panggil endpoint kompatibel OpenAI untuk parafrase akademis."""
    lang_label = "Bahasa Indonesia akademis baku" if language == "id" else "formal academic English"
    endpoint = base_url.rstrip("/") + "/chat/completions"
    prompt = (
        f"Parafrasekan paragraf ilmiah berikut dalam {lang_label} (intensitas: {intensity}) "
        "agar natural, non-plagiat, serta mempertahankan seluruh angka, fakta ilmiah, dan sitasi. "
        "Keluarkan hanya paragraf hasil revisi.\n\n"
        f"{text}"
    )
    resp = requests.post(
        endpoint,
        headers={
            "Authorization": f"Bearer {api_key.strip()}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.4,
        },
        timeout=25,
    )
    resp.raise_for_status()
    data = resp.json()
    choices = data.get("choices") or []
    content = ((choices[0].get("message") or {}).get("content") or "").strip() if choices else ""
    if not content:
        raise ValueError("Respons API LLM kosong.")
    return content


def compute_similarity_metrics(original_text: str, rewritten_text: str) -> dict[str, Any]:
    """
    Hitung metrik kemiripan anti-plagiat antara teks asli dan hasil parafrase:
    - word_jaccard_pct: kesamaan kosakata kata (%)
    - trigram_overlap_pct: kesamaan frasa 3-kata (shingle 3-gram %)
    - sequence_similarity_pct: rasio SequenceMatcher (%)
    - uniqueness_gain_pct: estimasi kebaruan struktur frasa (100 - trigram_overlap_pct)
    - preserved_numbers_ok: apakah seluruh angka/persen asli tetap utuh
    """
    words_a = re.findall(r"[a-zA-Z0-9\u00C0-\u024F]+", original_text.lower())
    words_b = re.findall(r"[a-zA-Z0-9\u00C0-\u024F]+", rewritten_text.lower())

    set_a, set_b = set(words_a), set(words_b)
    word_jaccard = (len(set_a & set_b) / len(set_a | set_b) * 100.0) if (set_a | set_b) else 0.0

    trigrams_a = {tuple(words_a[i : i + 3]) for i in range(max(0, len(words_a) - 2))}
    trigrams_b = {tuple(words_b[i : i + 3]) for i in range(max(0, len(words_b) - 2))}
    if trigrams_a and trigrams_b:
        trigram_overlap = len(trigrams_a & trigrams_b) / len(trigrams_a) * 100.0
    elif words_a and words_b:
        trigram_overlap = word_jaccard
    else:
        trigram_overlap = 0.0

    seq_sim = difflib.SequenceMatcher(None, original_text.lower(), rewritten_text.lower()).ratio() * 100.0

    nums_a = re.findall(r"\b\d+(?:[.,]\d+)?%?", original_text)
    nums_b = re.findall(r"\b\d+(?:[.,]\d+)?%?", rewritten_text)
    preserved_numbers_ok = all(n in nums_b for n in nums_a)

    return {
        "word_jaccard_pct": round(word_jaccard, 1),
        "trigram_overlap_pct": round(trigram_overlap, 1),
        "sequence_similarity_pct": round(seq_sim, 1),
        "uniqueness_gain_pct": round(max(0.0, 100.0 - trigram_overlap), 1),
        "preserved_numbers_ok": preserved_numbers_ok,
    }


def humanize_paragraph(
    text: str,
    intensity: str = "sedang",
    language: str | None = None,
    llm_provider: str = "offline",
    api_key: str | None = None,
    llm_model: str | None = None,
    openai_base_url: str = "https://api.openai.com/v1",
) -> HumanizeResult:
    """
    Parafrasekan paragraf akademis menjadi bahasa alami anti-plagiat.
    Mendukung mode offline otomatis dan mode LLM opsional (Gemini / OpenAI-compatible).
    """
    clean_input = re.sub(r"\s+", " ", text).strip()
    if not clean_input:
        return HumanizeResult(
            original_text="",
            humanized_text="",
            language=language or "id",
            engine="offline",
            metrics=compute_similarity_metrics("", ""),
            notes="Teks kosong.",
        )

    lang = (language or detect_language(clean_input)).lower()
    level = intensity.lower().strip()
    if level not in ("ringan", "sedang", "mendalam"):
        level = "sedang"

    provider = llm_provider.lower().strip()
    resolved_key = (
        (api_key or "").strip()
        or (os.environ.get("GEMINI_API_KEY", "") if provider == "gemini" else "")
        or (os.environ.get("OPENAI_API_KEY", "") if provider == "openai" else "")
    )

    rewritten = ""
    used_engine = "offline-academic-rules"
    notes = "Diproses dengan mesin parafrase akademis lokal (tanpa ketergantungan API)."

    if provider == "gemini" and resolved_key:
        try:
            rewritten = _humanize_with_gemini(
                clean_input,
                language=lang,
                intensity=level,
                api_key=resolved_key,
                model=llm_model or "gemini-2.5-flash",
            )
            used_engine = f"gemini:{llm_model or 'gemini-2.5-flash'}"
            notes = "Diproses menggunakan Gemini API dengan penjagaan sitasi & angka."
        except Exception as exc:
            notes = f"Fallback ke mesin lokal (Gemini gagal: {exc})."
    elif provider == "openai" and resolved_key:
        try:
            rewritten = _humanize_with_openai_compatible(
                clean_input,
                language=lang,
                intensity=level,
                api_key=resolved_key,
                base_url=openai_base_url,
                model=llm_model or "gpt-4o-mini",
            )
            used_engine = f"openai:{llm_model or 'gpt-4o-mini'}"
            notes = "Diproses menggunakan endpoint OpenAI-compatible."
        except Exception as exc:
            notes = f"Fallback ke mesin lokal (API LLM gagal: {exc})."

    if not rewritten:
        rewritten = _humanize_offline(clean_input, language=lang, intensity=level)

    metrics = compute_similarity_metrics(clean_input, rewritten)
    return HumanizeResult(
        original_text=clean_input,
        humanized_text=rewritten,
        language=lang,
        engine=used_engine,
        metrics=metrics,
        notes=notes,
    )
