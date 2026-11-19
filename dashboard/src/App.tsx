import { useEffect, useState } from "react";
import { ClaimPage } from "./ClaimPage";
import { InstructionsPage } from "./InstructionsPage";
import { QueuePage } from "./QueuePage";

function useHash(): string {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const onChange = () => {
      setHash(window.location.hash);
    };
    window.addEventListener("hashchange", onChange);
    return () => {
      window.removeEventListener("hashchange", onChange);
    };
  }, []);
  return hash;
}

export function App() {
  const hash = useHash();
  const onInstructions = hash === "#/instructions";
  const claimId = /^#\/claims\/(.+)$/.exec(hash)?.[1];

  return (
    <>
      <header className="header">
        <p className="brand">UnderCover</p>
        <span className="tagline">Claims pilot</span>
        <nav className="nav" aria-label="Main">
          <a
            href="#/"
            aria-current={claimId || onInstructions ? undefined : "page"}
          >
            Queue
          </a>
          <a
            href="#/instructions"
            aria-current={onInstructions ? "page" : undefined}
          >
            Instructions
          </a>
        </nav>
      </header>
      <main className="page">
        {claimId && <ClaimPage key={claimId} claimId={claimId} />}
        {onInstructions && <InstructionsPage />}
        {!claimId && !onInstructions && <QueuePage />}
      </main>
    </>
  );
}
