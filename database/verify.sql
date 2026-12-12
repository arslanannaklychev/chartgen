CREATE TEMP VIEW january_sales_and_stock AS
WITH cutoff AS (
    SELECT reference_day, date_trunc('month', reference_day::timestamp)::date AS month_start
    FROM chartgen_meta.dataset_manifest
    WHERE dataset_version = 'erp-stock-v2'
), sales_by_item AS (
    SELECT s.item_key, sum(s.units_count) AS sold_units
    FROM synthetic.erp_sale_lines AS s
    CROSS JOIN cutoff AS c
    WHERE s.operation_day BETWEEN c.month_start AND c.reference_day
      AND s.units_count > 0
    GROUP BY s.item_key
)
SELECT
    p.item_key,
    p.item_name,
    coalesce(s.sold_units, 0) AS sold_units,
    stock.on_hand_units
FROM synthetic.erp_products AS p
CROSS JOIN cutoff AS c
LEFT JOIN sales_by_item AS s ON s.item_key = p.item_key
LEFT JOIN LATERAL (
    SELECT i.on_hand_units
    FROM synthetic.inventory_snapshots AS i
    WHERE i.item_key = p.item_key AND i.stock_day <= c.reference_day
    ORDER BY i.stock_day DESC
    LIMIT 1
) AS stock ON true
WHERE p.item_group = 'Группа А';

DO $checks$
DECLARE
    actual jsonb;
    sale_and_stock_tables text[] := ARRAY[
        'synthetic.erp_products', 'synthetic.erp_sale_lines', 'synthetic.inventory_snapshots'
    ];
    table_name text;
BEGIN
    SELECT jsonb_agg(jsonb_build_array(item_key, item_name, sold_units, on_hand_units) ORDER BY item_key)
    INTO actual
    FROM january_sales_and_stock;

    IF actual IS DISTINCT FROM
        '[["SKU-A001","Альфа",5,7],["SKU-A002","Бета",0,0],["SKU-A003","Гамма",1,null],["SKU-A004","Бета",2,0]]'::jsonb
    THEN
        RAISE EXCEPTION 'Эталон за январь 2026 не совпал: %', actual;
    END IF;

    IF EXISTS (
        SELECT item_key FROM synthetic.erp_sale_lines
        UNION
        SELECT item_key FROM synthetic.inventory_snapshots
        EXCEPT
        SELECT item_key FROM synthetic.erp_products
    ) THEN
        RAISE EXCEPTION 'У продажи или остатка найден ключ товара вне каталога.';
    END IF;

    FOREACH table_name IN ARRAY sale_and_stock_tables LOOP
        IF NOT has_table_privilege('chartgen_synth_reader', table_name, 'SELECT')
           OR has_table_privilege('chartgen_synth_reader', table_name, 'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
        THEN
            RAISE EXCEPTION 'Некорректные права роли чтения на %.', table_name;
        END IF;
    END LOOP;

    IF NOT has_database_privilege('chartgen_synth_reader', current_database(), 'CONNECT')
       OR has_database_privilege('chartgen_synth_reader', current_database(), 'CREATE,TEMP')
       OR NOT has_schema_privilege('chartgen_synth_reader', 'synthetic', 'USAGE')
       OR has_schema_privilege('chartgen_synth_reader', 'synthetic', 'CREATE')
       OR has_schema_privilege('chartgen_synth_reader', 'chartgen_meta', 'USAGE,CREATE')
    THEN
        RAISE EXCEPTION 'Некорректные права роли чтения на БД или схему.';
    END IF;
END;
$checks$;

SELECT item_key, item_name, sold_units, coalesce(on_hand_units::text, 'NULL') AS on_hand_units
FROM january_sales_and_stock
ORDER BY item_key;

SELECT dataset_version, seed, reference_day,
    (SELECT count(*) FROM synthetic.erp_products) AS products,
    (SELECT count(*) FROM synthetic.erp_sale_lines) AS sale_lines,
    (SELECT count(*) FROM synthetic.inventory_snapshots) AS snapshots
FROM chartgen_meta.dataset_manifest;

DROP VIEW pg_temp.january_sales_and_stock;