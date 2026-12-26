-- The read-only user may read only the approved tables, nothing else.
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM procurement_reader;
GRANT USAGE ON SCHEMA public TO procurement_reader;
GRANT SELECT ON fact_po_item, dim_vendor, dim_user, dim_date, audit_findings, audit_priority TO procurement_reader;
