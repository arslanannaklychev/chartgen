from airflow.providers.postgres.hooks.postgres import PostgresHook
from airflow.sdk import dag, task


@dag(schedule=None)
def chartgen_db_smoke():
    @task
    def count_products():
        hook = PostgresHook(postgres_conn_id="chartgen_postgres")
        row = hook.get_first("SELECT count(*) FROM synthetic.erp_products")
        print(f"products = {row[0]}")

    count_products()


chartgen_db_smoke()