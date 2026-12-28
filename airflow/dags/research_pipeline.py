from datetime import datetime, timedelta, timezone

from airflow import DAG
from airflow.operators.empty import EmptyOperator
from airflow.operators.python import PythonOperator


def execute_stage(stage, previous, **context):
    from backend.app.scheduled import run_stage

    state = context["ti"].xcom_pull(task_ids=previous) if previous else None
    return run_stage(stage, state, context["run_id"])


with DAG(
    "research_pipeline", schedule="@daily", catchup=False, max_active_runs=1,
    start_date=datetime(2025, 1, 1, tzinfo=timezone.utc),
    default_args={"retries": 1, "retry_delay": timedelta(minutes=1),
                  "execution_timeout": timedelta(minutes=3)},
) as dag:
    upstream = EmptyOperator(task_id="start")
    previous = None
    for task_id, stage in [
        ("prepare_research", "planner"),
        ("collect_research", "researcher"),
        ("verify_findings", "fact_checker"),
        ("generate_report", "writer"),
        ("save_report", "save"),
    ]:
        task = PythonOperator(task_id=task_id, python_callable=execute_stage,
                              op_kwargs={"stage": stage, "previous": previous},
                              show_return_value_in_logs=False)
        upstream >> task
        upstream, previous = task, task_id
    upstream >> EmptyOperator(task_id="end")
