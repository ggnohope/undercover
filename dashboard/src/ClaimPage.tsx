import { useCallback } from "react";
import { fetchClaim, fetchSteps } from "./api";
import { StatusBadge } from "./Badges";
import { DecisionPanel } from "./DecisionPanel";
import { formatDate, humanize, money } from "./format";
import { PolicyPanel } from "./PolicyPanel";
import { ReadingPanel } from "./ReadingPanel";
import { SignOffPanel } from "./SignOffPanel";
import { StepList } from "./StepList";
import { usePolled } from "./usePolled";

const EVERY_2_SECONDS = 2000;

export function ClaimPage({ claimId }: Readonly<{ claimId: string }>) {
  const loadClaim = useCallback(() => fetchClaim(claimId), [claimId]);
  const loadSteps = useCallback(() => fetchSteps(claimId), [claimId]);
  const {
    data: claim,
    failed,
    refresh,
  } = usePolled(loadClaim, EVERY_2_SECONDS);
  const { data: steps } = usePolled(loadSteps, EVERY_2_SECONDS);

  if (!claim) {
    return failed ? (
      <p className="alert" role="alert">
        Claim {claimId} could not be loaded.
      </p>
    ) : (
      <p>Loading claim...</p>
    );
  }

  return (
    <>
      <p>
        <a href="#/">Back to the queue</a>
      </p>
      <div className="claim-title">
        <h1 className="mono">{claim.claim_id}</h1>
        <StatusBadge status={claim.status} />
      </div>
      <p className="muted">
        {claim.customer_name}. {humanize(claim.claim_type)} in{" "}
        {claim.incident_location} on {formatDate(claim.incident_date)},
        submitted {formatDate(claim.submitted_on)}.
      </p>
      <div className="claim-layout">
        <div>
          <section className="panel" aria-labelledby="story-heading">
            <h2 id="story-heading">{claim.summary}</h2>
            <p>{claim.story}</p>
          </section>
          <section className="panel" aria-labelledby="items-heading">
            <h2 id="items-heading">Items claimed</h2>
            <table>
              <thead>
                <tr>
                  <th scope="col">Item</th>
                  <th scope="col">Category</th>
                  <th scope="col" className="number">
                    Amount
                  </th>
                </tr>
              </thead>
              <tbody>
                {claim.items.map((item) => (
                  <tr key={item.description}>
                    <td>{item.description}</td>
                    <td>{humanize(item.category)}</td>
                    <td className="number">{money(item.amount)}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr>
                  <th scope="row" colSpan={2}>
                    Total claimed
                  </th>
                  <td className="number">{money(claim.amount_claimed)}</td>
                </tr>
              </tfoot>
            </table>
          </section>
          <section className="panel" aria-labelledby="documents-heading">
            <h2 id="documents-heading">Documents</h2>
            {claim.documents.map((document) => (
              <article className="document" key={document.name}>
                <h3>{document.name}</h3>
                <p className="muted">{humanize(document.type)}</p>
                <p>{document.content}</p>
              </article>
            ))}
          </section>
          <PolicyPanel
            policyId={claim.policy_id}
            customerId={claim.customer_id}
          />
        </div>
        <div>
          <DecisionPanel claim={claim} />
          {claim.status === "awaiting_sign_off" && (
            <SignOffPanel claim={claim} onSignedOff={refresh} />
          )}
          <ReadingPanel sectionsRead={claim.sections_read} />
          <StepList steps={steps ?? []} status={claim.status} />
        </div>
      </div>
    </>
  );
}
