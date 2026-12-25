-- Phase 4: one row per rule and flagged order item.
CREATE TABLE IF NOT EXISTS audit_findings (
    rule_name   TEXT NOT NULL,
    po_item_id  TEXT NOT NULL,
    PRIMARY KEY (rule_name, po_item_id)
);

TRUNCATE audit_findings;
