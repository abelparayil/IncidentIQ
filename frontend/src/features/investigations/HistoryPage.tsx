import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { isUnfinished, listInvestigations, POLL_MS } from "../../api/investigations";
import { QueryError } from "../../components/QueryError";
import { describeRun, STATUS_LABELS } from "./labels";

export function HistoryPage() {
  const history = useQuery({
    queryKey: ["investigations"],
    queryFn: listInvestigations,
    refetchInterval: ({ state }) => (state.data?.some(isUnfinished) ? POLL_MS : false),
  });

  return (
    <section aria-labelledby="history-heading">
      <h1 id="history-heading">History</h1>
      {history.isPending && <p role="status">Loading investigations…</p>}
      {history.isError && <QueryError error={history.error} onRetry={() => history.refetch()} />}
      {history.data?.length === 0 && (
        <p>
          No investigations yet. <Link to="/">Investigate an error</Link>.
        </p>
      )}
      {history.data && history.data.length > 0 && (
        <ul className="record-list">
          {history.data.map((item) => (
            <li key={item.id} className="record">
              <Link to={`/history/${item.id}`}>{item.log_preview}</Link>
              <span className="meta">
                <strong>{STATUS_LABELS[item.status]}</strong> · {describeRun(item)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
