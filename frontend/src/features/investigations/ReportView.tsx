import { Link } from "react-router";

import type { Evidence, Report, ToolTrace } from "../../api/investigations";

const TOOL_LABELS: Record<string, string> = {
  search_knowledge_base: "Runbook search",
  search_similar_incidents: "Incident search",
};

export function ReportView({ report }: { report: Report }) {
  const citedIds = new Set(report.hypotheses.flatMap((item) => item.evidence_ids));
  const cited = report.evidence.filter((item) => citedIds.has(item.id));
  const uncited = report.evidence.filter((item) => !citedIds.has(item.id));

  return (
    <>
      <p className="source-text">{report.summary}</p>

      {report.hypotheses.length > 0 && (
        <>
          <h2>Possible causes (unconfirmed)</h2>
          <ol className="record-list">
            {report.hypotheses.map((hypothesis, index) => (
              // The saved report never changes or reorders, so the index is a stable key.
              <li key={index} className="record">
                <h3>{hypothesis.title}</h3>
                <p>{hypothesis.rationale}</p>
                <p>
                  Evidence:{" "}
                  {cited
                    .filter((item) => hypothesis.evidence_ids.includes(item.id))
                    .map((item) => (
                      <a key={item.id} className="citation" href={`#${item.id}`}>
                        {item.title}
                      </a>
                    ))}
                </p>
                <TextList heading="How to check" items={hypothesis.verification_steps} level={4} />
              </li>
            ))}
          </ol>
        </>
      )}

      <TextList heading="Suggested next steps" items={report.recommended_actions} />
      <TextList heading="Information to collect" items={report.missing_information} />

      {cited.length > 0 && (
        <>
          <h2>Cited evidence</h2>
          <EvidenceList items={cited} />
        </>
      )}
      {uncited.length > 0 && (
        <details className="uncited">
          <summary>Found by search but not cited ({uncited.length})</summary>
          <EvidenceList items={uncited} />
        </details>
      )}

      <h2>Searches run</h2>
      <ul className="record-list">
        {report.trace.map((step, index) => (
          <li key={index} className="record">
            {TOOL_LABELS[step.tool] ?? step.tool}
            {step.query && <>: “{step.query}”</>}
            <span className="meta">{describeStep(step)}</span>
          </li>
        ))}
      </ul>
    </>
  );
}

function describeStep(step: ToolTrace): string {
  if (step.outcome !== "ok") return `Rejected: ${step.outcome.replaceAll("_", " ")}`;
  const chosenBy = step.fallback ? "run by the server as a fallback" : "chosen by the model";
  return `${step.result_count} found · ${step.duration_ms} ms · ${chosenBy}`;
}

function EvidenceList({ items }: { items: Evidence[] }) {
  return (
    <ul className="record-list">
      {items.map((item) => (
        <li key={item.id} id={item.id} className="record">
          <strong>{item.title}</strong>
          <span className="meta">
            {item.kind === "document" ? "Runbook" : "Past incident"}
            {item.section && ` · ${item.section}`}
            {item.kind === "document" && (
              <>
                {" · "}
                <Link to={`/documents/${item.source_id}`}>Open runbook</Link>
              </>
            )}
          </span>
          <p className="source-text">{item.excerpt}</p>
        </li>
      ))}
    </ul>
  );
}

interface TextListProps {
  heading: string;
  items: string[];
  level?: 2 | 4;
}

function TextList({ heading, items, level = 2 }: TextListProps) {
  if (items.length === 0) return null;
  const Heading = `h${level}` as const;
  return (
    <>
      <Heading>{heading}</Heading>
      <ul>
        {items.map((item, index) => (
          <li key={index}>{item}</li>
        ))}
      </ul>
    </>
  );
}
