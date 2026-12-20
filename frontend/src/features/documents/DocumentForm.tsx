import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { FormEvent } from "react";

import { ApiError } from "../../api/client";
import { createDocument } from "../../api/documents";
import { Field } from "../../components/Field";

export function DocumentForm() {
  const queryClient = useQueryClient();
  const create = useMutation({
    mutationFn: createDocument,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["documents"] }),
  });
  const errors = create.error instanceof ApiError ? create.error.details : {};

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    create.mutate(
      { title: String(data.get("title") ?? ""), content: String(data.get("content") ?? "") },
      { onSuccess: () => form.reset() },
    );
  }

  return (
    <form onSubmit={handleSubmit} noValidate>
      <Field name="title" label="Title" error={errors.title} />
      <Field name="content" label="Content (text or Markdown)" error={errors.content} rows={12} />
      {create.isError && (
        <p className="alert" role="alert">
          {create.error.message}
        </p>
      )}
      {create.isSuccess && <p role="status">Indexed {create.data.title}.</p>}
      <button type="submit" disabled={create.isPending}>
        {create.isPending ? "Indexing…" : "Add and index"}
      </button>
    </form>
  );
}
