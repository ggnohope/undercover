import { fetchInstructions } from "./api";
import { usePolled } from "./usePolled";

const loadQueue = () => fetchInstructions("queue");
const loadClaim = () => fetchInstructions("claim");

function Instructions({
  title,
  load,
}: Readonly<{ title: string; load: () => Promise<string> }>) {
  const { data: instructions, failed } = usePolled(load, null);
  const id = title.toLowerCase().replaceAll(" ", "-");

  return (
    <section className="panel" aria-labelledby={id}>
      <h2 id={id}>{title}</h2>
      {failed && (
        <p className="alert" role="alert">
          These instructions could not be loaded.
        </p>
      )}
      {instructions && <pre className="instructions">{instructions}</pre>}
    </section>
  );
}

export function InstructionsPage() {
  return (
    <>
      <h1>Agent instructions</h1>
      <p className="muted">
        Read only. The agent loads these instructions at the start of every run
        and every claim.
      </p>
      <Instructions title="Running the queue" load={loadQueue} />
      <Instructions title="Working a claim" load={loadClaim} />
    </>
  );
}
