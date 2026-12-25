-- RULE 3: Same person ordered and received
-- Only humans: batch users are automatic jobs, and 'NONE' means no user is known.
-- One join is enough, because both users are the same person.
SELECT f.po_item_id
FROM fact_po_item f
JOIN dim_user u ON u.user_id = f.created_by
WHERE f.status = 'simple'
  AND f.created_by = f.goods_received_by
  AND u.user_type = 'human';
