CREATE TABLE decisions_in_cents (
    claim_id TEXT PRIMARY KEY,
    decision TEXT NOT NULL,
    payout_cents INTEGER NOT NULL,
    reason TEXT NOT NULL,
    policy_section TEXT NOT NULL,
    decided_at TEXT NOT NULL
);
INSERT INTO decisions_in_cents
SELECT claim_id, decision, CAST(round(payout * 100) AS INTEGER), reason,
    policy_section, decided_at
FROM decisions;
DROP TABLE decisions;
ALTER TABLE decisions_in_cents RENAME TO decisions;

CREATE TABLE payments_in_cents (
    claim_id TEXT PRIMARY KEY,
    amount_cents INTEGER NOT NULL,
    paid_at TEXT NOT NULL
);
INSERT INTO payments_in_cents
SELECT claim_id, CAST(round(amount * 100) AS INTEGER), paid_at FROM payments;
DROP TABLE payments;
ALTER TABLE payments_in_cents RENAME TO payments;
