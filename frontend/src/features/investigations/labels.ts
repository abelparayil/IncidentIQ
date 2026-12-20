import type { InvestigationStatus, InvestigationSummary } from "../../api/investigations";

export const STATUS_LABELS: Record<InvestigationStatus, string> = {
  completed: "Possible causes found",
  insufficient_evidence: "Insufficient evidence",
  failed: "Failed",
};

export function isMock(investigation: InvestigationSummary): boolean {
  return investigation.chat_model.startsWith("mock-");
}

export function describeRun(investigation: InvestigationSummary): string {
  return [
    investigation.service,
    investigation.environment,
    new Date(investigation.created_at).toLocaleString(),
    `${(investigation.duration_ms / 1000).toFixed(1)} s`,
    isMock(investigation) ? "MOCK, no AI used" : investigation.chat_model,
  ]
    .filter(Boolean)
    .join(" · ");
}
