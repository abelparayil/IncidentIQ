import type { DocumentSummary } from "../../api/documents";

/** Mock vectors are not real AI output, so say so wherever the status appears. */
export function indexStatus({ chunk_count, embedding_model }: DocumentSummary): string {
  const chunks = `${chunk_count} ${chunk_count === 1 ? "chunk" : "chunks"}`;
  const mock = embedding_model.startsWith("mock") ? " (mock, not real AI)" : "";
  return `Indexed: ${chunks} with ${embedding_model}${mock}`;
}
