import type { Incident } from "../../api/incidents";

export function IncidentList({ incidents }: { incidents: Incident[] }) {
  if (incidents.length === 0) {
    return <p>No incidents yet. Add the first one with the form.</p>;
  }
  return (
    <ul className="record-list">
      {incidents.map((incident) => (
        <li key={incident.id}>
          <details>
            <summary>
              <strong>{incident.title}</strong>
              <span className="meta">
                {[incident.code, incident.service, incident.environment].filter(Boolean).join(" · ")}
                {" · "}
                <time dateTime={incident.created_at}>
                  {new Date(incident.created_at).toLocaleDateString()}
                </time>
              </span>
            </summary>
            <dl>
              <dt>Symptoms</dt>
              <dd>{incident.symptoms}</dd>
              <dt>Root cause</dt>
              <dd>{incident.root_cause}</dd>
              <dt>Resolution</dt>
              <dd>{incident.resolution}</dd>
            </dl>
          </details>
        </li>
      ))}
    </ul>
  );
}
