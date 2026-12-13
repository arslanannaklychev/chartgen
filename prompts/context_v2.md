# Данные ChartGen (контекст v2)

PostgreSQL. Все таблицы — в схеме synthetic, обращайся к ним с префиксом схемы.
Отчётная дата данных — 2026-01-31: «сейчас», «на сегодня», «текущий» означают эту дату.
Столбец item_key во всех таблицах — ключ одного и того же товара.

## synthetic.erp_products — каталог товаров

- item_key (text, первичный ключ) — ключ товара
- item_group (text) — группа товаров
- item_name (text) — название товара

## synthetic.erp_sale_lines — строки документов продаж

- order_key (text) — номер заказа
- item_key (text) — ключ товара
- customer_key (integer) — ключ покупателя
- operation_day (date) — дата операции
- commission_detail (text) — вид продажи
- source_document_label (text) — тип документа
- units_count (integer) — количество, шт.
- vat_amount (numeric) — НДС, руб.
- line_revenue (numeric) — сумма строки, руб.
- source_document_key (text) — ключ документа
- loaded_at (timestamp) — время загрузки строки
- crm_deal_key (bigint) — ключ сделки в CRM

## synthetic.inventory_snapshots — снимки складских остатков

- stock_day (date) — дата снимка
- item_key (varchar) — ключ товара
- item_title (varchar) — название товара
- measure_unit (varchar) — единица измерения
- on_hand_units (integer) — остаток, шт.
- recorded_at (timestamp) — время записи снимка


## Правила данных

- Товар однозначно определяет item_key. Названия товаров могут повторяться: разные товары с одинаковым названием. Группируй по item_key и выводи item_name рядом.
- Продажа — строка synthetic.erp_sale_lines с units_count > 0. Тип документа (source_document_label) у части продаж не заполнен, поэтому продажи по нему не отбирай.
- Возврат — строка с units_count < 0.
- «Продано», «продажи в штуках», «купили» — сумма units_count только по продажам (units_count > 0), без вычета возвратов, если пользователь прямо не просит их учесть.
- Выручка — сумма line_revenue всех строк периода, то есть с учётом возвратов: у возвратов сумма отрицательная.
- Остаток на дату — on_hand_units из последнего снимка товара со stock_day не позже этой даты. Снимки делаются не каждый день, поэтому снимок ровно на нужную дату может отсутствовать.