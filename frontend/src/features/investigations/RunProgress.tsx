import type { Investigation, InvestigationStep } from "../../api/investigations";
import { STEP_LABELS } from "./labels";

export function RunProgress({ investigation }: { investigation: Investigation }) {
  const steps = Object.keys(STEP_LABELS) as InvestigationStep[];
  const current = investigation.step ? steps.indexOf(investigation.step) : -1;

  return (
    <div role="status">
      <p>
        {investigation.status === "queued"
          ? "Waiting for the worker to pick this up."
          : "Working on it. You can leave this page and find the report in History."}
      </p>
      <ol>
        {steps.map((step, index) => (
          <li key={step} aria-current={index === current ? "step" : undefined}>
            {index === current ? <strong>{STEP_LABELS[step]}…</strong> : STEP_LABELS[step]}
          </li>
        ))}
      </ol>
    </div>
  );
}
