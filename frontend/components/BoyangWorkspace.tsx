"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  BookOpen,
  CheckCircle2,
  ChevronRight,
  Download,
  ExternalLink,
  FileText,
  FileUp,
  Globe,
  Layers,
  Loader2,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
  Wand2,
} from "lucide-react";
import ManualJournalStudio from "@/components/ManualJournalStudio";
import type {
  AttachedCitation,
  DocumentState,
  HumanizeResponse,
  JournalArticle,
  UploadedJournalItem,
  VerifiedJournalItem,
} from "@/lib/types";

const SAMPLE_DRAFT_TEXT =
  "Penerapan kecerdasan buatan dalam pembelajaran adaptif membantu siswa dalam memahami " +
  "konsep kompleks secara efektif. Penelitian ini bertujuan untuk mengevaluasi dampak " +
  "umpan balik otomatis terhadap hasil belajar mahasiswa perguruan tinggi.\n\n" +
  "Selain itu, integrasi model bahasa besar pada sistem manajemen pustaka digunakan untuk " +
  "mempercepat verifikasi referensi ilmiah. Berdasarkan hal tersebut, validasi abstrak " +
  "jurnal mutakhir menjadi sangat penting dalam menjaga integritas akademik.";

const AI_GATEWAY_MODELS = [
  { id: "google/gemini-2.5-flash", label: "Gemini 2.5 Flash (AI Gateway)" },
  { id: "google/gemini-2.5-flash-lite", label: "Gemini 2.5 Flash Lite (Cepat)" },
  { id: "openai/gpt-4.1-mini", label: "GPT-4.1 mini (AI Gateway)" },
];

type StageKey = "document" | "humanize" | "citations" | "export";

function formatCitationClientPreview(
  authors: string[],
  year: number,
  journal: string,
  style: "APA" | "IEEE",
  index: number
): string {
  if (style === "IEEE") return `[${index}]`;
  if (!authors.length) {
    const lead = journal.split(" ")[0] || "Anonim";
    return `(${lead}, ${year})`;
  }
  const surname = (name: string) => {
    const clean = name
      .replace(/(?:^|[\s,])(?:Prof|Dr|Ir|S\.Pd|M\.Pd|M\.Kom|M\.Si|Ph\.?D)\.?(?=$|[\s,])/gi, " ")
      .trim();
    if (clean.includes(",")) return clean.split(",")[0].trim() || "Anonim";
    const parts = clean.split(/\s+/);
    return parts[parts.length - 1] || "Anonim";
  };
  if (authors.length === 1) return `(${surname(authors[0])}, ${year})`;
  if (authors.length === 2) return `(${surname(authors[0])} & ${surname(authors[1])}, ${year})`;
  return `(${surname(authors[0])} et al., ${year})`;
}

