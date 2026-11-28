"use client";

import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  FilePlus2,
  FileUp,
  Loader2,
  Plus,
  RefreshCw,
  Sparkles,
  Trash2,
  Wand2,
} from "lucide-react";
import type {
  HumanizeResponse,
  JournalArticle,
  ParagraphInfo,
  UploadedJournalItem,
} from "@/lib/types";

interface ManualJournalStudioProps {
  docLoaded: boolean;
  activeCitePara: ParagraphInfo | null;
  citationStyle: "APA" | "IEEE";
  nextCitationNumber: number;
  yearFrom: number;
  yearTo: number;
  minRelevance: number;
  intensity: "ringan" | "sedang" | "mendalam";
  humanizeMode: "ai-gateway" | "offline";
  gatewayModel: string;
  uploadedJournals: UploadedJournalItem[];
  setUploadedJournals: React.Dispatch<React.SetStateAction<UploadedJournalItem[]>>;
  selectedJournalId: string | null;
  setSelectedJournalId: React.Dispatch<React.SetStateAction<string | null>>;
  formatCitationPreview: (
    authors: string[],
    year: number,
    journal: string,
    style: "APA" | "IEEE",
    index: number
  ) => string;
  onInsertCitationOnly: (article: JournalArticle) => Promise<void>;
  onAppendParaphrasedParagraph: (text: string, article: JournalArticle) => Promise<void>;
  onNotify: (kind: "error" | "success", msg: string) => void;
}

