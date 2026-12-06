CREATE TABLE todos_by_claim (
    run_id INTEGER NOT NULL,
    number INTEGER NOT NULL,
    claim_id TEXT NOT NULL,
    content TEXT NOT NULL,
    PRIMARY KEY (run_id, number)
);
INSERT INTO todos_by_claim
SELECT run_id, number, substr(content, 1, instr(content, ':') - 1), content
FROM todos
WHERE content LIKE 'CLM-%:%';
DROP TABLE todos;
ALTER TABLE todos_by_claim RENAME TO todos;
