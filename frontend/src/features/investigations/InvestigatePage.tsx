import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useRef } from "react";
import { useNavigate } from "react-router";

import { ApiError } from "../../api/client";
import { createInvestigation } from "../../api/investigations";
import { Field } from "../../components/Field";

export function InvestigatePage() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  // isPending disables the button only after the next render. A ref changes at once, so a second
  // submit in between cannot start another AI run.
  const isSubmitting = useRef(false);
  const investigate = useMutation({
    mutationFn: createInvestigation,
    // Runs even if the user has left this page. Failed runs are saved too, hence onSettled.
    onSettled: () => {
      isSubmitting.current = false;
      return queryClient.invalidateQueries({ queryKey: ["investigations"], exact: true });
    },
  });
  const errors = investigate.error instanceof ApiError ? investigate.error.details : {};

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isSubmitting.current) return;
    isSubmitting.current = true;
    const data = new FormData(event.currentTarget);
    const text = (name: string) => String(data.get(name) ?? "");
    investigate.mutate(
      {
        error_log: text("error_log"),
        service: text("service") || null,
        environment: text("environment") || null,
      },
      {
        // Skipped if the user has left this page, so a late result never pulls them back.
        onSuccess: (saved) => {
          queryClient.setQueryData(["investigations", saved.id], saved);
          navigate(`/history/${saved.id}`);
        },
      },
    );
  }

  return (
    <section className="narrow" aria-labelledby="investigate-heading">
      <h1 id="investigate-heading">Investigate an error</h1>
      <p>
        Paste a synthetic error log. The report suggests possible causes from your runbooks and
        past incidents. It does not confirm a cause.
      </p>
      <p className="notice">
        Use made-up data only, never real company logs. Text you enter is saved here and may be sent
        to Google Gemini, which can use it to improve its products.
      </p>
      <form onSubmit={handleSubmit} noValidate>
        <Field name="error_log" label="Error log" error={errors.error_log} rows={10} />
        <Field name="service" label="Service (optional)" error={errors.service} />
        <Field name="environment" label="Environment (optional)" error={errors.environment} />
        {investigate.isError && (
          <p className="alert" role="alert">
            {investigate.error.message}
          </p>
        )}
        <button type="submit" disabled={investigate.isPending}>
          {investigate.isPending ? "Investigating…" : "Investigate"}
        </button>
        {investigate.isPending && (
          <p role="status">
            Searching and writing the report. This usually takes under 10 seconds, but can take up
            to 3 minutes if the AI model is busy.
          </p>
        )}
      </form>
    </section>
  );
}
