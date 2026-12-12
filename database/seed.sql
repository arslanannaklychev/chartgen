INSERT INTO chartgen_meta.dataset_manifest (dataset_version, seed, reference_day)
VALUES ('erp-stock-v2', 20260131, DATE '2026-01-31')
ON CONFLICT (dataset_version) DO NOTHING;

DO $manifest$
BEGIN
    IF (SELECT count(*) FROM chartgen_meta.dataset_manifest) <> 1
        OR NOT EXISTS (
            SELECT 1 FROM chartgen_meta.dataset_manifest
            WHERE dataset_version = 'erp-stock-v2'
              AND seed = 20260131 AND reference_day = DATE '2026-01-31'
        )
    THEN
        RAISE EXCEPTION 'Версия или seed существующей учебной БД отличается от erp-stock-v2.';
    END IF;
END;
$manifest$;

-- Небольшой неизменяемый набор для ручной проверки и первых eval-кейсов.
-- SKU-A002 и SKU-A004 — разные товары с одинаковым названием «Бета» (дубль номенклатуры).
INSERT INTO synthetic.erp_products (item_key, item_group, item_name)
VALUES
    ('SKU-A001', 'Группа А', 'Альфа'),
    ('SKU-A002', 'Группа А', 'Бета'),
    ('SKU-A003', 'Группа А', 'Гамма'),
    ('SKU-A004', 'Группа А', 'Бета'),
    ('SKU-0142', 'Оборудование', 'Аппарат Орион М4')
ON CONFLICT (item_key) DO NOTHING;

INSERT INTO synthetic.erp_sale_lines (
    order_key, item_key, customer_key, operation_day, source_document_label,
    units_count, line_revenue, source_document_key, loaded_at
)
VALUES
    ('ORD-260108-01', 'SKU-A001', 6104, '2026-01-08', 'Реализация', 2, 18000.00, 'DOC-01', '2026-01-08 21:00'),
    ('ORD-260120-01', 'SKU-A001', 6105, '2026-01-20', 'Реализация', 3, 27000.00, 'DOC-02', '2026-01-20 21:00'),
    ('ORD-251228-01', 'SKU-A002', 6104, '2025-12-28', 'Реализация', 4, 24000.00, 'DOC-03', '2025-12-28 21:00'),
    ('ORD-260131-01', 'SKU-A003', 6105, '2026-01-31', 'Реализация', 1, 12000.00, 'DOC-04', '2026-01-31 21:00'),
    ('ORD-260112-01', 'SKU-A004', 6106, '2026-01-12', 'Реализация', 2, 12000.00, 'DOC-08', '2026-01-12 21:00'),
    ('ORD-260120-01', 'SKU-A001', 6105, '2026-02-02', 'Возврат', -1, -9000.00, 'DOC-05', '2026-02-02 21:00'),
    ('ORD-250214-071', 'SKU-0142', 6104, '2025-02-14', 'Реализация', 2, 18000.00, 'DOC-06', '2025-02-14 21:00'),
    ('ORD-250214-071', 'SKU-0142', 6104, '2025-02-16', 'Возврат', -1, -9000.00, 'DOC-07', '2025-02-16 21:00')
ON CONFLICT (order_key, source_document_key, item_key, operation_day) DO NOTHING;

INSERT INTO synthetic.inventory_snapshots (
    stock_day, item_key, item_title, measure_unit, on_hand_units, recorded_at
)
VALUES
    ('2026-01-15', 'SKU-A001', 'Альфа', 'шт.', 13, '2026-01-15 22:00'),
    ('2026-01-31', 'SKU-A001', 'Альфа', 'шт.', 7, '2026-01-31 22:00'),
    ('2026-02-02', 'SKU-A001', 'Альфа', 'шт.', 8, '2026-02-02 22:00'),
    ('2026-01-29', 'SKU-A002', 'Бета', 'шт.', 0, '2026-01-29 22:00'),
    ('2026-01-30', 'SKU-A004', 'Бета', 'шт.', 0, '2026-01-30 22:00'),
    ('2026-02-02', 'SKU-A003', 'Гамма', 'шт.', 9, '2026-02-02 22:00'),
    ('2025-02-14', 'SKU-0142', 'Аппарат Орион М4', 'шт.', 38, '2025-02-14 09:00'),
    ('2025-02-16', 'SKU-0142', 'Аппарат Орион М4', 'шт.', 37, '2025-02-16 22:00')
ON CONFLICT (stock_day, item_key) DO NOTHING;

-- Для остальных групп seed задаёт повторяемые объёмы, цены и пропуски.
CREATE TEMP TABLE generated_products ON COMMIT DROP AS
SELECT
    'SKU-G' || lpad(n::text, 3, '0') AS item_key,
    CASE WHEN n <= 6 THEN 'Группа Б' ELSE 'Группа В' END AS item_group,
    'Модуль ' || n::text AS item_name,
    get_byte(decode(md5(m.seed::text || ':' || n::text), 'hex'), 0) AS variation,
    m.reference_day
FROM chartgen_meta.dataset_manifest AS m
CROSS JOIN generate_series(1, 12) AS g(n);

INSERT INTO synthetic.erp_products (item_key, item_group, item_name)
SELECT item_key, item_group, item_name FROM generated_products
ON CONFLICT (item_key) DO NOTHING;

WITH sales AS (
    SELECT
        p.item_key,
        p.reference_day - 30 + d.day_offset AS sale_day,
        6104 + mod(p.variation + d.day_offset, 4) AS customer_key,
        CASE WHEN mod(p.variation + d.day_offset, 13) = 0 THEN -1
             ELSE 1 + mod(p.variation + d.day_offset, 5) END AS units,
        3000 + 100 * mod(p.variation, 40) AS unit_price,
        mod(p.variation + d.day_offset, 5) <> 0 AS has_document_details
    FROM generated_products AS p
    CROSS JOIN generate_series(0, 44) AS d(day_offset)
    WHERE mod(p.variation + 7 * d.day_offset, 6) = 0
)
INSERT INTO synthetic.erp_sale_lines (
    order_key, item_key, customer_key, operation_day, commission_detail,
    source_document_label, units_count, vat_amount, line_revenue, source_document_key, loaded_at
)
SELECT
    'ORD-' || to_char(sale_day, 'YYYYMMDD') || '-' || item_key,
    item_key, customer_key, sale_day,
    CASE WHEN has_document_details THEN 'Прямая продажа' END,
    CASE WHEN has_document_details AND units < 0 THEN 'Возврат'
         WHEN has_document_details THEN 'Реализация' END,
    units,
    CASE WHEN has_document_details THEN round(units * unit_price / 6.0, 2) END,
    units * unit_price,
    'DOC-' || to_char(sale_day, 'YYYYMMDD') || '-' || item_key,
    sale_day + time '21:00'
FROM sales
ON CONFLICT (order_key, source_document_key, item_key, operation_day) DO NOTHING;

INSERT INTO synthetic.inventory_snapshots (
    stock_day, item_key, item_title, measure_unit, on_hand_units, recorded_at
)
SELECT
    p.reference_day - 30 + d.day_offset,
    p.item_key,
    p.item_name,
    'шт.',
    mod(p.variation + 3 * d.day_offset, 41),
    (p.reference_day - 30 + d.day_offset) + time '22:00'
FROM generated_products AS p
CROSS JOIN generate_series(0, 42, 3) AS d(day_offset)
WHERE mod(p.variation + d.day_offset, 7) <> 0
ON CONFLICT (stock_day, item_key) DO NOTHING;
