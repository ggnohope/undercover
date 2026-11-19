import { useState } from "react";
import type { Claim } from "./api";
import { fetchHandlers, signOff } from "./api";
import { money } from "./format";
import { usePolled } from "./usePolled";

export function SignOffPanel({
  claim,
  onSignedOff,
}: Readonly<{ claim: Claim; onSignedOff: () => void }>) {
  const { data: handlers } = usePolled(fetchHandlers, null);
  const [chosen, setChosen] = useState("");
  const [sending, setSending] = useState(false);
  const [failed, setFailed] = useState(false);
  const handlerId = chosen === "" ? (handlers?.[0]?.handler_id ?? "") : chosen;
  const payout = claim.decision?.payout ?? 0;

  const submit = () => {
    setSending(true);
    setFailed(false);
    signOff(claim.claim_id, handlerId).then(onSignedOff, () => {
      setSending(false);
      setFailed(true);
    });
  };

  return (
    <section className="panel" aria-labelledby="sign-off-heading">
      <h2 id="sign-off-heading">Sign-off</h2>
      <p>A payout over $1,000.00 is paid only once a handler signs it off.</p>
      <div className="sign-off">
        <label>
          Handler{" "}
          <select
            value={handlerId}
            onChange={(event) => {
              setChosen(event.target.value);
            }}
          >
            {handlers?.map((handler) => (
              <option key={handler.handler_id} value={handler.handler_id}>
                {handler.name}
              </option>
            ))}
          </select>
        </label>
        <button type="button" onClick={submit} disabled={sending || !handlerId}>
          Sign off and pay {money(payout)}
        </button>
      </div>
      {failed && (
        <p className="alert" role="alert">
          The sign-off did not go through. Please try again.
        </p>
      )}
    </section>
  );
}
