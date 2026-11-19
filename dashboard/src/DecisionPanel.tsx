import type { Claim } from "./api";
import { DecisionBadge } from "./Badges";
import { formatDate, money } from "./format";

export function DecisionPanel({ claim }: Readonly<{ claim: Claim }>) {
  const { decision, payment, sign_off: signOff } = claim;

  return (
    <section className="panel" aria-labelledby="decision-heading">
      <h2 id="decision-heading">Decision</h2>
      {decision ? (
        <>
          <p className="decision-line">
            <DecisionBadge decision={decision.decision} />
            <span className="payout">{money(decision.payout)}</span>
          </p>
          <p>{decision.reason}</p>
          <p className="muted">Policy section: {decision.policy_section}</p>
          {payment && (
            <p className="paid">
              Paid {money(payment.amount)} on {formatDate(payment.paid_at)}
            </p>
          )}
          {!payment && decision.decision === "approve" && (
            <p className="muted">Not paid</p>
          )}
          {signOff && (
            <p>
              Signed off by {signOff.handler_name} on{" "}
              {formatDate(signOff.signed_off_at)}
            </p>
          )}
        </>
      ) : (
        <p className="muted">No decision yet.</p>
      )}
    </section>
  );
}