export default function ManualJournalStudio({
  docLoaded,
  activeCitePara,
  citationStyle,
  nextCitationNumber,
  yearFrom,
  yearTo,
  minRelevance,
  intensity,
  humanizeMode,
  gatewayModel,
  uploadedJournals,
  setUploadedJournals,
  selectedJournalId,
  setSelectedJournalId,
  formatCitationPreview,
  onInsertCitationOnly,
  onAppendParaphrasedParagraph,
  onNotify,
}: ManualJournalStudioProps) {
  const [journalFiles, setJournalFiles] = useState<File[]>([]);
  const [uploading, setUploading] = useState(false);
  const [verifying, setVerifying] = useState(false);

  // Live paraphrase state for selected uploaded journal excerpt
  const [sourceExcerpt, setSourceExcerpt] = useState("");
  const [liveResult, setLiveResult] = useState<HumanizeResponse | null>(null);
  const [editedParaphrase, setEditedParaphrase] = useState("");
  const [paraphrasing, setParaphrasing] = useState(false);

  const selectedJournal =
    uploadedJournals.find((j) => j.id === selectedJournalId) ?? uploadedJournals[0] ?? null;

  useEffect(() => {
    if (!selectedJournal) return;
    const defaultExcerpt =
      selectedJournal.excerpts[0] ||
      selectedJournal.article.abstract ||
      selectedJournal.article.title;
    setSourceExcerpt(defaultExcerpt);
  }, [selectedJournal?.id]);

  // Debounced live paraphrase preview whenever sourceExcerpt or intensity changes
  useEffect(() => {
    const clean = sourceExcerpt.trim();
    if (clean.length < 15) {
      setLiveResult(null);
      setEditedParaphrase("");
      return;
    }

    let cancelled = false;
    const timer = setTimeout(async () => {
      setParaphrasing(true);
      try {
        const res = await fetch("/api/py/humanize/offline", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: clean, intensity }),
        });
        if (!res.ok) return;
        const data = (await res.json()) as HumanizeResponse;
        if (!cancelled) {
          setLiveResult(data);
          setEditedParaphrase(data.humanized_text);
        }
      } catch {
        // Silent fallback when typing rapidly
      } finally {
        if (!cancelled) setParaphrasing(false);
      }
    }, 320);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [sourceExcerpt, intensity]);

  async function handleUploadJournals(filesToUpload: File[]) {
    if (filesToUpload.length === 0) return;
    setUploading(true);
    try {
      const form = new FormData();
      filesToUpload.forEach((f) => form.append("files", f));
      form.append("claim_text", activeCitePara?.text ?? "");
      form.append("min_relevance", String(minRelevance));
      form.append("year_from", String(yearFrom));
      form.append("year_to", String(yearTo));

      const res = await fetch("/api/py/journals/upload", {
        method: "POST",
        body: form,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Gagal mengunggah jurnal.");

      const mapped: UploadedJournalItem[] = (data.items ?? []).map(
        (item: Omit<UploadedJournalItem, "id">, idx: number) => ({
          ...item,
          id: `${Date.now()}-${idx}-${Math.random().toString(36).slice(2, 7)}`,
        })
      );

      if (mapped.length === 0) {
        throw new Error("Tidak ada entri jurnal yang berhasil diekstrak dari file tersebut.");
      }

      setUploadedJournals((prev) => [...mapped, ...prev]);
      setSelectedJournalId(mapped[0].id);
      setJournalFiles([]);
      onNotify(
        "success",
        `Berhasil mengekstrak ${mapped.length} referensi jurnal manual beserta kutipan siap parafrase.`
      );
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Gagal memproses file jurnal.");
    } finally {
      setUploading(false);
    }
  }

  function handleAddEmptyManualEntry() {
    const newEntry: UploadedJournalItem = {
      id: `manual-${Date.now()}`,
      article: {
        title: "Judul Artikel Jurnal Ilmiah",
        authors: ["Andi Suryani"],
        year: 2024,
        journal: "Jurnal Pendidikan dan Teknologi",
        abstract:
          "Masukkan abstrak atau ringkasan temuan jurnal untuk diverifikasi terhadap paragraf naskah.",
        doi: "",
        url: "",
        source_channel: "Input Manual",
        volume: "",
        issue: "",
        pages: "",
        cited_by_count: 0,
        language: "id",
      },
      excerpts: [
        "Masukkan kalimat kutipan dari jurnal di kolom bawah untuk melihat pratinjau parafrase secara langsung.",
      ],
      file_format: "manual",
      warnings: [],
      source_filename: "Input Manual",
      relevance_score: 0,
      matched_terms: [],
      year_valid: true,
      is_relevant: false,
      reason: "Silakan lengkapi metadata & abstrak lalu klik Verifikasi Ulang.",
      in_text_apa: "(Suryani, 2024)",
    };
    setUploadedJournals((prev) => [newEntry, ...prev]);
    setSelectedJournalId(newEntry.id);
    onNotify("success", "Entri jurnal manual baru ditambahkan. Silakan lengkapi detailnya.");
  }

  function updateSelectedArticleField<K extends keyof JournalArticle>(
    field: K,
    value: JournalArticle[K]
  ) {
    if (!selectedJournal) return;
    setUploadedJournals((prev) =>
      prev.map((item) =>
        item.id === selectedJournal.id
          ? {
              ...item,
              article: { ...item.article, [field]: value },
            }
          : item
      )
    );
  }

  async function handleReverifySelected() {
    if (!selectedJournal) return;
    setVerifying(true);
    try {
      const res = await fetch("/api/py/journals/verify-manual", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          article: selectedJournal.article,
          claim_text: activeCitePara?.text ?? selectedJournal.article.title,
          min_relevance: minRelevance,
          year_from: yearFrom,
          year_to: yearTo,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Gagal memverifikasi jurnal.");

      setUploadedJournals((prev) =>
        prev.map((item) =>
          item.id === selectedJournal.id
            ? {
                ...item,
                article: data.article,
                relevance_score: data.relevance_score,
                matched_terms: data.matched_terms,
                year_valid: data.year_valid,
                is_relevant: data.is_relevant,
                reason: data.reason,
                in_text_apa: data.in_text_apa,
                warnings: data.year_valid
                  ? []
                  : [`Tahun ${data.article.year} di luar rentang ketat ${yearFrom}–${yearTo}.`],
              }
            : item
        )
      );
      onNotify("success", data.reason || "Metadata dan relevansi abstrak telah diverifikasi.");
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Gagal verifikasi metadata.");
    } finally {
      setVerifying(false);
    }
  }

  async function handleEnhanceWithGateway() {
    if (!sourceExcerpt.trim()) return;
    setParaphrasing(true);
    try {
      const res = await fetch("/api/humanize", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text: sourceExcerpt.trim(),
          intensity,
          mode: humanizeMode,
          model: gatewayModel,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Gagal memproses AI Gateway.");
      setLiveResult(data);
      setEditedParaphrase(data.humanized_text);
      onNotify("success", data.notes || "Parafrase AI diperbarui.");
    } catch (err) {
      onNotify("error", err instanceof Error ? err.message : "Gagal parafrase AI.");
    } finally {
      setParaphrasing(false);
    }
  }

  const citPreview = selectedJournal
    ? formatCitationPreview(
        selectedJournal.article.authors,
        selectedJournal.article.year,
        selectedJournal.article.journal,
        citationStyle,
        nextCitationNumber
      )
    : "";

  const liveCitedTextPreview = editedParaphrase.trim()
    ? /[.!?]$/.test(editedParaphrase.trim())
      ? `${editedParaphrase.trim().slice(0, -1)} ${citPreview}${editedParaphrase.trim().slice(-1)}`
      : `${editedParaphrase.trim()} ${citPreview}.`
    : "";

  return (
    <div className="space-y-5">
      {/* Upload Dropzone + Manual Add */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-2xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-bold text-slate-900">
              Upload Jurnal Manual & Pratinjau Parafrase Langsung
            </h3>
            <p className="text-xs text-slate-500">
              Unggah file jurnal milik Anda (`.pdf`, `.docx`, `.bib`, `.ris`, `.txt`) untuk
              ekstraksi sitasi otomatis dan uji parafrase langsung.
            </p>
          </div>
          <button
            type="button"
            onClick={handleAddEmptyManualEntry}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <FilePlus2 className="h-3.5 w-3.5 text-indigo-600" />
            Input Metadata Manual
          </button>
        </div>

        <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-indigo-200 bg-indigo-50/30 px-6 py-6 text-center transition hover:border-indigo-400 hover:bg-indigo-50/60">
          <FileUp className="mb-2 h-7 w-7 text-indigo-500" />
          <span className="text-sm font-semibold text-slate-800">
            Pilih file jurnal (PDF, Word `.docx`, BibTeX `.bib`, RIS `.ris`, atau `.txt`)
          </span>
          <span className="mt-1 text-xs text-slate-500">
            Metadata (Judul, Penulis, Tahun, Jurnal, DOI, Abstrak) dan kalimat kutipan diekstrak otomatis
          </span>
          <input
            type="file"
            accept=".pdf,.docx,.bib,.ris,.txt,.md"
            multiple
            className="hidden"
            onChange={(e) => {
              const picked = Array.from(e.target.files ?? []);
              setJournalFiles(picked);
              if (picked.length > 0) {
                void handleUploadJournals(picked);
              }
            }}
          />
        </label>

        {uploading && (
          <div className="flex items-center gap-2 rounded-xl bg-indigo-50 px-4 py-2.5 text-xs font-medium text-indigo-800">
            <Loader2 className="h-4 w-4 animate-spin" />
            Mengekstrak metadata jurnal, abstrak, dan kalimat kutipan...
          </div>
        )}

        {journalFiles.length > 0 && !uploading && (
          <div className="flex items-center justify-between rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs">
            <span>{journalFiles.map((f) => f.name).join(", ")}</span>
            <button
              type="button"
              onClick={() => handleUploadJournals(journalFiles)}
              className="rounded-lg bg-slate-900 px-3 py-1 font-semibold text-white"
            >
              Proses File
            </button>
          </div>
        )}
      </div>

      {/* Selected Journal Workspace: Metadata + Live Paraphrase Studio */}
      {uploadedJournals.length > 0 && selectedJournal && (
        <div className="grid gap-5 lg:grid-cols-12">
          {/* Left rail: Uploaded Journal List + Editable Metadata */}
          <div className="space-y-4 lg:col-span-5">
            <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-2xs space-y-2.5">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500">
                  Jurnal Tersimpan ({uploadedJournals.length})
                </h4>
                <button
                  type="button"
                  onClick={() => {
                    setUploadedJournals((prev) =>
                      prev.filter((item) => item.id !== selectedJournal.id)
                    );
                  }}
                  className="inline-flex items-center gap-1 text-[11px] font-semibold text-rose-600 hover:underline"
                >
                  <Trash2 className="h-3 w-3" />
                  Hapus Terpilih
                </button>
              </div>
              <div className="max-h-44 space-y-1.5 overflow-y-auto pr-1">
                {uploadedJournals.map((item) => {
                  const active = item.id === selectedJournal.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setSelectedJournalId(item.id)}
                      className={`w-full rounded-xl border p-2.5 text-left transition ${
                        active
                          ? "border-indigo-500 bg-indigo-50/70"
                          : "border-slate-200 bg-slate-50/50 hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 text-[10px] font-semibold">
                        <span className="rounded bg-white px-1.5 py-0.5 font-mono text-slate-700 ring-1 ring-slate-200">
                          {item.article.year} • {item.file_format.toUpperCase()}
                        </span>
                        <span
                          className={
                            item.year_valid ? "text-emerald-700" : "text-amber-700"
                          }
                        >
                          Skor {Math.round(item.relevance_score * 100)}%
                        </span>
                      </div>
                      <p className="mt-1 line-clamp-2 text-xs font-semibold text-slate-900">
                        {item.article.title}
                      </p>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Editable Metadata Form */}
            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-2xs space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="text-sm font-bold text-slate-900">
                  Metadata Sitasi (Dapat Disunting)
                </h4>
                <span
                  className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                    selectedJournal.year_valid
                      ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200"
                      : "bg-amber-50 text-amber-700 ring-1 ring-amber-200"
                  }`}
                >
                  {selectedJournal.year_valid ? (
                    <CheckCircle2 className="h-3 w-3" />
                  ) : (
                    <AlertTriangle className="h-3 w-3" />
                  )}
                  {selectedJournal.year_valid ? "2021–2026 Valid" : "Cek Tahun"}
                </span>
              </div>

              {selectedJournal.warnings.length > 0 && (
                <div className="rounded-xl border border-amber-200 bg-amber-50 p-2.5 text-[11px] text-amber-800">
                  {selectedJournal.warnings.map((w, idx) => (
                    <div key={idx}>• {w}</div>
                  ))}
                </div>
              )}

              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                  Judul Artikel
                </label>
                <input
                  type="text"
                  value={selectedJournal.article.title}
                  onChange={(e) => updateSelectedArticleField("title", e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                />
              </div>

              <div className="grid grid-cols-3 gap-2">
                <div className="col-span-2">
                  <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                    Penulis (pisahkan koma)
                  </label>
                  <input
                    type="text"
                    value={selectedJournal.article.authors.join(", ")}
                    onChange={(e) =>
                      updateSelectedArticleField(
                        "authors",
                        e.target.value
                          .split(",")
                          .map((s) => s.trim())
                          .filter(Boolean)
                      )
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                    Tahun
                  </label>
                  <input
                    type="number"
                    min={1990}
                    max={2030}
                    value={selectedJournal.article.year}
                    onChange={(e) =>
                      updateSelectedArticleField("year", Number(e.target.value) || 2024)
                    }
                    className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                  Nama Jurnal / Sumber
                </label>
                <input
                  type="text"
                  value={selectedJournal.article.journal}
                  onChange={(e) => updateSelectedArticleField("journal", e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                />
              </div>

              <div className="grid grid-cols-3 gap-2">
                <input
                  type="text"
                  placeholder="Vol"
                  value={selectedJournal.article.volume}
                  onChange={(e) => updateSelectedArticleField("volume", e.target.value)}
                  className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                />
                <input
                  type="text"
                  placeholder="No/Issue"
                  value={selectedJournal.article.issue}
                  onChange={(e) => updateSelectedArticleField("issue", e.target.value)}
                  className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                />
                <input
                  type="text"
                  placeholder="Hal (1-12)"
                  value={selectedJournal.article.pages}
                  onChange={(e) => updateSelectedArticleField("pages", e.target.value)}
                  className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                />
              </div>

              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                  DOI atau Tautan Jurnal
                </label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={selectedJournal.article.doi || selectedJournal.article.url}
                    onChange={(e) => {
                      updateSelectedArticleField("doi", e.target.value);
                      updateSelectedArticleField("url", e.target.value);
                    }}
                    placeholder="https://doi.org/10...."
                    className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-xs"
                  />
                  {(selectedJournal.article.doi || selectedJournal.article.url) && (
                    <a
                      href={selectedJournal.article.doi || selectedJournal.article.url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center rounded-lg border border-slate-300 px-2.5 text-slate-600 hover:bg-slate-50"
                    >
                      <ExternalLink className="h-3.5 w-3.5" />
                    </a>
                  )}
                </div>
              </div>

              <div>
                <label className="mb-1 block text-[11px] font-semibold text-slate-600">
                  Abstrak Jurnal
                </label>
                <textarea
                  rows={3}
                  value={selectedJournal.article.abstract}
                  onChange={(e) => updateSelectedArticleField("abstract", e.target.value)}
                  className="w-full rounded-lg border border-slate-300 p-2.5 text-xs leading-relaxed"
                />
              </div>

              <button
                type="button"
                disabled={verifying}
                onClick={handleReverifySelected}
                className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl border border-slate-300 bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-800 hover:bg-slate-100"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${verifying ? "animate-spin" : ""}`} />
                Verifikasi Ulang Metadata & Abstrak ({Math.round(selectedJournal.relevance_score * 100)}%)
              </button>
              <p className="text-[11px] text-slate-500">{selectedJournal.reason}</p>
            </div>
          </div>

          {/* Right column: Excerpt Picker + Live Paraphrase Preview */}
          <div className="space-y-4 rounded-2xl border border-slate-200/80 bg-white p-6 shadow-2xs lg:col-span-7">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h4 className="text-base font-bold text-slate-900">
                  Lihat Parafrase Secara Langsung + Sitasi {citPreview}
                </h4>
                <p className="text-xs text-slate-500">
                  Pilih kalimat dari jurnal atau tempel kutipan di bawah—pratinjau parafrase dan skor
                  anti-plagiat diperbarui secara langsung.
                </p>
              </div>
              <button
                type="button"
                disabled={!sourceExcerpt.trim() || paraphrasing}
                onClick={handleEnhanceWithGateway}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-700 ring-1 ring-indigo-200 hover:bg-indigo-100"
              >
                <Sparkles className="h-3.5 w-3.5" />
                Parafrase AI Gateway
              </button>
            </div>

            {selectedJournal.excerpts.length > 0 && (
              <div className="space-y-1.5">
                <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                  Kutipan Kalimat Ekstraksi dari Jurnal (Klik untuk Muat):
                </p>
                <div className="flex max-h-36 flex-col gap-1.5 overflow-y-auto pr-1">
                  {selectedJournal.excerpts.map((exc, idx) => (
                    <button
                      key={idx}
                      type="button"
                      onClick={() => setSourceExcerpt(exc)}
                      className={`rounded-xl border px-3 py-2 text-left text-xs leading-relaxed transition ${
                        sourceExcerpt === exc
                          ? "border-indigo-400 bg-indigo-50/70 text-slate-900"
                          : "border-slate-200 bg-slate-50/60 text-slate-600 hover:bg-slate-100"
                      }`}
                    >
                      {exc}
                    </button>
                  ))}
                </div>
              </div>
            )}

            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-700">
                Teks Asli / Kutipan Jurnal (Dapat Diedit atau Tempel Sendiri)
              </label>
              <textarea
                rows={3}
                value={sourceExcerpt}
                onChange={(e) => setSourceExcerpt(e.target.value)}
                placeholder="Tempel kalimat dari jurnal PDF atau abstrak untuk langsung diparafrasekan..."
                className="w-full rounded-xl border border-slate-300 bg-slate-50/60 p-3 text-xs leading-relaxed focus:border-indigo-500 focus:bg-white focus:outline-none"
              />
            </div>

            {/* Live Paraphrase Output Box */}
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Wand2 className="h-4 w-4 text-emerald-700" />
                  <span className="text-xs font-bold uppercase tracking-wider text-emerald-800">
                    Pratinjau Parafrase Langsung (Live)
                  </span>
                </div>
                {paraphrasing ? (
                  <span className="inline-flex items-center gap-1 text-[11px] text-indigo-700">
                    <Loader2 className="h-3 w-3 animate-spin" />
                    Memperbarui...
                  </span>
                ) : (
                  liveResult && (
                    <div className="flex flex-wrap gap-2 text-[11px] font-semibold">
                      <span className="rounded-md bg-white px-2 py-0.5 text-emerald-700 ring-1 ring-emerald-200">
                        Kebaruan: {liveResult.metrics.uniqueness_gain_pct}%
                      </span>
                      <span className="rounded-md bg-white px-2 py-0.5 text-slate-700 ring-1 ring-slate-200">
                        3-Gram Overlap: {liveResult.metrics.trigram_overlap_pct}%
                      </span>
                    </div>
                  )
                )}
              </div>

              <textarea
                rows={4}
                value={editedParaphrase}
                onChange={(e) => setEditedParaphrase(e.target.value)}
                placeholder="Hasil parafrase akan muncul secara otomatis di sini..."
                className="w-full rounded-xl border border-emerald-300 bg-white p-3 text-sm leading-relaxed focus:border-emerald-500 focus:outline-none"
              />

              {liveCitedTextPreview && (
                <div className="rounded-lg border border-slate-200 bg-white p-3 text-xs leading-relaxed text-slate-700">
                  <span className="font-bold text-slate-900">
                    Pratinjau Kalimat + Sitasi ({citationStyle}):{" "}
                  </span>
                  {liveCitedTextPreview}
                </div>
              )}
            </div>

            <div className="flex flex-col gap-2.5 sm:flex-row">
              <button
                type="button"
                disabled={!docLoaded || !activeCitePara}
                onClick={() => onInsertCitationOnly(selectedJournal.article)}
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-xs font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-40"
              >
                <Plus className="h-4 w-4 text-indigo-600" />
                Sisipkan Sitasi {citPreview} ke Paragraf #
                {activeCitePara ? activeCitePara.index + 1 : "-"}
              </button>
              <button
                type="button"
                disabled={!docLoaded || !editedParaphrase.trim()}
                onClick={() =>
                  onAppendParaphrasedParagraph(editedParaphrase.trim(), selectedJournal.article)
                }
                className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2.5 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-40"
              >
                <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                Tambahkan Paragraf Terparafrase + Sitasi ke .docx
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
