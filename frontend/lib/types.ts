export interface ParagraphInfo {
  index: number;
  text: string;
  style_name: string;
  font_name: string;
  font_size_pt: number | null;
  is_heading: boolean;
  run_count: number;
}

export interface DocumentState {
  filename: string;
  doc_base64: string;
  size_bytes: number;
  dominant_font: string;
  dominant_size_pt: number;
  paragraphs: ParagraphInfo[];
}

export interface HumanizeMetrics {
  word_jaccard_pct: number;
  trigram_overlap_pct: number;
  sequence_similarity_pct: number;
  uniqueness_gain_pct: number;
  preserved_numbers_ok: boolean;
}

export interface HumanizeResponse {
  original_text: string;
  humanized_text: string;
  language: string;
  engine: string;
  metrics: HumanizeMetrics;
  notes: string;
  gateway_fallback?: boolean;
}

export interface JournalArticle {
  title: string;
  authors: string[];
  year: number;
  journal: string;
  abstract: string;
  doi: string;
  url: string;
  source_channel: string;
  volume: string;
  issue: string;
  pages: string;
  cited_by_count: number;
  language: string;
  extra?: Record<string, unknown>;
}

export interface VerifiedJournalItem {
  article: JournalArticle;
  relevance_score: number;
  matched_terms: string[];
  year_valid: boolean;
  is_relevant: boolean;
  reason: string;
  in_text_apa: string;
}

export interface AttachedCitation {
  paragraph_index: number;
  article: JournalArticle;
}

export interface UploadedJournalItem extends VerifiedJournalItem {
  id: string;
  excerpts: string[];
  file_format: string;
  warnings: string[];
  source_filename: string;
}

