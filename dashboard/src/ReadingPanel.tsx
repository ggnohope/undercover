import type { SectionRead } from "./api";
import { DOCUMENT_LABELS, formatTime } from "./format";

export function ReadingPanel({
  sectionsRead,
}: Readonly<{ sectionsRead: SectionRead[] }>) {
  return (
    <section className="panel" aria-labelledby="reading-heading">
      <h2 id="reading-heading">What the agent read</h2>
      {sectionsRead.length === 0 ? (
        <p className="muted">Nothing read yet.</p>
      ) : (
        <ol className="reads">
          {sectionsRead.map((read) => (
            <li key={`${read.read_at}-${read.document}-${read.number}`}>
              <span className="mono muted">{formatTime(read.read_at)}</span>
              <span>
                {DOCUMENT_LABELS[read.document]}, {read.number}. {read.title}
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
