import { apiRequest } from "./client";

export interface IncidentInput {
  code: string;
  title: string;
  service: string;
  environment: string | null;
  symptoms: string;
  root_cause: string;
  resolution: string;
}

export interface Incident extends IncidentInput {
  id: string;
  created_at: string;
}

export async function listIncidents(): Promise<Incident[]> {
  const { items } = await apiRequest<{ items: Incident[] }>("/incidents");
  return items;
}

export function createIncident(input: IncidentInput): Promise<Incident> {
  return apiRequest<Incident>("/incidents", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
}
