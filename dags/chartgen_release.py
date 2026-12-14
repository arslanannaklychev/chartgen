"""Выпуск ChartGen: prepare → evaluate → validate → publish."""
from datetime import datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param

RELEASE_ID = (
    "{{ params.release_id or run_id | replace(':', '') | replace('+', '') | replace('.', '') }}"
)


def step(name: str, extra: str = "") -> str:
    return (f"cd /opt/chartgen && /opt/chartgen-venv/bin/python -m pipeline.{name} "
            f"--release-id {RELEASE_ID}{extra}")
    
with DAG(
    dag_id="chartgen_release",
    description="Оценка и выпуск версии ChartGen",
    schedule=None,
    start_date=datetime(2026, 12, 1),
    catchup=False,
    max_active_runs=1,
    params={
        "release_id": Param("", type="string", description="Пусто — взять из имени запуска"),
        "mode": Param("agent", enum=["agent", "baseline"]),
        "system": Param("v1", type="string"),
        "context": Param("v2", type="string"),
    },
    tags=["chartgen"],
) as dag:
    prepare = BashOperator(
        task_id="prepare",
        bash_command=step("prepare", " --mode {{ params.mode }} --system {{ params.system }}"
                                     " --context {{ params.context }}"),
    )
    evaluate = BashOperator(
        task_id="evaluate",
        bash_command=step("evaluate"),
        retries=1,
        retry_delay=timedelta(seconds=30),
    )
    validate = BashOperator(task_id="validate", bash_command=step("validate"))
    publish = BashOperator(task_id="publish", bash_command=step("publish"))

    prepare >> evaluate >> validate >> publish