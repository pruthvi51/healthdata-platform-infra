"""Unit and integration tests for multi-target database and MinIO seeder."""

from __future__ import annotations

import sys
import types
from pathlib import Path
from typing import Any

import pytest

from generator.seed_databases import (
    SYNTHEA_TABLES,
    SeederError,
    generate_ddl,
    run_seed,
)
from generator.seed_databases import (
    main as seeder_main,
)
from generator.synth_generator import generate_dataset


def test_dry_run_seeder_and_ddl_dump(tmp_path: Path) -> None:
    cohort_dir = tmp_path / "cohort"
    sql_dump = tmp_path / "sql" / "postgres_ddl.sql"
    generate_dataset(num_patients=15, output_dir=cohort_dir, seed=7)

    rc = seeder_main(
        [
            "--data-dir",
            str(cohort_dir),
            "--target",
            "dry-run",
            "--dump-sql",
            str(sql_dump),
        ]
    )
    assert rc == 0
    assert sql_dump.exists()
    sql_text = sql_dump.read_text(encoding="utf-8")
    assert "CREATE SCHEMA IF NOT EXISTS raw_ehr;" in sql_text
    for tbl in SYNTHEA_TABLES:
        assert f"CREATE TABLE IF NOT EXISTS raw_ehr.{tbl.table_name}" in sql_text


def test_generate_ddl_dialects() -> None:
    pg_ddl = generate_ddl("postgres")
    mssql_ddl = generate_ddl("sqlserver")
    oracle_ddl = generate_ddl("oracle")

    assert "TIMESTAMP" in pg_ddl
    assert "DATETIME2" in mssql_ddl
    assert "VARCHAR2(64) PRIMARY KEY" in oracle_ddl
    for tbl in SYNTHEA_TABLES:
        assert tbl.table_name in pg_ddl
        assert tbl.table_name in mssql_ddl
        assert tbl.table_name in oracle_ddl


def test_seeder_fails_with_nonzero_exit_on_missing_directory(tmp_path: Path) -> None:
    missing_dir = tmp_path / "does_not_exist"
    rc = seeder_main(["--data-dir", str(missing_dir), "--target", "dry-run"])
    assert rc == 1


def test_seeder_fails_when_csv_file_missing(tmp_path: Path) -> None:
    partial_dir = tmp_path / "partial"
    generate_dataset(num_patients=5, output_dir=partial_dir, seed=3)
    (partial_dir / "claims.csv").unlink()

    with pytest.raises(SeederError, match="claims.csv"):
        run_seed(data_dir=partial_dir, target="dry-run")


def test_minio_seeder_with_mocked_s3_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cohort_dir = tmp_path / "s3_cohort"
    generate_dataset(num_patients=6, output_dir=cohort_dir, seed=11, export_fhir=True)

    uploaded_calls: list[tuple[str, str, str]] = []
    created_buckets: list[str] = []

    class FakeS3Client:
        def list_buckets(self) -> dict[str, list[dict[str, str]]]:
            return {"Buckets": []}

        def create_bucket(self, *, Bucket: str) -> None:
            created_buckets.append(Bucket)

        def upload_file(self, filename: str, bucket: str, key: str) -> None:
            uploaded_calls.append((filename, bucket, key))

    fake_boto3 = types.ModuleType("boto3")
    fake_boto3.client = lambda *_a, **_kw: FakeS3Client()  # type: ignore[attr-defined]

    fake_botocore = types.ModuleType("botocore")
    fake_botocore_exc = types.ModuleType("botocore.exceptions")

    class FakeBotoError(Exception):
        """Stub botocore base error."""

    fake_botocore_exc.BotoCoreError = FakeBotoError  # type: ignore[attr-defined]
    fake_botocore_exc.ClientError = FakeBotoError  # type: ignore[attr-defined]

    monkeypatch.setitem(sys.modules, "boto3", fake_boto3)
    monkeypatch.setitem(sys.modules, "botocore", fake_botocore)
    monkeypatch.setitem(sys.modules, "botocore.exceptions", fake_botocore_exc)

    res: Any = run_seed(
        data_dir=cohort_dir,
        target="minio",
        endpoint_url="http://localhost:9000",
        bucket="raw-data",
    )
    assert created_buckets == ["raw-data"]
    # 10 CSV tables + 6 FHIR JSON bundles
    assert len(uploaded_calls) == 16
    assert len(res.uploaded_objects) == 16
    assert res.table_counts["patients"] == 6
