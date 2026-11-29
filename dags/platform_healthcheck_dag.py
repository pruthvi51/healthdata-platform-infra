"""Sample Airflow 2.10 platform healthcheck DAG for the HealthData Platform."""

from __future__ import annotations

import socket
from datetime import UTC, datetime, timedelta
from typing import Any

DEFAULT_ENDPOINTS: tuple[tuple[str, str, int], ...] = (
    ("postgresql", "postgres", 5432),
    ("minio_s3", "minio", 9000),
    ("iceberg_rest", "iceberg-rest", 8181),
    ("otel_http", "otel-collector", 4318),
)


def probe_tcp_endpoint(host: str, port: int, timeout_seconds: float = 3.0) -> bool:
    """Check whether a platform service TCP socket accepts connections."""
    try:
        with socket.create_connection((host, port), timeout=timeout_seconds):
            return True
    except OSError:
        return False


def run_platform_healthcheck(**_context: Any) -> dict[str, bool]:
    """Probe core platform endpoints from the Airflow worker container."""
    results: dict[str, bool] = {}
    for service_name, host, port in DEFAULT_ENDPOINTS:
        results[service_name] = probe_tcp_endpoint(host, port)
    if not results.get("postgresql", False):
        msg = f"Primary metadata store unreachable: {results}"
        raise RuntimeError(msg)
    return results


try:
    from airflow import DAG
    from airflow.operators.python import PythonOperator
except ImportError:  # Allows importing/testing helper functions outside an Airflow container
    DAG = None  # type: ignore[assignment,misc]
    PythonOperator = None  # type: ignore[assignment,misc]

if DAG is not None and PythonOperator is not None:
    with DAG(
        dag_id="healthdata_platform_healthcheck",
        description="Periodic connectivity verification across HealthData Platform services",
        start_date=datetime(2026, 1, 1, tzinfo=UTC),
        schedule=timedelta(minutes=30),
        catchup=False,
        default_args={"owner": "healthdata-infra", "retries": 1},
        tags=["healthdata", "infra", "healthcheck"],
    ) as dag:
        PythonOperator(
            task_id="verify_platform_services",
            python_callable=run_platform_healthcheck,
        )
