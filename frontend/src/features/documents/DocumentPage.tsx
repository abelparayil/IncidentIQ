import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router";

import { getDocument } from "../../api/documents";
import { QueryError } from "../../components/QueryError";
import { indexStatus } from "./indexStatus";

export function DocumentPage() {
  const { id = "" } = useParams();
  // The id is part of the cache key, so each document is cached separately.
  const document = useQuery({ queryKey: ["documents", id], queryFn: () => getDocument(id) });

  return (
    <>
      <p>
        <Link to="/documents">Back to knowledge base</Link>
      </p>
      {document.isPending && <p role="status">Loading document…</p>}
      {document.isError && (
        <QueryError error={document.error} onRetry={() => document.refetch()} />
      )}
      {document.data && (
        <article>
          <h1>{document.data.title}</h1>
          <p className="meta">{indexStatus(document.data)}</p>
          <h2>Original text</h2>
          <p className="source-text">{document.data.content}</p>
          <h2>Indexed chunks</h2>
          <p>Search matches these pieces. Neighbouring chunks can repeat some text.</p>
          <ol className="record-list">
            {document.data.chunks.map((chunk) => (
              <li key={chunk.id} className="record">
                <span className="meta">
                  Chunk {chunk.ordinal}
                  {chunk.section_label && ` · ${chunk.section_label}`} · {chunk.text.length}{" "}
                  characters
                </span>
                <p className="source-text">{chunk.text}</p>
              </li>
            ))}
          </ol>
        </article>
      )}
    </>
  );
}
