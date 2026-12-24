import type {
  InvestigationStatus,
  InvestigationStep,
  InvestigationSummary,
} from "../../api/investigations";

export const STATUS_LABELS: Record<InvestigationStatus, string> = {
  queued: "Queued",
  running: "Running",
  completed: "Possible causes found",
  insufficient_evidence: "Insufficient evidence",
  failed: "Failed",
};

// In the order the worker goes through them. A search the model did not ask for is skipped.
export const STEP_LABELS: Record<InvestigationStep, string> = {
  choosing_searches: "Choosing what to search",
  searching_runbooks: "Searching runbooks",
  searching_incidents: "Searching past incidents",
  writing_report: "Writing the report",
};

export function isMock(investigation: InvestigationSummary): boolean {
  return investigation.chat_model.startsWith("mock-");
}

export function describeRun(investigation: InvestigationSummary): string {
  return [
    investigation.service,
    investigation.environment,
    new Date(investigation.created_at).toLocaleString(),
    investigation.duration_ms === null
      ? null
      : `${(investigation.duration_ms / 1000).toFixed(1)} s`,
    isMock(investigation) ? "MOCK, no AI used" : investigation.chat_model,
  ]
    .filter(Boolean)
    .join(" · ");
}
