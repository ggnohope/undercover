import { fetchInstructions } from "./api";
import { usePolled } from "./usePolled";

export function InstructionsPage() {
  const { data: instructions, failed } = usePolled(fetchInstructions, null);

  return (
    <>
      <h1>Agent instructions</h1>
      <p className="muted">
        Read only. The agent loads these instructions at the start of every
        claim.
      </p>
      {failed && (
        <p className="alert" role="alert">
          The instructions could not be loaded.
        </p>
      )}
      {instructions && (
        <div className="panel">
          <pre className="instructions">{instructions}</pre>
        </div>
      )}
    </>
  );
}
