import { useQuery } from "@tanstack/react-query";

import { listIncidents } from "../../api/incidents";
import { QueryError } from "../../components/QueryError";
import { IncidentForm } from "./IncidentForm";
import { IncidentList } from "./IncidentList";

export function IncidentsPage() {
  const incidents = useQuery({ queryKey: ["incidents"], queryFn: listIncidents });

  return (
    <div className="columns">
      <section aria-labelledby="list-heading">
        <h1 id="list-heading">Incidents</h1>
        {incidents.isPending && <p role="status">Loading incidents…</p>}
        {incidents.isError && (
          <QueryError error={incidents.error} onRetry={() => incidents.refetch()} />
        )}
        {incidents.data && <IncidentList incidents={incidents.data} />}
      </section>
      <section aria-labelledby="form-heading">
        <h2 id="form-heading">Add a resolved incident</h2>
        <IncidentForm />
      </section>
    </div>
  );
}
