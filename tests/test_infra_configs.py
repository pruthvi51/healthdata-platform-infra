"""Static structural validation tests for Docker Compose, Spark, Airflow, Vault, OTel, and Grafana."""

from __future__ import annotations

import json
import socket
from pathlib import Path
from typing import Any

import yaml

from cli.infra_cli import REPO_ROOT, validate_platform_configs
from dags.platform_healthcheck_dag import probe_tcp_endpoint


def _load_compose() -> dict[str, Any]:
    return yaml.safe_load((REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8"))


def test_docker_compose_no_deprecated_version_and_standalone_profiles() -> None:
    compose = _load_compose()
    assert "version" not in compose

    services = compose["services"]
    # MinIO healthcheck uses curl live probe and minio-init waits on service_healthy
    assert services["minio"]["healthcheck"]["test"] == [
        "CMD",
        "curl",
        "-f",
        "http://localhost:9000/minio/health/live",
    ]
    assert services["minio-init"]["depends_on"]["minio"]["condition"] == "service_healthy"

    # Standalone profiles
    assert {"storage", "compute", "all"}.issubset(set(services["minio"]["profiles"]))
    assert {"storage", "compute", "all"}.issubset(set(services["minio-init"]["profiles"]))
    assert {"storage", "sources", "orchestration", "all"}.issubset(
        set(services["postgres"]["profiles"])
    )


def test_spark_iceberg_minio_configuration() -> None:
    compose = _load_compose()
    services = compose["services"]

    for svc_name in ("spark-master", "spark-worker-1", "spark-worker-2"):
        env = services[svc_name]["environment"]
        assert env["AWS_ACCESS_KEY_ID"] == "admin"
        assert env["AWS_SECRET_ACCESS_KEY"] == "password123"
        assert env["AWS_REGION"] == "us-east-1"

    assert "org.apache.spark.deploy.master.Master" in services["spark-master"]["command"]
    assert "--webui-port 8081" in services["spark-worker-1"]["command"]
    assert "--webui-port 8082" in services["spark-worker-2"]["command"]
    assert "spark-master" in services["spark-worker-1"]["depends_on"]
    assert "spark-master" in services["spark-worker-2"]["depends_on"]

    spark_conf = (REPO_ROOT / "config/spark/spark-defaults.conf").read_text(encoding="utf-8")
    assert "org.apache.iceberg:iceberg-spark-runtime-3.5_2.12:1.5.2" in spark_conf
    assert "org.apache.iceberg:iceberg-aws-bundle:1.5.2" in spark_conf
    assert "s3://iceberg-warehouse/" in spark_conf
    assert "s3a://iceberg-warehouse/" not in spark_conf


def test_airflow_and_vault_hardening() -> None:
    compose = _load_compose()
    services = compose["services"]

    web = services["airflow-webserver"]
    sched = services["airflow-scheduler"]

    for af_svc in (web, sched):
        assert af_svc["depends_on"]["postgres"]["condition"] == "service_healthy"
        assert (
            af_svc["depends_on"]["airflow-init"]["condition"]
            == "service_completed_successfully"
        )
        assert "./dags:/opt/airflow/dags" in af_svc["volumes"]

    assert (
        web["environment"]["AIRFLOW__WEBSERVER__SECRET_KEY"]
        == sched["environment"]["AIRFLOW__WEBSERVER__SECRET_KEY"]
    )
    assert "IPC_LOCK" in services["vault"]["cap_add"]


def test_otel_lgtm_stack_and_collector_pipelines() -> None:
    compose = _load_compose()
    services = compose["services"]

    for obs_svc in ("otel-collector", "prometheus", "loki", "tempo", "grafana"):
        assert obs_svc in services
        assert {"observability", "all"}.issubset(set(services[obs_svc]["profiles"]))

    otel_cfg = yaml.safe_load(
        (REPO_ROOT / "config/otel/otel-collector-config.yaml").read_text(encoding="utf-8")
    )
    assert "logging" not in otel_cfg["exporters"]
    assert "debug" in otel_cfg["exporters"]
    assert "otlp/tempo" in otel_cfg["service"]["pipelines"]["traces"]["exporters"]
    assert "prometheus" in otel_cfg["service"]["pipelines"]["metrics"]["exporters"]
    assert "loki" in otel_cfg["service"]["pipelines"]["logs"]["exporters"]

    prom_cfg = yaml.safe_load(
        (REPO_ROOT / "config/prometheus/prometheus.yml").read_text(encoding="utf-8")
    )
    targets = [
        t
        for job in prom_cfg["scrape_configs"]
        for sc in job["static_configs"]
        for t in sc["targets"]
    ]
    assert "otel-collector:8889" in targets


def test_grafana_datasources_and_provisioned_dashboards() -> None:
    ds_cfg = yaml.safe_load(
        (REPO_ROOT / "config/grafana/provisioning/datasources/datasources.yaml").read_text(
            encoding="utf-8"
        )
    )
    by_type = {d["type"]: d for d in ds_cfg["datasources"]}
    assert by_type["prometheus"]["url"] == "http://prometheus:9090"
    assert by_type["loki"]["url"] == "http://loki:3100"
    assert by_type["tempo"]["url"] == "http://tempo:3200"

    valid_uids = {d["uid"] for d in ds_cfg["datasources"]}
    dash_dir: Path = REPO_ROOT / "config/grafana/provisioning/dashboards"
    dash_files = sorted(dash_dir.glob("*.json"))
    assert len(dash_files) >= 2

    for dash_file in dash_files:
        payload = json.loads(dash_file.read_text(encoding="utf-8"))
        assert payload["uid"]
        assert payload["title"]
        assert len(payload["panels"]) >= 5
        for panel in payload["panels"]:
            ds_uid = panel["datasource"]["uid"]
            assert ds_uid in valid_uids

    checks = validate_platform_configs(REPO_ROOT)
    assert all(c.passed for c in checks)


def test_airflow_healthcheck_dag_probe_helpers() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]
        assert probe_tcp_endpoint("127.0.0.1", port, timeout_seconds=0.5) is True

    assert probe_tcp_endpoint("127.0.0.1", 1, timeout_seconds=0.1) is False
