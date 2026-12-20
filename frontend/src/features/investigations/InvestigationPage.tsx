import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router";

import { getInvestigation } from "../../api/investigations";
import { QueryError } from "../../components/QueryError";
import { describeRun, isMock, STATUS_LABELS } from "./labels";
import { ReportView } from "./ReportView";

const FAILURES: Record<string, string> = {
  PROVIDER_UNAVAILABLE: "The AI model was unavailable or over its quota.",
  INVALID_MODEL_OUTPUT: "The AI model did not return a valid report.",
};

export function InvestigationPage() {
  const { id = "" } = useParams();
  const query = useQuery({
    queryKey: ["investigations", id],
    queryFn: () => getInvestigation(id),
    staleTime: Infinity, // saved investigations never change
  });
  const investigation = query.data;

  return (
    <>
      <p>
        <Link to="/history">Back to history</Link>
      </p>
      {query.isPending && <p role="status">Loading investigation…</p>}
      {query.isError && <QueryError error={query.error} onRetry={() => query.refetch()} />}
      {investigation && (
        <article className="narrow">
          <h1>{STATUS_LABELS[investigation.status]}</h1>
          <p className="meta">{describeRun(investigation)}</p>
          {isMock(investigation) && (
            <p className="notice">Mock mode: this is canned text. No AI model was used.</p>
          )}
          {investigation.result ? (
            <ReportView report={investigation.result} />
          ) : (
            <p className="alert">
              {FAILURES[investigation.error_code ?? ""] ?? "The investigation failed."} No report
              was written. <Link to="/">Start a new investigation</Link>.
            </p>
          )}
          <h2>Error log</h2>
          <p className="source-text log">{investigation.error_log}</p>
        </article>
      )}
    </>
  );
}
