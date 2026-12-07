DO $reader$
DECLARE
    existing_reader pg_catalog.pg_roles%ROWTYPE;
BEGIN
    SELECT * INTO existing_reader FROM pg_catalog.pg_roles WHERE rolname = 'chartgen_synth_reader';

    IF NOT FOUND THEN
        CREATE ROLE chartgen_synth_reader NOLOGIN;
        COMMENT ON ROLE chartgen_synth_reader IS 'ChartGen synthetic reader';
    ELSIF pg_catalog.shobj_description(existing_reader.oid, 'pg_authid')
              IS DISTINCT FROM 'ChartGen synthetic reader'
       OR existing_reader.rolcanlogin OR existing_reader.rolsuper
       OR existing_reader.rolcreaterole OR existing_reader.rolcreatedb
       OR existing_reader.rolreplication OR existing_reader.rolbypassrls
       OR EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members WHERE member = existing_reader.oid)
    THEN
        RAISE EXCEPTION 'Роль chartgen_synth_reader уже существует с неожиданными правами или назначением.';
    END IF;
END;
$reader$;

REVOKE ALL ON DATABASE chartgen_synthetic FROM PUBLIC;
REVOKE ALL ON SCHEMA public, chartgen_meta FROM PUBLIC;
GRANT CONNECT ON DATABASE chartgen_synthetic TO chartgen_synth_reader;
GRANT USAGE ON SCHEMA synthetic TO chartgen_synth_reader;
GRANT SELECT ON synthetic.erp_products, synthetic.erp_sale_lines, synthetic.inventory_snapshots
    TO chartgen_synth_reader;
