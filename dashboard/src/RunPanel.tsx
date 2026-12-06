import { fetchLatestRun } from "./api";
import { TodoBadge } from "./Badges";
import { formatTime } from "./format";
import { FOLLOW_WORK_MS, usePolled } from "./usePolled";

export function RunPanel() {
  const { data: run, failed } = usePolled(fetchLatestRun, FOLLOW_WORK_MS);

  return (
    <section className="panel" aria-labelledby="run-heading">
      <h2 id="run-heading">Current run</h2>
      {failed && run === undefined && (
        <p className="muted">The run could not be loaded.</p>
      )}
      {run === null && <p className="muted">No run yet.</p>}
      {run && (
        <>
          <p className="muted">
            Started {formatTime(run.started_at)}, capped at {run.cap} claims.{" "}
            {run.finished_at
              ? `Finished ${formatTime(run.finished_at)}.`
              : "Running."}
          </p>
          {run.todos.length === 0 ? (
            <p className="muted">The agent is planning its to-do list.</p>
          ) : (
            <ol className="todos" aria-label="To-do list">
              {run.todos.map((todo) => (
                <li key={todo.number}>
                  <TodoBadge status={todo.status} />
                  <span>{todo.content}</span>
                </li>
              ))}
            </ol>
          )}
          {run.summary && <p className="run-summary">{run.summary}</p>}
        </>
      )}
    </section>
  );
}
