CREATE SCHEMA IF NOT EXISTS synthetic;
CREATE SCHEMA IF NOT EXISTS chartgen_meta;

CREATE TABLE IF NOT EXISTS synthetic.erp_products (
    item_key text PRIMARY KEY,
    item_group text,
    item_name text
);

CREATE TABLE IF NOT EXISTS synthetic.erp_sale_lines (
    order_key text NOT NULL,
    item_key text NOT NULL,
    customer_key integer NOT NULL,
    operation_day date NOT NULL,
    commission_detail text,
    source_document_label text,
    units_count integer,
    vat_amount numeric(10, 2),
    line_revenue numeric(10, 2),
    source_document_key text NOT NULL,
    loaded_at timestamp without time zone,
    crm_deal_key bigint,
    PRIMARY KEY (order_key, source_document_key, item_key, operation_day)
);

CREATE TABLE IF NOT EXISTS synthetic.inventory_snapshots (
    stock_day date NOT NULL,
    item_key varchar(50) NOT NULL,
    item_title varchar(255),
    measure_unit varchar(10),
    on_hand_units integer,
    recorded_at timestamp without time zone NOT NULL,
    PRIMARY KEY (stock_day, item_key)
);

CREATE TABLE IF NOT EXISTS chartgen_meta.dataset_manifest (
    dataset_version text PRIMARY KEY,
    seed integer NOT NULL,
    reference_day date NOT NULL
);
