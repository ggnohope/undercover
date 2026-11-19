import { useCallback } from "react";
import { fetchClaimHistory, fetchPolicy } from "./api";
import { formatDate, humanize, money } from "./format";
import { usePolled } from "./usePolled";

export function PolicyPanel({
  policyId,
  customerId,
}: Readonly<{ policyId: string; customerId: string }>) {
  const loadPolicy = useCallback(() => fetchPolicy(policyId), [policyId]);
  const loadHistory = useCallback(
    () => fetchClaimHistory(customerId),
    [customerId],
  );
  const { data: policy } = usePolled(loadPolicy, null);
  const { data: history } = usePolled(loadHistory, null);

  return (
    <section className="panel" aria-labelledby="policy-heading">
      <h2 id="policy-heading">Policy</h2>
      {policy && (
        <dl className="facts">
          <dt>Policy</dt>
          <dd className="mono">{policy.policy_id}</dd>
          <dt>Plan</dt>
          <dd>{policy.plan_details.name}</dd>
          <dt>Add-ons</dt>
          <dd>
            {policy.add_on_details.map((addOn) => addOn.name).join(", ") ||
              "None"}
          </dd>
          <dt>Trip</dt>
          <dd>
            {policy.trip.destination}, {formatDate(policy.trip.departs_on)} to{" "}
            {formatDate(policy.trip.returns_on)}
          </dd>
          <dt>Trip cost</dt>
          <dd className="mono">{money(policy.trip.trip_cost)}</dd>
          <dt>Travelers</dt>
          <dd>{policy.travelers.join(", ")}</dd>
          <dt>Bought</dt>
          <dd>{formatDate(policy.purchased_on)}</dd>
        </dl>
      )}
      <h3>Earlier claims</h3>
      {history?.length === 0 && <p className="muted">No earlier claims.</p>}
      {history && history.length > 0 && (
        <ul className="plain-list">
          {history.map((earlier) => (
            <li key={earlier.claim_id}>
              <span className="mono">{earlier.claim_id}</span>, filed{" "}
              {formatDate(earlier.filed_on)}: {humanize(earlier.claim_type)}.{" "}
              {earlier.summary}. {humanize(earlier.outcome)}, paid{" "}
              <span className="mono">{money(earlier.amount_paid)}</span>.
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
