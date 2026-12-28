# Optional Airflow development profile

Docker Compose runs one Airflow 2 scheduler with SequentialExecutor and local SQLite metadata. It has a one CPU and 2 GiB container limit. Docker Desktop and its Linux VM need additional memory and disk space for the image. The first pull needs network access. No webserver, broker or independent worker is required. Normal FastAPI startup never imports the DAG.

From the project root with Docker running, use the following commands.

```sh
docker compose --profile airflow config --quiet
docker compose --profile airflow up -d airflow
docker compose --profile airflow exec airflow airflow dags list-import-errors
docker compose --profile airflow exec airflow airflow dags trigger research_pipeline
docker compose --profile airflow logs --tail 50 airflow
```

Allow time for metadata migration and the first DAG scan before triggering. The daily UTC schedule has catchup disabled, one active run, one retry after a minute and three-minute task timeouts. Start precedes prepare_research, collect_research, verify_findings, generate_report, save_report and end. The verification task can request one more collection. Small mock states flow through XCom. The tasks call backend/app/scheduled.py and the same supervisor and agents as FastAPI.

This profile runs a fixed mock cold-storage study, independent of the API and MySQL. Reports go to data/scheduled/scheduled.json. A stable ID per DAG run prevents duplicate entries on save retries. The output directory must be writable by the container user. Scheduler metadata and logs are disposable inside the container. To stop and remove the development container while retaining saved reports, run `docker compose --profile airflow down`.

The offline pytest suite checks dependency order, timeouts, retry configuration and actual task functions using stand-in operators. A live scheduler smoke test requires the optional container.
