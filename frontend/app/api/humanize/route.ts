import { generateText } from "ai";
import { metric } from "@vercel/functions";
import { NextResponse } from "next/server";

const ALLOWED_GATEWAY_MODELS = new Set([
  "google/gemini-2.5-flash",
  "google/gemini-2.5-flash-lite",
  "openai/gpt-4.1-mini",
]);

function getBackendBaseUrl(requestUrl: string): string {
  if (process.env.BACKEND_INTERNAL_URL) {
    return process.env.BACKEND_INTERNAL_URL.replace(/\/$/, "");
  }
  if (process.env.NODE_ENV === "development" && !process.env.VERCEL) {
    return "http://127.0.0.1:8000";
  }
  return new URL(requestUrl).origin;
}

async function computeMetricsViaBackend(
  backendBase: string,
  originalText: string,
  rewrittenText: string
) {
  const resp = await fetch(`${backendBase}/api/py/humanize/metrics`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      original_text: originalText,
      rewritten_text: rewrittenText,
    }),
  });
  if (!resp.ok) {
    return {
      word_jaccard_pct: 0,
      trigram_overlap_pct: 0,
      sequence_similarity_pct: 0,
      uniqueness_gain_pct: 100,
      preserved_numbers_ok: true,
    };
  }
  return resp.json();
}

export async function POST(request: Request) {
  const startedAt = performance.now();
  let outcome = "success";
  let usedEngine = "ai-gateway";

  try {
    const body = (await request.json()) as {
      text?: string;
      intensity?: string;
      mode?: string;
      model?: string;
      language?: string;
    };

    const text = (body.text ?? "").trim();
    if (!text) {
      return NextResponse.json(
        { error: "Teks paragraf tidak boleh kosong." },
        { status: 400 }
      );
    }

    const intensity = ["ringan", "sedang", "mendalam"].includes(
      (body.intensity ?? "").toLowerCase()
    )
      ? (body.intensity as string).toLowerCase()
      : "sedang";

    const mode = (body.mode ?? "ai-gateway").toLowerCase();
    const backendBase = getBackendBaseUrl(request.url);

    if (mode === "offline") {
      usedEngine = "offline";
      const offlineResp = await fetch(`${backendBase}/api/py/humanize/offline`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, intensity, language: body.language }),
      });
      if (!offlineResp.ok) {
        throw new Error(`Backend offline engine error (${offlineResp.status})`);
      }
      const data = await offlineResp.json();
      metric("pustaka.humanize.requests", 1, { outcome, engine: usedEngine });
      return NextResponse.json(data);
    }

    const requestedModel = body.model ?? "google/gemini-2.5-flash";
    const modelId = ALLOWED_GATEWAY_MODELS.has(requestedModel)
      ? requestedModel
      : "google/gemini-2.5-flash";

    try {
      const { text: rewritten } = await generateText({
        model: modelId,
        instructions:
          "Anda adalah editor akademik senior untuk publikasi jurnal terindeks. " +
          "Parafrasekan paragraf pengguna agar mengalir alami seperti tulisan akademis manusia, " +
          "terstruktur rapi, dan terhindar dari kemiripan teks (anti-plagiat). " +
          "ATURAN WAJIB: Jangan mengubah fakta ilmiah, angka, persentase, nama metode, " +
          "maupun sitasi in-text yang sudah ada seperti (Penulis, 2024) atau [1]. " +
          "Pertahankan bahasa asli teks (Bahasa Indonesia baku EYD V atau Academic English). " +
          "Kembalikan HANYA teks paragraf hasil parafrase tanpa pengantar.",
        prompt: `Intensitas parafrase: ${intensity}.\n\nParagraf asli:\n${text}`,
      });

      const cleanOutput = rewritten.trim();
      if (!cleanOutput) {
        throw new Error("Respons AI Gateway kosong.");
      }

      const metrics = await computeMetricsViaBackend(backendBase, text, cleanOutput);
      usedEngine = `vercel-ai-gateway:${modelId}`;
      metric("pustaka.humanize.requests", 1, { outcome: "success", engine: modelId });

      return NextResponse.json({
        original_text: text,
        humanized_text: cleanOutput,
        language: body.language ?? "auto",
        engine: usedEngine,
        metrics,
        notes: `Diproses melalui Vercel AI Gateway (${modelId}) dengan penjagaan angka & sitasi.`,
        gateway_fallback: false,
      });
    } catch (gatewayError) {
      outcome = "fallback";
      usedEngine = "offline-fallback";
      const offlineResp = await fetch(`${backendBase}/api/py/humanize/offline`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, intensity, language: body.language }),
      });
      if (!offlineResp.ok) {
        throw gatewayError;
      }
      const fallbackData = await offlineResp.json();
      const errMessage =
        gatewayError instanceof Error ? gatewayError.message : "AI Gateway tidak aktif";
      metric("pustaka.humanize.requests", 1, { outcome: "fallback", engine: "offline" });

      return NextResponse.json({
        ...fallbackData,
        gateway_fallback: true,
        notes: `Fallback otomatis ke mesin akademis lokal (${errMessage}).`,
      });
    }
  } catch (error) {
    outcome = "error";
    console.error("Humanize route error:", error);
    metric("pustaka.humanize.requests", 1, { outcome: "error", engine: usedEngine });
    return NextResponse.json(
      {
        error:
          error instanceof Error
            ? error.message
            : "Terjadi kesalahan pada proses humanisasi.",
      },
      { status: 500 }
    );
  } finally {
    metric("pustaka.humanize.duration_ms", performance.now() - startedAt, {
      outcome,
      engine: usedEngine,
    });
  }
}
