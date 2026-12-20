import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { listDocuments } from "../../api/documents";
import { QueryError } from "../../components/QueryError";
import { DocumentForm } from "./DocumentForm";
import { indexStatus } from "./indexStatus";

export function DocumentsPage() {
  const documents = useQuery({ queryKey: ["documents"], queryFn: listDocuments });

  return (
    <div className="columns">
      <section aria-labelledby="list-heading">
        <h1 id="list-heading">Knowledge base</h1>
        {documents.isPending && <p role="status">Loading documents…</p>}
        {documents.isError && (
          <QueryError error={documents.error} onRetry={() => documents.refetch()} />
        )}
        {documents.data?.length === 0 && <p>No documents yet. Add a runbook with the form.</p>}
        {documents.data && documents.data.length > 0 && (
          <ul className="record-list">
            {documents.data.map((document) => (
              <li key={document.id} className="record">
                <Link to={`/documents/${document.id}`}>{document.title}</Link>
                <span className="meta">{indexStatus(document)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
      <section aria-labelledby="form-heading">
        <h2 id="form-heading">Add a runbook</h2>
        <DocumentForm />
      </section>
    </div>
  );
}
