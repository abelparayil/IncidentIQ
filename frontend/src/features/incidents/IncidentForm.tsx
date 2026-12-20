import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { FormEvent } from "react";

import { ApiError } from "../../api/client";
import { createIncident, type IncidentInput } from "../../api/incidents";
import { Field } from "../../components/Field";

const FIELDS: { name: keyof IncidentInput; label: string; rows?: number }[] = [
  { name: "code", label: "Code" },
  { name: "title", label: "Title" },
  { name: "service", label: "Service" },
  { name: "environment", label: "Environment (optional)" },
  { name: "symptoms", label: "Symptoms", rows: 3 },
  { name: "root_cause", label: "Root cause", rows: 3 },
  { name: "resolution", label: "Resolution", rows: 3 },
];

export function IncidentForm() {
  const queryClient = useQueryClient();
  const create = useMutation({
    mutationFn: createIncident,
    // Mark the cached list stale; IncidentsPage refetches and re-renders.
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["incidents"] }),
  });
  // Derived from the mutation on each render, so there is no second copy to keep in sync.
  const fieldErrors = create.error instanceof ApiError ? create.error.details : {};

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const text = (name: keyof IncidentInput) => String(new FormData(form).get(name) ?? "");
    create.mutate(
      {
        code: text("code"),
        title: text("title"),
        service: text("service"),
        environment: text("environment") || null,
        symptoms: text("symptoms"),
        root_cause: text("root_cause"),
        resolution: text("resolution"),
      },
      { onSuccess: () => form.reset() },
    );
  }

  return (
    <form onSubmit={handleSubmit} noValidate>
      {FIELDS.map((field) => (
        <Field key={field.name} {...field} error={fieldErrors[field.name]} />
      ))}
      {create.isError && (
        <p className="alert" role="alert">
          {create.error.message}
        </p>
      )}
      {create.isSuccess && <p role="status">Saved {create.data.code}.</p>}
      <button type="submit" disabled={create.isPending}>
        {create.isPending ? "Saving…" : "Save incident"}
      </button>
    </form>
  );
}
