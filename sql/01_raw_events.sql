-- Raw layer: one row per event, values exactly as in the source file.
-- Everything from the source is TEXT on purpose. Types are fixed in Phase 2.
CREATE TABLE IF NOT EXISTS raw_events (
    case_concept_name               TEXT    NOT NULL,  -- order item id
    case_purchasing_document        TEXT,
    case_item                       TEXT,
    case_item_type                  TEXT,
    case_item_category              TEXT,
    case_document_type              TEXT,
    case_purch_doc_category_name    TEXT,
    case_company                    TEXT,
    case_source                     TEXT,
    case_vendor                     TEXT,
    case_name                       TEXT,
    case_spend_classification_text  TEXT,
    case_spend_area_text            TEXT,
    case_sub_spend_area_text        TEXT,
    case_gr_based_inv_verif         TEXT,
    case_goods_receipt              TEXT,
    event_index                     INTEGER NOT NULL,  -- position inside the order item
    event_concept_name              TEXT,
    event_time_timestamp            TEXT,              -- kept as text: no time zone shift
    event_org_resource              TEXT,
    event_user                      TEXT,
    event_cumulative_net_worth_eur  TEXT,
    PRIMARY KEY (case_concept_name, event_index)       -- the database refuses duplicates
);
