import type { Status, Step } from "./api";
import { formatTime } from "./format";

export function StepList({
  steps,
  status,
}: Readonly<{ steps: Step[]; status: Status }>) {
  return (
    <section className="panel" aria-labelledby="steps-heading">
      <h2 id="steps-heading">Agent activity</h2>
      {status === "in_progress" && (
        <p className="muted">
          The agent is working on this claim. New steps appear as they happen.
        </p>
      )}
      {steps.length === 0 ? (
        <p className="muted">The agent has not worked on this claim yet.</p>
      ) : (
        <ol className="steps">
          {steps.map((step) => (
            <li key={step.step_id}>
              <span className="mono muted">{formatTime(step.created_at)}</span>
              <p className="step-text">{step.text}</p>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