export default function BoyangWorkspace() {
  const [activeStage, setActiveStage] = useState<StageKey>("document");
  const [backendStatus, setBackendStatus] = useState<"checking" | "ready" | "error">("checking");
  const [oaiPresets, setOaiPresets] = useState<Record<string, string>>({});

  // Document & edit state
  const [docState, setDocState] = useState<DocumentState | null>(null);
  const [inputMode, setInputMode] = useState<"upload" | "manual">("upload");
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [addPageBreaks, setAddPageBreaks] = useState(true);
  const [manualTitle, setManualTitle] = useState("Naskah Kajian Ilmiah");
  const [manualText, setManualText] = useState(SAMPLE_DRAFT_TEXT);
  const [manualFont, setManualFont] = useState("Times New Roman");
  const [manualSize, setManualSize] = useState(12);

  // Citation & journal settings
  const [citationStyle, setCitationStyle] = useState<"APA" | "IEEE">("APA");
  const [yearFrom, setYearFrom] = useState(2021);
  const [yearTo, setYearTo] = useState(2026);
  const [journalSourceTab, setJournalSourceTab] = useState<"manual" | "online">("manual");
  const [searchChannel, setSearchChannel] = useState<"openalex" | "oai_pmh" | "both">("both");
  const [minRelevance, setMinRelevance] = useState(0.15);
  const [selectedOaiKeys, setSelectedOaiKeys] = useState<string[]>([]);
  const [customOaiUrl, setCustomOaiUrl] = useState("");
  const [oaiTestResult, setOaiTestResult] = useState<string | null>(null);

  // Humanizer state (with live real-time preview)
  const [humanizeMode, setHumanizeMode] = useState<"ai-gateway" | "offline">("ai-gateway");
  const [gatewayModel, setGatewayModel] = useState("google/gemini-2.5-flash");
  const [intensity, setIntensity] = useState<"ringan" | "sedang" | "mendalam">("sedang");
  const [selectedParaIdx, setSelectedParaIdx] = useState<number>(0);
  const [liveAutoParaphrase, setLiveAutoParaphrase] = useState(true);
  const [liveDraftText, setLiveDraftText] = useState("");
  const [humanizePreview, setHumanizePreview] = useState<HumanizeResponse | null>(null);
  const [editedParaphrase, setEditedParaphrase] = useState("");

  // Search, uploaded journals & citation attachment state
  const [citeParaIdx, setCiteParaIdx] = useState<number>(0);
  const [customQuery, setCustomQuery] = useState("");
  const [searchResults, setSearchResults] = useState<VerifiedJournalItem[]>([]);
  const [searchWarnings, setSearchWarnings] = useState<string[]>([]);
  const [uploadedJournals, setUploadedJournals] = useState<UploadedJournalItem[]>([]);
  const [selectedUploadedId, setSelectedUploadedId] = useState<string | null>(null);
  const [attachedCitations, setAttachedCitations] = useState<AttachedCitation[]>([]);
  const [bibliographyEntries, setBibliographyEntries] = useState<string[]>([]);

  // Feedback & loading flags
  const [busyMessage, setBusyMessage] = useState<string | null>(null);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [successBanner, setSuccessBanner] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetch("/api/py/health")
      .then(async (res) => {
        if (!res.ok) throw new Error("Backend tidak merespons");
        return res.json();
      })
      .then((data) => {
        if (!active) return;
        setBackendStatus("ready");
        const presets = (data.oai_presets ?? {}) as Record<string, string>;
        setOaiPresets(presets);
        setSelectedOaiKeys(Object.keys(presets).slice(0, 2));
      })
      .catch(() => {
        if (!active) return;
        setBackendStatus("error");
      });
    return () => {
      active = false;
    };
  }, []);

  const bodyParagraphs = useMemo(
    () => (docState?.paragraphs ?? []).filter((p) => !p.is_heading && p.text.trim().length >= 15),
    [docState]
  );

  useEffect(() => {
    if (bodyParagraphs.length > 0) {
      if (!bodyParagraphs.some((p) => p.index === selectedParaIdx)) {
        setSelectedParaIdx(bodyParagraphs[0].index);
      }
      if (!bodyParagraphs.some((p) => p.index === citeParaIdx)) {
        setCiteParaIdx(bodyParagraphs[0].index);
      }
    }
  }, [bodyParagraphs, selectedParaIdx, citeParaIdx]);

  const activeHumanizePara = bodyParagraphs.find((p) => p.index === selectedParaIdx) ?? null;
  const activeCitePara = bodyParagraphs.find((p) => p.index === citeParaIdx) ?? null;

  // Sync live draft text whenever target paragraph changes
  useEffect(() => {
    if (activeHumanizePara) {
      setLiveDraftText(activeHumanizePara.text);
    }
  }, [activeHumanizePara?.index, activeHumanizePara?.text]);

  // Live auto-paraphrase preview in Stage 2
  useEffect(() => {
    if (!liveAutoParaphrase || activeStage !== "humanize") return;
    const text = liveDraftText.trim();
    if (text.length < 15) return;

    let cancelled = false;
    const timer = setTimeout(async () => {
      try {
        const res = await fetch("/api/py/humanize/offline", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text, intensity }),
        });
        if (!res.ok) return;
        const data = (await res.json()) as HumanizeResponse;
        if (!cancelled) {
          setHumanizePreview(data);
          setEditedParaphrase(data.humanized_text);
        }
      } catch {
        // Silent background preview
      }
    }, 320);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [liveAutoParaphrase, activeStage, liveDraftText, intensity]);

  function clearAlerts() {
    setErrorBanner(null);
    setSuccessBanner(null);
  }

  function handleNotify(kind: "error" | "success", msg: string) {
    clearAlerts();
    if (kind === "error") setErrorBanner(msg);
    else setSuccessBanner(msg);
  }

  async function handleUploadMerge() {
    if (selectedFiles.length === 0) return;
    clearAlerts();
    setBusyMessage("Menggabungkan dokumen .docx dengan menjaga struktur XML...");
    try {
      const form = new FormData();
      selectedFiles.forEach((f) => form.append("files", f));
      form.append("add_page_breaks", String(addPageBreaks));

      const res = await fetch("/api/py/docx/merge", { method: "POST", body: form });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Gagal menggabungkan dokumen.");
      setDocState(data);
      setAttachedCitations([]);
      setBibliographyEntries([]);
      setSuccessBanner(
        `Berhasil menggabungkan ${selectedFiles.length} file .docx (Font dominan: ${data.dominant_font} ${data.dominant_size_pt}pt).`
      );
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Gagal memproses file.");
    } finally {
      setBusyMessage(null);
    }
  }

  async function handleCreateFromText(customSample?: { title: string; text: string }) {
    clearAlerts();
    setBusyMessage("Menyusun dokumen .docx berstandar akademik...");
    try {
      const res = await fetch("/api/py/docx/from-text", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: customSample?.title ?? manualTitle,
          text: customSample?.text ?? manualText,
          font_name: manualFont,
          font_size_pt: manualSize,
          filename: customSample ? "contoh_naskah_boyang.docx" : "naskah_boyang_pustaka.docx",
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Gagal membuat dokumen .docx.");
      setDocState(data);
      setAttachedCitations([]);
      setBibliographyEntries([]);
      setSuccessBanner("Dokumen .docx siap diproses di tahap humanisasi dan sitasi.");
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Gagal membuat dokumen.");
    } finally {
      setBusyMessage(null);
    }
  }

  async function handleHumanizeSingle() {
    const sourceText = liveDraftText.trim() || activeHumanizePara?.text || "";
    if (!sourceText) return;
    clearAlerts();
    setBusyMessage(
      humanizeMode === "ai-gateway"
        ? `Memarafrasekan via Vercel AI Gateway (${gatewayModel})...`
        : "Memarafrasekan dengan mesin akademis lokal..."
    );
    try {
      const res = await fetch("/api/humanize", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text: sourceText,
          intensity,
          mode: humanizeMode,
          model: gatewayModel,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || "Gagal melakukan parafrase.");
      setHumanizePreview(data);
      setEditedParaphrase(data.humanized_text);
      setSuccessBanner(data.notes || "Parafrase selesai.");
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Gagal humanisasi paragraf.");
    } finally {
      setBusyMessage(null);
    }
  }

  async function handleApplyParaphraseToDoc(updates: { index: number; text: string }[]) {
    if (!docState || updates.length === 0) return;
    clearAlerts();
    setBusyMessage("Menerapkan pembaruan ke level paragraph.runs XML...");
    try {
      const res = await fetch("/api/py/docx/apply-export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          doc_base64: docState.doc_base64,
          paragraph_updates: updates,
          citations: [],
          new_paragraphs: [],
          cited_articles: attachedCitations.map((c) => c.article),
          style: citationStyle,
          append_bibliography: false,
          filename: docState.filename,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Gagal memperbarui dokumen.");
      setDocState(data);
      setSuccessBanner(
        `Berhasil memperbarui ${updates.length} paragraf dengan menjaga font, ukuran, dan gaya Word asli.`
      );
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Gagal menyimpan perubahan.");
    } finally {
      setBusyMessage(null);
    }
  }

  async function handleHumanizeAll() {
    if (!docState || bodyParagraphs.length === 0) return;
    clearAlerts();
    setBusyMessage(`Memproses humanisasi ${bodyParagraphs.length} paragraf secara berurutan...`);
    try {
      const updates: { index: number; text: string }[] = [];
      for (const p of bodyParagraphs) {
        const res = await fetch("/api/humanize", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            text: p.text,
            intensity,
            mode: humanizeMode,
            model: gatewayModel,
          }),
        });
        const data = await res.json();
        if (res.ok && data.humanized_text) {
          updates.push({ index: p.index, text: data.humanized_text });
        }
      }
      await handleApplyParaphraseToDoc(updates);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Gagal batch humanisasi.");
      setBusyMessage(null);
    }
  }

  async function handleSearchJournals() {
    clearAlerts();
    const claim = activeCitePara?.text ?? customQuery;
    if (!claim.trim() && !customQuery.trim()) {
      setErrorBanner("Pilih paragraf atau masukkan kata kunci pencarian terlebih dahulu.");
      return;
    }
    setBusyMessage("Mencari jurnal 2021–2026 (OpenAlex / OAI-PMH Indonesia) & memvalidasi abstrak...");
    try {
      const endpoints = selectedOaiKeys.map((k) => oaiPresets[k]).filter(Boolean);
      if (customOaiUrl.trim()) endpoints.unshift(customOaiUrl.trim());

      const res = await fetch("/api/py/journals/search", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query: customQuery.trim(),
          claim_text: claim,
          channel: searchChannel,
          limit: 8,
          year_from: yearFrom,
          year_to: yearTo,
          min_relevance: minRelevance,
          oai_endpoints: endpoints.length > 0 ? endpoints : null,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Pencarian jurnal gagal.");
      setSearchResults(data.results ?? []);
      setSearchWarnings(data.warnings ?? []);
      setSuccessBanner(`Ditemukan ${data.count ?? 0} kandidat artikel terfilter tahun 2021–2026.`);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Gagal mencari jurnal.");
    } finally {
      setBusyMessage(null);
    }
  }

  async function handleTestOaiEndpoint() {
    const target =
      customOaiUrl.trim() || (selectedOaiKeys[0] ? oaiPresets[selectedOaiKeys[0]] : "");
    if (!target) return;
    setOaiTestResult("Menguji koneksi...");
    try {
      const res = await fetch("/api/py/oai/identify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ base_url: target }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Endpoint gagal merespons.");
      setOaiTestResult(`Terhubung: ${data.repositoryName || target}`);
    } catch (err) {
      setOaiTestResult(err instanceof Error ? err.message : "Gagal terhubung.");
    }
  }

  async function handleInsertCitation(article: JournalArticle) {
    if (!docState || !activeCitePara) return;
    clearAlerts();
    setBusyMessage("Menyisipkan sitasi in-text & memperbarui Daftar Pustaka...");
    try {
      const nextAttached = [...attachedCitations, { paragraph_index: activeCitePara.index, article }];
      const res = await fetch("/api/py/docx/apply-export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          doc_base64: docState.doc_base64,
          paragraph_updates: [],
          citations: [{ paragraph_index: activeCitePara.index, article }],
          new_paragraphs: [],
          cited_articles: nextAttached.map((c) => c.article),
          style: citationStyle,
          append_bibliography: false,
          filename: docState.filename,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Gagal menyisipkan sitasi.");
      setDocState(data);
      setAttachedCitations(nextAttached);
      setBibliographyEntries(data.bibliography_entries ?? []);
      setSuccessBanner(`Sitasi dari ${article.year} berhasil disisipkan ke Paragraf #${activeCitePara.index + 1}.`);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Gagal menyisipkan sitasi.");
    } finally {
      setBusyMessage(null);
    }
  }

  async function handleAppendParaphrasedParagraph(text: string, article: JournalArticle) {
    if (!docState || !text.trim()) return;
    clearAlerts();
    setBusyMessage("Menambahkan paragraf terparafrase beserta sitasi ke dokumen Word...");
    try {
      const newIdxEstimate = docState.paragraphs.length;
      const nextAttached = [...attachedCitations, { paragraph_index: newIdxEstimate, article }];
      const res = await fetch("/api/py/docx/apply-export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          doc_base64: docState.doc_base64,
          paragraph_updates: [],
          citations: [],
          new_paragraphs: [{ text: text.trim(), article }],
          cited_articles: nextAttached.map((c) => c.article),
          style: citationStyle,
          append_bibliography: false,
          filename: docState.filename,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Gagal menambahkan paragraf terparafrase.");
      setDocState(data);
      setAttachedCitations(nextAttached);
      setBibliographyEntries(data.bibliography_entries ?? []);
      setSuccessBanner("Paragraf hasil parafrase + sitasi berhasil ditambahkan ke dokumen Word (.docx).");
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Gagal menambahkan paragraf.");
    } finally {
      setBusyMessage(null);
    }
  }

  function handleSendOnlineArticleToLiveParaphrase(item: VerifiedJournalItem) {
    const rawText = item.article.abstract || item.article.title;
    const sentences = rawText
      .split(/(?<=[.!?])\s+/)
      .map((s) => s.trim())
      .filter((s) => s.length >= 35)
      .slice(0, 6);
    const id = `online-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    const uploadedItem: UploadedJournalItem = {
      ...item,
      id,
      excerpts: sentences.length > 0 ? sentences : [rawText],
      file_format: item.article.source_channel,
      warnings: item.year_valid ? [] : [`Tahun ${item.article.year} di luar 2021–2026.`],
      source_filename: item.article.journal,
    };
    setUploadedJournals((prev) => [uploadedItem, ...prev]);
    setSelectedUploadedId(id);
    setJournalSourceTab("manual");
    setSuccessBanner("Artikel dimuat ke Studio Parafrase Langsung & Sitasi.");
  }

  async function handleBuildAndDownload(downloadNow: boolean) {
    if (!docState) return;
    clearAlerts();
    setBusyMessage(
      downloadNow
        ? "Menyiapkan file Word (.docx) hasil akhir untuk diunduh..."
        : "Menyusun Daftar Pustaka di halaman akhir dokumen..."
    );
    try {
      const endpoint = downloadNow ? "/api/py/docx/download" : "/api/py/docx/apply-export";
      const res = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          doc_base64: docState.doc_base64,
          paragraph_updates: [],
          citations: [],
          new_paragraphs: [],
          cited_articles: attachedCitations.map((c) => c.article),
          style: citationStyle,
          append_bibliography: attachedCitations.length > 0,
          filename: docState.filename,
        }),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || "Gagal memproses ekspor dokumen.");
      }

      if (downloadNow) {
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const anchor = document.createElement("a");
        anchor.href = url;
        anchor.download = docState.filename || "boyang_agent_pustaka_hasil.docx";
        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();
        URL.revokeObjectURL(url);
        setSuccessBanner("File Word (.docx) berhasil diunduh dengan format XML terjaga.");
      } else {
        const data = await res.json();
        setDocState(data);
        setBibliographyEntries(data.bibliography_entries ?? []);
        setSuccessBanner("Daftar Pustaka berhasil disusun di halaman akhir dokumen.");
      }
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : "Gagal ekspor .docx.");
    } finally {
      setBusyMessage(null);
    }
  }

  const stages: { key: StageKey; step: string; title: string; icon: React.ReactNode }[] = [
    { key: "document", step: "01", title: "Dokumen & Merge", icon: <FileText className="h-4 w-4" /> },
    { key: "humanize", step: "02", title: "Humanisasi Live", icon: <Wand2 className="h-4 w-4" /> },
    { key: "citations", step: "03", title: "Upload & Jurnal", icon: <Search className="h-4 w-4" /> },
    { key: "export", step: "04", title: "Daftar Pustaka & Unduh", icon: <Download className="h-4 w-4" /> },
  ];

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {/* Top Executive Navigation */}
      <header className="sticky top-0 z-30 border-b border-slate-200/90 bg-white/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-3.5 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-900 text-white shadow-sm">
              <BookOpen className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-lg font-bold tracking-tight text-slate-900">
                  Boyang Agent Pustaka
                </h1>
                <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-[11px] font-semibold text-indigo-700 ring-1 ring-indigo-200">
                  2021–2026 Strict
                </span>
              </div>
              <p className="text-xs text-slate-500">
                Word XML Preserver • Upload Jurnal PDF/BibTeX • Live Paraphrase • OpenAlex & OAI-PMH
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <div
              className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium ring-1 ${
                backendStatus === "ready"
                  ? "bg-emerald-50 text-emerald-700 ring-emerald-200"
                  : backendStatus === "checking"
                  ? "bg-slate-100 text-slate-600 ring-slate-200"
                  : "bg-rose-50 text-rose-700 ring-rose-200"
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  backendStatus === "ready"
                    ? "bg-emerald-500"
                    : backendStatus === "checking"
                    ? "bg-slate-400 animate-pulse"
                    : "bg-rose-500"
                }`}
              />
              {backendStatus === "ready"
                ? "Python FastAPI Aktif"
                : backendStatus === "checking"
                ? "Menghubungkan Engine..."
                : "Backend Offline"}
            </div>

            <div className="inline-flex rounded-lg bg-slate-100 p-0.5 ring-1 ring-slate-200">
              {(["APA", "IEEE"] as const).map((style) => (
                <button
                  key={style}
                  type="button"
                  onClick={() => setCitationStyle(style)}
                  className={`rounded-md px-3 py-1 text-xs font-semibold transition ${
                    citationStyle === style
                      ? "bg-white text-slate-900 shadow-xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {style === "APA" ? "APA 7th" : "IEEE"}
                </button>
              ))}
            </div>

            <button
              type="button"
              disabled={!docState || Boolean(busyMessage)}
              onClick={() => handleBuildAndDownload(true)}
              className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white shadow-xs transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Download className="h-3.5 w-3.5" />
              Unduh .docx
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
        {/* KPI Overview Strip */}
        <section className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <div className="rounded-xl border border-slate-200/80 bg-white p-4 shadow-2xs">
            <p className="text-xs font-medium text-slate-500">Status Naskah</p>
            <p className="mt-1 truncate text-base font-bold text-slate-900">
              {docState ? docState.filename : "Belum Dimuat"}
            </p>
            <p className="mt-0.5 text-[11px] text-slate-400">
              {docState
                ? `${docState.dominant_font} • ${docState.dominant_size_pt} pt`
                : "Upload .docx atau input manual"}
            </p>
          </div>

          <div className="rounded-xl border border-slate-200/80 bg-white p-4 shadow-2xs">
            <p className="text-xs font-medium text-slate-500">Paragraf Isi</p>
            <p className="mt-1 text-base font-bold text-slate-900">
              {bodyParagraphs.length} Paragraf
            </p>
            <p className="mt-0.5 text-[11px] text-slate-400">
              Pratinjau parafrase live di paragraph.runs
            </p>
          </div>

          <div className="rounded-xl border border-slate-200/80 bg-white p-4 shadow-2xs">
            <p className="text-xs font-medium text-slate-500">Sitasi & Jurnal Manual</p>
            <p className="mt-1 text-base font-bold text-indigo-700">
              {attachedCitations.length} Terpasang / {uploadedJournals.length} Upload
            </p>
            <p className="mt-0.5 text-[11px] text-slate-400">
              Format aktif: {citationStyle === "APA" ? "APA 7th Edition" : "IEEE Numbered"}
            </p>
          </div>

          <div className="rounded-xl border border-slate-200/80 bg-white p-4 shadow-2xs">
            <p className="text-xs font-medium text-slate-500">Filter Publikasi Ketat</p>
            <p className="mt-1 text-base font-bold text-emerald-700">
              {yearFrom} – {yearTo}
            </p>
            <p className="mt-0.5 text-[11px] text-slate-400">
              5 Tahun Terakhir • Verifikasi Abstrak
            </p>
          </div>
        </section>

        {/* Stage Stepper */}
        <nav className="mb-6 grid grid-cols-2 gap-2.5 lg:grid-cols-4">
          {stages.map((st) => {
            const isActive = activeStage === st.key;
            return (
              <button
                key={st.key}
                type="button"
                onClick={() => setActiveStage(st.key)}
                className={`flex items-center justify-between rounded-xl border px-4 py-3 text-left transition ${
                  isActive
                    ? "border-slate-900 bg-slate-900 text-white shadow-sm"
                    : "border-slate-200 bg-white text-slate-700 hover:border-slate-300 hover:bg-slate-50"
                }`}
              >
                <div className="flex items-center gap-3">
                  <span
                    className={`flex h-7 w-7 items-center justify-center rounded-lg text-xs font-bold ${
                      isActive ? "bg-white/15 text-white" : "bg-slate-100 text-slate-600"
                    }`}
                  >
                    {st.step}
                  </span>
                  <div className="flex items-center gap-1.5 text-xs font-semibold">
                    {st.icon}
                    <span>{st.title}</span>
                  </div>
                </div>
                <ChevronRight
                  className={`h-4 w-4 ${isActive ? "text-white/70" : "text-slate-400"}`}
                />
              </button>
            );
          })}
        </nav>

        {/* Status Alerts */}
        {busyMessage && (
          <div className="mb-5 flex items-center gap-3 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-3 text-sm text-indigo-800">
            <Loader2 className="h-4 w-4 animate-spin text-indigo-600" />
            <span>{busyMessage}</span>
          </div>
        )}
        {errorBanner && (
          <div className="mb-5 flex items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
            <div className="flex items-center gap-2.5">
              <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
              <span>{errorBanner}</span>
            </div>
            <button
              type="button"
              onClick={() => setErrorBanner(null)}
              className="text-xs font-semibold text-rose-700 hover:underline"
            >
              Tutup
            </button>
          </div>
        )}
        {successBanner && (
          <div className="mb-5 flex items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
            <div className="flex items-center gap-2.5">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
              <span>{successBanner}</span>
            </div>
            <button
              type="button"
              onClick={() => setSuccessBanner(null)}
              className="text-xs font-semibold text-emerald-700 hover:underline"
            >
              Tutup
            </button>
          </div>
        )}

        {/* STAGE 1: DOCUMENT & MERGE */}
        {activeStage === "document" && (
          <div className="grid gap-6 lg:grid-cols-12">
            <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-2xs lg:col-span-7">
              <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-base font-bold text-slate-900">
                    1. Sumber Naskah & Penggabungan Word (.docx)
                  </h2>
                  <p className="text-xs text-slate-500">
                    Gabungkan beberapa bab `.docx` dengan menjaga margin, font, dan gaya XML asli.
                  </p>
                </div>
                <div className="inline-flex rounded-lg bg-slate-100 p-0.5">
                  <button
                    type="button"
                    onClick={() => setInputMode("upload")}
                    className={`rounded-md px-3 py-1.5 text-xs font-semibold ${
                      inputMode === "upload"
                        ? "bg-white text-slate-900 shadow-2xs"
                        : "text-slate-600"
                    }`}
                  >
                    Upload & Merge .docx
                  </button>
                  <button
                    type="button"
                    onClick={() => setInputMode("manual")}
                    className={`rounded-md px-3 py-1.5 text-xs font-semibold ${
                      inputMode === "manual"
                        ? "bg-white text-slate-900 shadow-2xs"
                        : "text-slate-600"
                    }`}
                  >
                    Input Manual
                  </button>
                </div>
              </div>

              {inputMode === "upload" ? (
                <div className="space-y-4">
                  <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-300 bg-slate-50/70 px-6 py-8 text-center transition hover:border-indigo-400 hover:bg-indigo-50/30">
                    <FileUp className="mb-2 h-8 w-8 text-slate-400" />
                    <span className="text-sm font-semibold text-slate-700">
                      Pilih satu atau beberapa file Word (.docx)
                    </span>
                    <span className="mt-1 text-xs text-slate-500">
                      Batas gabungan serverless 3.2 MB • Format runs XML tetap dipertahankan
                    </span>
                    <input
                      type="file"
                      accept=".docx"
                      multiple
                      className="hidden"
                      onChange={(e) => {
                        const list = Array.from(e.target.files ?? []);
                        setSelectedFiles(list);
                      }}
                    />
                  </label>

                  {selectedFiles.length > 0 && (
                    <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                      <div className="mb-2 flex items-center justify-between text-xs font-semibold text-slate-600">
                        <span>Urutan Penggabungan ({selectedFiles.length} file):</span>
                        <button
                          type="button"
                          onClick={() => setSelectedFiles([])}
                          className="text-rose-600 hover:underline"
                        >
                          Reset
                        </button>
                      </div>
                      <ul className="space-y-1.5">
                        {selectedFiles.map((file, idx) => (
                          <li
                            key={`${file.name}-${idx}`}
                            className="flex items-center justify-between rounded-lg bg-white px-3 py-2 text-xs ring-1 ring-slate-200"
                          >
                            <span className="font-medium text-slate-700">
                              {idx + 1}. {file.name}
                            </span>
                            <span className="font-mono text-slate-400">
                              {(file.size / 1024).toFixed(1)} KB
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  <label className="flex items-center gap-2 text-xs text-slate-600">
                    <input
                      type="checkbox"
                      checked={addPageBreaks}
                      onChange={(e) => setAddPageBreaks(e.target.checked)}
                      className="h-4 w-4 rounded border-slate-300 text-slate-900"
                    />
                    Sisipkan pemisah halaman (page break) antar dokumen yang digabung
                  </label>

                  <div className="flex flex-wrap gap-3">
                    <button
                      type="button"
                      disabled={selectedFiles.length === 0 || Boolean(busyMessage)}
                      onClick={handleUploadMerge}
                      className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:opacity-40"
                    >
                      <Layers className="h-4 w-4" />
                      Gabungkan & Muat Dokumen
                    </button>
                    <button
                      type="button"
                      disabled={Boolean(busyMessage)}
                      onClick={() =>
                        handleCreateFromText({
                          title: "Draf Kajian Pembelajaran Adaptif Berbasis AI",
                          text: SAMPLE_DRAFT_TEXT,
                        })
                      }
                      className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 transition hover:bg-slate-50"
                    >
                      <Sparkles className="h-4 w-4 text-indigo-600" />
                      Muat Naskah Demo
                    </button>
                  </div>
                </div>
              ) : (
                <div className="space-y-4">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Judul Naskah
                    </label>
                    <input
                      type="text"
                      value={manualTitle}
                      onChange={(e) => setManualTitle(e.target.value)}
                      className="w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Isi Naskah Akademik (pisahkan paragraf dengan baris kosong)
                    </label>
                    <textarea
                      rows={8}
                      value={manualText}
                      onChange={(e) => setManualText(e.target.value)}
                      className="w-full rounded-xl border border-slate-300 p-3.5 text-sm leading-relaxed focus:border-indigo-500 focus:outline-none"
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="mb-1 block text-xs font-semibold text-slate-700">
                        Font Dokumen
                      </label>
                      <select
                        value={manualFont}
                        onChange={(e) => setManualFont(e.target.value)}
                        className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                      >
                        <option>Times New Roman</option>
                        <option>Calibri</option>
                        <option>Georgia</option>
                        <option>Arial</option>
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-semibold text-slate-700">
                        Ukuran Huruf (pt)
                      </label>
                      <input
                        type="number"
                        min={9}
                        max={16}
                        value={manualSize}
                        onChange={(e) => setManualSize(Number(e.target.value))}
                        className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                  </div>
                  <button
                    type="button"
                    disabled={Boolean(busyMessage)}
                    onClick={() => handleCreateFromText()}
                    className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800"
                  >
                    <FileText className="h-4 w-4" />
                    Buat Dokumen Word (.docx)
                  </button>
                </div>
              )}
            </div>

            {/* XML Paragraph Inspector */}
            <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-2xs lg:col-span-5">
              <div className="mb-4 flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-900">
                  Inspektor Struktur XML (`paragraph.runs`)
                </h3>
                {docState && (
                  <span className="rounded-md bg-emerald-50 px-2 py-0.5 font-mono text-[11px] font-medium text-emerald-700">
                    {docState.paragraphs.length} nodes
                  </span>
                )}
              </div>

              {!docState ? (
                <div className="flex h-64 flex-col items-center justify-center rounded-xl border border-slate-200 bg-slate-50/70 p-6 text-center text-xs text-slate-500">
                  <ShieldCheck className="mb-2 h-7 w-7 text-slate-400" />
                  <p className="font-semibold text-slate-700">Belum ada dokumen aktif</p>
                  <p className="mt-1">
                    Unggah file `.docx`, isi teks manual, atau klik &ldquo;Muat Naskah Demo&rdquo;.
                  </p>
                </div>
              ) : (
                <div className="max-h-[420px] space-y-2.5 overflow-y-auto pr-1">
                  {docState.paragraphs.map((p) => (
                    <div
                      key={p.index}
                      className="rounded-xl border border-slate-200/90 bg-slate-50/60 p-3 text-xs"
                    >
                      <div className="mb-1 flex flex-wrap items-center gap-1.5 font-mono text-[10px] text-slate-500">
                        <span className="rounded bg-slate-200 px-1.5 py-0.5 font-semibold text-slate-700">
                          #{p.index + 1}
                        </span>
                        <span>{p.style_name}</span>
                        <span>•</span>
                        <span>{p.font_name || docState.dominant_font}</span>
                        <span>•</span>
                        <span>{p.font_size_pt ?? docState.dominant_size_pt}pt</span>
                        <span>•</span>
                        <span>{p.run_count} runs</span>
                      </div>
                      <p className="leading-relaxed text-slate-700">{p.text}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {/* STAGE 2: HUMANIZATION & LIVE PARAPHRASE */}
        {activeStage === "humanize" && (
          <div className="space-y-6">
            {!docState || bodyParagraphs.length === 0 ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center space-y-3">
                <p className="text-sm font-semibold text-slate-700">
                  Muat dokumen terlebih dahulu pada Tahap 1 untuk memarafrasekan paragraf naskah.
                </p>
                <button
                  type="button"
                  onClick={() => setActiveStage("document")}
                  className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white"
                >
                  Ke Tahap 1: Dokumen & Merge
                </button>
              </div>
            ) : (
              <div className="grid gap-6 lg:grid-cols-12">
                <div className="space-y-4 rounded-2xl border border-slate-200/80 bg-white p-6 shadow-2xs lg:col-span-4">
                  <h2 className="text-base font-bold text-slate-900">
                    Pengaturan Humanisasi Live
                  </h2>

                  <label className="flex items-center justify-between rounded-xl border border-emerald-200 bg-emerald-50/60 px-3 py-2.5 text-xs font-semibold text-emerald-900">
                    <span>Pratinjau Parafrase Langsung</span>
                    <input
                      type="checkbox"
                      checked={liveAutoParaphrase}
                      onChange={(e) => setLiveAutoParaphrase(e.target.checked)}
                      className="h-4 w-4 rounded border-emerald-400 text-emerald-600"
                    />
                  </label>

                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Mesin Parafrase (Tombol AI)
                    </label>
                    <select
                      value={humanizeMode}
                      onChange={(e) =>
                        setHumanizeMode(e.target.value as "ai-gateway" | "offline")
                      }
                      className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                    >
                      <option value="ai-gateway">Vercel AI Gateway (Auto Fallback)</option>
                      <option value="offline">Lokal Akademis (Offline Rules)</option>
                    </select>
                  </div>

                  {humanizeMode === "ai-gateway" && (
                    <div>
                      <label className="mb-1 block text-xs font-semibold text-slate-700">
                        Model AI Gateway
                      </label>
                      <select
                        value={gatewayModel}
                        onChange={(e) => setGatewayModel(e.target.value)}
                        className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                      >
                        {AI_GATEWAY_MODELS.map((m) => (
                          <option key={m.id} value={m.id}>
                            {m.label}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}

                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Intensitas Parafrase
                    </label>
                    <div className="grid grid-cols-3 gap-1.5">
                      {(["ringan", "sedang", "mendalam"] as const).map((lvl) => (
                        <button
                          key={lvl}
                          type="button"
                          onClick={() => setIntensity(lvl)}
                          className={`rounded-lg border px-2 py-2 text-xs font-semibold capitalize ${
                            intensity === lvl
                              ? "border-slate-900 bg-slate-900 text-white"
                              : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                          }`}
                        >
                          {lvl}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Pilih Paragraf Target
                    </label>
                    <select
                      value={selectedParaIdx}
                      onChange={(e) => {
                        setSelectedParaIdx(Number(e.target.value));
                      }}
                      className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                    >
                      {bodyParagraphs.map((p) => (
                        <option key={p.index} value={p.index}>
                          Paragraf #{p.index + 1}: {p.text.slice(0, 65)}...
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="space-y-2 pt-2">
                    <button
                      type="button"
                      disabled={Boolean(busyMessage)}
                      onClick={handleHumanizeSingle}
                      className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-40"
                    >
                      <Wand2 className="h-4 w-4" />
                      Parafrase via AI Gateway
                    </button>
                    <button
                      type="button"
                      disabled={Boolean(busyMessage)}
                      onClick={handleHumanizeAll}
                      className="inline-flex w-full items-center justify-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40"
                    >
                      <RefreshCw className="h-4 w-4" />
                      Humanisasi Semua ({bodyParagraphs.length} Paragraf)
                    </button>
                  </div>
                </div>

                <div className="space-y-4 rounded-2xl border border-slate-200/80 bg-white p-6 shadow-2xs lg:col-span-8">
                  <div className="flex items-center justify-between">
                    <h3 className="text-base font-bold text-slate-900">
                      Komparasi Teks Langsung & Skor Anti-Plagiat
                    </h3>
                    {activeHumanizePara && (
                      <span className="rounded-md bg-slate-100 px-2.5 py-1 font-mono text-xs text-slate-600">
                        Paragraf #{activeHumanizePara.index + 1} • {activeHumanizePara.run_count} runs
                      </span>
                    )}
                  </div>

                  <div className="grid gap-4 lg:grid-cols-2">
                    <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                      <label className="mb-1.5 block text-[11px] font-bold uppercase tracking-wider text-slate-500">
                        Teks Asli (Dapat Diedit untuk Uji Langsung)
                      </label>
                      <textarea
                        rows={6}
                        value={liveDraftText}
                        onChange={(e) => setLiveDraftText(e.target.value)}
                        className="w-full rounded-lg border border-slate-200 bg-white p-2.5 text-sm leading-relaxed text-slate-800 focus:border-indigo-400 focus:outline-none"
                      />
                    </div>

                    <div className="rounded-xl border border-indigo-200 bg-indigo-50/30 p-4">
                      <div className="mb-1.5 flex items-center justify-between">
                        <label className="text-[11px] font-bold uppercase tracking-wider text-indigo-700">
                          Pratinjau Parafrase Langsung
                        </label>
                        {humanizePreview && (
                          <span className="font-mono text-[10px] text-slate-500">
                            {humanizePreview.engine}
                          </span>
                        )}
                      </div>
                      <textarea
                        rows={6}
                        value={editedParaphrase}
                        onChange={(e) => setEditedParaphrase(e.target.value)}
                        placeholder="Hasil parafrase akan muncul secara langsung..."
                        className="w-full rounded-lg border border-indigo-200 bg-white p-2.5 text-sm leading-relaxed focus:border-indigo-500 focus:outline-none"
                      />
                    </div>
                  </div>

                  {humanizePreview && (
                    <>
                      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                        <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-3">
                          <p className="text-[11px] font-medium text-emerald-700">Kebaruan Frasa</p>
                          <p className="mt-0.5 text-lg font-bold text-emerald-800">
                            {humanizePreview.metrics.uniqueness_gain_pct}%
                          </p>
                        </div>
                        <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                          <p className="text-[11px] font-medium text-slate-500">Overlap 3-Gram</p>
                          <p className="mt-0.5 text-lg font-bold text-slate-800">
                            {humanizePreview.metrics.trigram_overlap_pct}%
                          </p>
                        </div>
                        <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                          <p className="text-[11px] font-medium text-slate-500">Jaccard Kata</p>
                          <p className="mt-0.5 text-lg font-bold text-slate-800">
                            {humanizePreview.metrics.word_jaccard_pct}%
                          </p>
                        </div>
                        <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                          <p className="text-[11px] font-medium text-slate-500">Angka & Sitasi</p>
                          <p className="mt-0.5 text-lg font-bold text-slate-800">
                            {humanizePreview.metrics.preserved_numbers_ok ? "Utuh" : "Cek Ulang"}
                          </p>
                        </div>
                      </div>

                      <p className="text-xs text-slate-500">{humanizePreview.notes}</p>

                      <button
                        type="button"
                        disabled={Boolean(busyMessage) || !editedParaphrase.trim()}
                        onClick={() =>
                          handleApplyParaphraseToDoc([
                            { index: selectedParaIdx, text: editedParaphrase.trim() },
                          ])
                        }
                        className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700"
                      >
                        <CheckCircle2 className="h-4 w-4" />
                        Terapkan ke Dokumen (Jaga XML `paragraph.runs`)
                      </button>
                    </>
                  )}
                </div>
              </div>
            )}
          </div>
        )}

        {/* STAGE 3: MANUAL UPLOAD + ONLINE JOURNALS 2021-2026 */}
        {activeStage === "citations" && (
          <div className="space-y-5">
            {/* Sub-header: Target paragraph selector + source switcher */}
            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-2xs space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="inline-flex rounded-xl bg-slate-100 p-1 ring-1 ring-slate-200">
                  <button
                    type="button"
                    onClick={() => setJournalSourceTab("manual")}
                    className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-xs font-semibold transition ${
                      journalSourceTab === "manual"
                        ? "bg-white text-slate-900 shadow-xs"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    <Upload className="h-3.5 w-3.5 text-indigo-600" />
                    Upload Jurnal Manual (.pdf, .docx, .bib, .ris)
                  </button>
                  <button
                    type="button"
                    onClick={() => setJournalSourceTab("online")}
                    className={`inline-flex items-center gap-2 rounded-lg px-4 py-2 text-xs font-semibold transition ${
                      journalSourceTab === "online"
                        ? "bg-white text-slate-900 shadow-xs"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    <Globe className="h-3.5 w-3.5 text-emerald-600" />
                    Cari Online (OpenAlex & OAI-PMH Indonesia)
                  </button>
                </div>

                {bodyParagraphs.length > 0 && (
                  <div className="flex items-center gap-2 text-xs">
                    <span className="font-semibold text-slate-600">Target Paragraf:</span>
                    <select
                      value={citeParaIdx}
                      onChange={(e) => setCiteParaIdx(Number(e.target.value))}
                      className="max-w-md rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    >
                      {bodyParagraphs.map((p) => (
                        <option key={p.index} value={p.index}>
                          Paragraf #{p.index + 1}: {p.text.slice(0, 60)}...
                        </option>
                      ))}
                    </select>
                  </div>
                )}
              </div>

              {activeCitePara && (
                <div className="rounded-xl border border-indigo-100 bg-indigo-50/50 p-3 text-xs leading-relaxed text-slate-700">
                  <span className="font-bold text-indigo-900">
                    Klaim Paragraf #{activeCitePara.index + 1}:{" "}
                  </span>
                  {activeCitePara.text}
                </div>
              )}
            </div>

            {journalSourceTab === "manual" ? (
              <ManualJournalStudio
                docLoaded={Boolean(docState)}
                activeCitePara={activeCitePara}
                citationStyle={citationStyle}
                nextCitationNumber={attachedCitations.length + 1}
                yearFrom={yearFrom}
                yearTo={yearTo}
                minRelevance={minRelevance}
                intensity={intensity}
                humanizeMode={humanizeMode}
                gatewayModel={gatewayModel}
                uploadedJournals={uploadedJournals}
                setUploadedJournals={setUploadedJournals}
                selectedJournalId={selectedUploadedId}
                setSelectedJournalId={setSelectedUploadedId}
                formatCitationPreview={formatCitationClientPreview}
                onInsertCitationOnly={handleInsertCitation}
                onAppendParaphrasedParagraph={handleAppendParaphrasedParagraph}
                onNotify={handleNotify}
              />
            ) : (
              <div className="grid gap-6 lg:grid-cols-12">
                <div className="space-y-4 rounded-2xl border border-slate-200/80 bg-white p-6 shadow-2xs lg:col-span-4">
                  <h2 className="text-base font-bold text-slate-900">
                    Filter Riset Jurnal (2021–2026)
                  </h2>

                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Jalur Pencarian
                    </label>
                    <select
                      value={searchChannel}
                      onChange={(e) =>
                        setSearchChannel(e.target.value as "openalex" | "oai_pmh" | "both")
                      }
                      className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
                    >
                      <option value="both">Keduanya (OpenAlex + OAI-PMH Indonesia)</option>
                      <option value="openalex">OpenAlex API (Internasional & SINTA Terindeks)</option>
                      <option value="oai_pmh">OAI-PMH (Langsung Server OJS Indonesia)</option>
                    </select>
                  </div>

                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="mb-1 block text-xs font-semibold text-slate-700">
                        Dari Tahun
                      </label>
                      <input
                        type="number"
                        min={2021}
                        max={2026}
                        value={yearFrom}
                        onChange={(e) =>
                          setYearFrom(Math.max(2021, Math.min(2026, Number(e.target.value))))
                        }
                        className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs font-semibold text-slate-700">
                        Sampai Tahun
                      </label>
                      <input
                        type="number"
                        min={2021}
                        max={2026}
                        value={yearTo}
                        onChange={(e) =>
                          setYearTo(Math.max(2021, Math.min(2026, Number(e.target.value))))
                        }
                        className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Ambang Relevansi Abstrak ({Math.round(minRelevance * 100)}%)
                    </label>
                    <input
                      type="range"
                      min={0.05}
                      max={0.5}
                      step={0.05}
                      value={minRelevance}
                      onChange={(e) => setMinRelevance(Number(e.target.value))}
                      className="w-full"
                    />
                  </div>

                  <div className="space-y-2.5 rounded-xl border border-slate-200 bg-slate-50/70 p-3.5">
                    <p className="text-xs font-bold text-slate-700">Portal OAI-PMH OJS Indonesia</p>
                    <div className="max-h-36 space-y-1.5 overflow-y-auto">
                      {Object.keys(oaiPresets).map((label) => (
                        <label key={label} className="flex items-start gap-2 text-xs text-slate-600">
                          <input
                            type="checkbox"
                            checked={selectedOaiKeys.includes(label)}
                            onChange={(e) => {
                              setSelectedOaiKeys((prev) =>
                                e.target.checked
                                  ? [...prev, label]
                                  : prev.filter((x) => x !== label)
                              );
                            }}
                            className="mt-0.5 h-3.5 w-3.5 rounded border-slate-300"
                          />
                          <span>{label}</span>
                        </label>
                      ))}
                    </div>
                    <input
                      type="url"
                      value={customOaiUrl}
                      onChange={(e) => setCustomOaiUrl(e.target.value)}
                      placeholder="URL /oai OJS kustom (opsional)"
                      className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                    <button
                      type="button"
                      onClick={handleTestOaiEndpoint}
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                    >
                      Uji Koneksi OAI-PMH (Identify)
                    </button>
                    {oaiTestResult && (
                      <p className="text-[11px] font-medium text-indigo-700">{oaiTestResult}</p>
                    )}
                  </div>
                </div>

                <div className="space-y-4 lg:col-span-8">
                  <div className="space-y-4 rounded-2xl border border-slate-200/80 bg-white p-6 shadow-2xs">
                    <h3 className="text-base font-bold text-slate-900">
                      Pencarian Jurnal OpenAlex & OAI-PMH
                    </h3>
                    <div className="flex flex-col gap-2.5 sm:flex-row">
                      <input
                        type="text"
                        value={customQuery}
                        onChange={(e) => setCustomQuery(e.target.value)}
                        placeholder="Kata kunci topik (kosongkan untuk memakai inti kalimat klaim)"
                        className="flex-1 rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-indigo-500 focus:outline-none"
                      />
                      <button
                        type="button"
                        disabled={Boolean(busyMessage)}
                        onClick={handleSearchJournals}
                        className="inline-flex items-center justify-center gap-2 rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-40"
                      >
                        <Search className="h-4 w-4" />
                        Cari & Verifikasi
                      </button>
                    </div>

                    {searchWarnings.length > 0 && (
                      <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
                        {searchWarnings.map((w, idx) => (
                          <div key={idx}>• {w}</div>
                        ))}
                      </div>
                    )}
                  </div>

                  {searchResults.length > 0 && (
                    <div className="space-y-3">
                      {searchResults.map((item, idx) => {
                        const art = item.article;
                        const citPreview = formatCitationClientPreview(
                          art.authors,
                          art.year,
                          art.journal,
                          citationStyle,
                          attachedCitations.length + 1
                        );
                        const scorePct = Math.round(item.relevance_score * 100);
                        return (
                          <article
                            key={`${art.doi || art.title}-${idx}`}
                            className="rounded-2xl border border-slate-200/90 bg-white p-5 shadow-2xs transition hover:border-slate-300"
                          >
                            <div className="flex flex-wrap items-start justify-between gap-3">
                              <div className="space-y-1">
                                <div className="flex flex-wrap items-center gap-2">
                                  <span
                                    className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                                      item.is_relevant
                                        ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200"
                                        : "bg-amber-50 text-amber-700 ring-1 ring-amber-200"
                                    }`}
                                  >
                                    {item.is_relevant ? "Terverifikasi" : "Relevansi Rendah"}
                                  </span>
                                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 font-mono text-[11px] font-semibold text-slate-700">
                                    {art.year}
                                  </span>
                                  <span className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-[11px] font-semibold text-indigo-700">
                                    {art.source_channel}
                                  </span>
                                  <span className="font-mono text-[11px] font-semibold text-slate-600">
                                    Skor Abstrak: {scorePct}%
                                  </span>
                                </div>
                                <h4 className="text-sm font-bold leading-snug text-slate-900">
                                  {art.title}
                                </h4>
                                <p className="text-xs text-slate-500">
                                  {art.authors.slice(0, 4).join(", ") || "Anonim"} •{" "}
                                  <span className="font-medium text-slate-700">{art.journal}</span>
                                </p>
                              </div>

                              <div className="flex flex-wrap items-center gap-2">
                                {(art.doi || art.url) && (
                                  <a
                                    href={art.doi || art.url}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
                                  >
                                    <ExternalLink className="h-3.5 w-3.5" />
                                    Sumber
                                  </a>
                                )}
                                <button
                                  type="button"
                                  onClick={() => handleSendOnlineArticleToLiveParaphrase(item)}
                                  className="inline-flex items-center gap-1 rounded-lg border border-indigo-200 bg-indigo-50 px-2.5 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-100"
                                >
                                  <Wand2 className="h-3.5 w-3.5" />
                                  Parafrase Live
                                </button>
                                <button
                                  type="button"
                                  disabled={!docState || !activeCitePara || Boolean(busyMessage)}
                                  onClick={() => handleInsertCitation(art)}
                                  className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-40"
                                >
                                  <Plus className="h-3.5 w-3.5" />
                                  Sisipkan {citPreview}
                                </button>
                              </div>
                            </div>

                            <p className="mt-2 text-xs text-slate-600">{item.reason}</p>

                            <details className="mt-2.5 rounded-xl bg-slate-50 p-3 text-xs text-slate-600">
                              <summary className="cursor-pointer font-semibold text-slate-700">
                                Lihat Abstrak & Istilah Cocok ({item.matched_terms.length})
                              </summary>
                              <p className="mt-2 leading-relaxed">
                                {art.abstract || "Abstrak tidak tersedia dalam metadata sumber."}
                              </p>
                              {item.matched_terms.length > 0 && (
                                <div className="mt-2 flex flex-wrap gap-1.5">
                                  {item.matched_terms.slice(0, 12).map((term) => (
                                    <span
                                      key={term}
                                      className="rounded bg-white px-2 py-0.5 font-mono text-[10px] text-slate-600 ring-1 ring-slate-200"
                                    >
                                      {term}
                                    </span>
                                  ))}
                                </div>
                              )}
                            </details>
                          </article>
                        );
                      })}
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        )}

        {/* STAGE 4: BIBLIOGRAPHY & FINAL EXPORT */}
        {activeStage === "export" && (
          <div className="grid gap-6 lg:grid-cols-12">
            <div className="space-y-4 rounded-2xl border border-slate-200/80 bg-white p-6 shadow-2xs lg:col-span-5">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-slate-900">
                  Daftar Pustaka ({citationStyle === "APA" ? "APA 7th" : "IEEE"})
                </h2>
                {attachedCitations.length > 0 && (
                  <button
                    type="button"
                    onClick={() => {
                      setAttachedCitations([]);
                      setBibliographyEntries([]);
                    }}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-rose-600 hover:underline"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Bersihkan
                  </button>
                )}
              </div>

              {bibliographyEntries.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-300 p-6 text-center text-xs text-slate-500">
                  Belum ada sitasi yang disisipkan. Gunakan Tahap 3 (Upload Manual atau Cari Online)
                  untuk menyisipkan referensi jurnal.
                </div>
              ) : (
                <ul className="space-y-2.5">
                  {bibliographyEntries.map((entry, idx) => (
                    <li
                      key={idx}
                      className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs leading-relaxed text-slate-700"
                    >
                      {entry}
                    </li>
                  ))}
                </ul>
              )}

              <div className="space-y-2.5 pt-2">
                <button
                  type="button"
                  disabled={!docState || attachedCitations.length === 0 || Boolean(busyMessage)}
                  onClick={() => handleBuildAndDownload(false)}
                  className="inline-flex w-full items-center justify-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-sm font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-40"
                >
                  <BookOpen className="h-4 w-4" />
                  Susun Daftar Pustaka ke Halaman Akhir
                </button>
                <button
                  type="button"
                  disabled={!docState || Boolean(busyMessage)}
                  onClick={() => handleBuildAndDownload(true)}
                  className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-slate-900 px-4 py-3 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-40"
                >
                  <Download className="h-4 w-4" />
                  Unduh Dokumen Word Hasil Akhir (.docx)
                </button>
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-2xs lg:col-span-7">
              <div className="mb-4 flex items-center justify-between">
                <h3 className="text-base font-bold text-slate-900">
                  Pratinjau Dokumen Akhir
                </h3>
                {docState && (
                  <span className="font-mono text-xs text-slate-500">
                    {(docState.size_bytes / 1024).toFixed(1)} KB
                  </span>
                )}
              </div>

              {!docState ? (
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-8 text-center text-xs text-slate-500">
                  Muat dokumen pada Tahap 1 untuk melihat pratinjau hasil akhir.
                </div>
              ) : (
                <div className="max-h-[480px] space-y-3 overflow-y-auto rounded-xl border border-slate-200 bg-slate-50/50 p-5">
                  {docState.paragraphs.map((p) => (
                    <p
                      key={p.index}
                      className={
                        p.is_heading
                          ? "text-base font-bold text-slate-900"
                          : "text-sm leading-relaxed text-slate-700"
                      }
                    >
                      {p.text}
                    </p>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
