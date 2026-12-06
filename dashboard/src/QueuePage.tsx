import type { Status } from "./api";
import { fetchClaims } from "./api";
import { DecisionBadge, StatusBadge } from "./Badges";
import { formatDate, humanize, money } from "./format";
import { RunPanel } from "./RunPanel";
import { QUEUE_MS, usePolled } from "./usePolled";

const STATUSES: Status[] = [
  "waiting",
  "in_progress",
  "awaiting_sign_off",
  "decided",
];

export function QueuePage() {
  const { data: claims, failed } = usePolled(fetchClaims, QUEUE_MS);

  return (
    <>
      <h1>Claims queue</h1>
      {failed && (
        <p className="alert" role="alert">
          The claims could not be loaded. Check that the backend is running.
        </p>
      )}
      {!claims && !failed && <p>Loading claims...</p>}
      {claims && (
        <>
          <dl className="counts">
            {STATUSES.map((status) => (
              <div className="panel count" key={status}>
                <dt>
                  <StatusBadge status={status} />
                </dt>
                <dd data-testid={`count-${status}`}>
                  {claims.filter((claim) => claim.status === status).length}
                </dd>
              </div>
            ))}
          </dl>
          <RunPanel />
          <div className="panel table-wrap">
            <table>
              <caption className="muted">
                {claims.length} claims, refreshed every 5 seconds
              </caption>
              <thead>
                <tr>
                  <th scope="col">Claim</th>
                  <th scope="col">Customer</th>
                  <th scope="col">Type</th>
                  <th scope="col" className="number">
                    Claimed
                  </th>
                  <th scope="col">Submitted</th>
                  <th scope="col">Status</th>
                  <th scope="col">Decision</th>
                  <th scope="col" className="number">
                    Payout
                  </th>
                </tr>
              </thead>
              <tbody>
                {claims.map((claim) => (
                  <tr key={claim.claim_id}>
                    <td>
                      <a className="mono" href={`#/claims/${claim.claim_id}`}>
                        {claim.claim_id}
                      </a>
                    </td>
                    <td>{claim.customer_name}</td>
                    <td>{humanize(claim.claim_type)}</td>
                    <td className="number">{money(claim.amount_claimed)}</td>
                    <td>{formatDate(claim.submitted_on)}</td>
                    <td>
                      <StatusBadge status={claim.status} />
                    </td>
                    <td>
                      {claim.decision && (
                        <DecisionBadge decision={claim.decision} />
                      )}
                    </td>
                    <td className="number">
                      {claim.payout === null ? "" : money(claim.payout)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}
