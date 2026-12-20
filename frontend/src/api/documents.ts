import { apiRequest } from "./client";

export interface DocumentInput {
  title: string;
  content: string;
}

export interface DocumentSummary {
  id: string;
  title: string;
  embedding_model: string;
  chunk_count: number;
  created_at: string;
}

export interface DocumentChunk {
  id: string;
  ordinal: number;
  section_label: string | null;
  text: string;
}

export interface DocumentDetail extends DocumentSummary {
  content: string;
  chunks: DocumentChunk[];
}

export async function listDocuments(): Promise<DocumentSummary[]> {
  const { items } = await apiRequest<{ items: DocumentSummary[] }>("/documents");
  return items;
}

export function getDocument(id: string): Promise<DocumentDetail> {
  return apiRequest<DocumentDetail>(`/documents/${encodeURIComponent(id)}`);
}

export function createDocument(input: DocumentInput): Promise<DocumentSummary> {
  return apiRequest<DocumentSummary>("/documents", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
}
