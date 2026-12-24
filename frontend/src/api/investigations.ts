import { apiRequest } from "./client";

export interface InvestigationInput {
  error_log: string;
  service: string | null;
  environment: string | null;
}

export type InvestigationStatus =
  "queued" | "running" | "completed" | "insufficient_evidence" | "failed";

export type InvestigationStep =
  "choosing_searches" | "searching_runbooks" | "searching_incidents" | "writing_report";

/** Queued and running investigations will still change; the other statuses are final. */
export function isUnfinished(item: { status: InvestigationStatus }): boolean {
  return item.status === "queued" || item.status === "running";
}

export const POLL_MS = 1000;

export interface InvestigationSummary {
  id: string;
  service: string | null;
  environment: string | null;
  log_preview: string;
  status: InvestigationStatus;
  /** What the worker is doing now; null unless running. */
  step: InvestigationStep | null;
  error_code: string | null;
  chat_model: string;
  /** null until the run ends. */
  duration_ms: number | null;
  created_at: string;
}

export interface Evidence {
  id: string;
  kind: "document" | "incident";
  title: string;
  source_id: string;
  section: string | null;
  excerpt: string;
}

export interface Hypothesis {
  title: string;
  rationale: string;
  evidence_ids: string[];
  verification_steps: string[];
}

export interface ToolTrace {
  tool: string;
  outcome: "ok" | "unknown_tool" | "duplicate" | "invalid_arguments";
  query: string | null;
  result_count: number;
  duration_ms: number;
  fallback: boolean;
}

export interface Report {
  summary: string;
  hypotheses: Hypothesis[];
  recommended_actions: string[];
  missing_information: string[];
  evidence: Evidence[];
  trace: ToolTrace[];
}

export interface Investigation extends InvestigationSummary {
  error_log: string;
  prompt_version: string;
  /** null until the run finishes, and when it failed. */
  result: Report | null;
}

export async function listInvestigations(): Promise<InvestigationSummary[]> {
  const { items } = await apiRequest<{ items: InvestigationSummary[] }>("/investigations");
  return items;
}

export function getInvestigation(id: string): Promise<Investigation> {
  return apiRequest<Investigation>(`/investigations/${encodeURIComponent(id)}`);
}

export function createInvestigation(input: InvestigationInput): Promise<Investigation> {
  return apiRequest<Investigation>("/investigations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
}
