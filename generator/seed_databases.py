"""Multi-target database and object-store seeder for Synthea EHR CSV datasets.

Supports PostgreSQL (`COPY` bulk load), SQL Server (`pymssql` batched inserts),
Oracle Free (`oracledb` batched inserts), MinIO S3 (`boto3` object upload), and
offline `dry-run` contract + DDL verification.
"""

from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from generator.schemas.clinical_models import validate_synthea_directory

SeedTarget = Literal["postgres", "sqlserver", "oracle", "minio", "dry-run"]
SqlDialect = Literal["postgres", "sqlserver", "oracle"]


class SeederError(RuntimeError):
    """Raised when dataset verification or target database seeding fails."""


@dataclass(frozen=True)
class ColumnSpec:
    """Portable column specification mapped to PostgreSQL, T-SQL, and Oracle types."""

    csv_header: str
    sql_name: str
    kind: Literal["pk_uuid", "uuid", "str", "date", "timestamp", "numeric", "int"]


@dataclass(frozen=True)
class TableSpec:
    """Table schema and CSV mapping in foreign-key dependency order."""

    table_name: str
    csv_filename: str
    columns: tuple[ColumnSpec, ...]


SYNTHEA_TABLES: tuple[TableSpec, ...] = (
    TableSpec(
        table_name="organizations",
        csv_filename="organizations.csv",
        columns=(
            ColumnSpec("Id", "id", "pk_uuid"),
            ColumnSpec("NAME", "name", "str"),
            ColumnSpec("ADDRESS", "address", "str"),
            ColumnSpec("CITY", "city", "str"),
            ColumnSpec("STATE", "state", "str"),
            ColumnSpec("ZIP", "zip", "str"),
            ColumnSpec("LAT", "lat", "numeric"),
            ColumnSpec("LON", "lon", "numeric"),
            ColumnSpec("PHONE", "phone", "str"),
            ColumnSpec("REVENUE", "revenue", "numeric"),
            ColumnSpec("UTILIZATION", "utilization", "int"),
        ),
    ),
    TableSpec(
        table_name="providers",
        csv_filename="providers.csv",
        columns=(
            ColumnSpec("Id", "id", "pk_uuid"),
            ColumnSpec("ORGANIZATION", "organization_id", "uuid"),
            ColumnSpec("NAME", "name", "str"),
            ColumnSpec("GENDER", "gender", "str"),
            ColumnSpec("SPECIALITY", "speciality", "str"),
            ColumnSpec("ADDRESS", "address", "str"),
            ColumnSpec("CITY", "city", "str"),
            ColumnSpec("STATE", "state", "str"),
            ColumnSpec("ZIP", "zip", "str"),
            ColumnSpec("LAT", "lat", "numeric"),
            ColumnSpec("LON", "lon", "numeric"),
            ColumnSpec("UTILIZATION", "utilization", "int"),
        ),
    ),
    TableSpec(
        table_name="payers",
        csv_filename="payers.csv",
        columns=(
            ColumnSpec("Id", "id", "pk_uuid"),
            ColumnSpec("NAME", "name", "str"),
            ColumnSpec("CITY", "city", "str"),
            ColumnSpec("STATE_HEADQUARTERED", "state_headquartered", "str"),
            ColumnSpec("ZIP", "zip", "str"),
            ColumnSpec("PHONE", "phone", "str"),
            ColumnSpec("AMOUNT_COVERED", "amount_covered", "numeric"),
            ColumnSpec("AMOUNT_UNCOVERED", "amount_uncovered", "numeric"),
            ColumnSpec("REVENUE", "revenue", "numeric"),
            ColumnSpec("COVERED_ENCOUNTERS", "covered_encounters", "int"),
            ColumnSpec("UNCOVERED_ENCOUNTERS", "uncovered_encounters", "int"),
            ColumnSpec("COVERED_MEDICATIONS", "covered_medications", "int"),
            ColumnSpec("UNCOVERED_MEDICATIONS", "uncovered_medications", "int"),
            ColumnSpec("COVERED_PROCEDURES", "covered_procedures", "int"),
            ColumnSpec("UNCOVERED_PROCEDURES", "uncovered_procedures", "int"),
            ColumnSpec("UNIQUE_CUSTOMERS", "unique_customers", "int"),
            ColumnSpec("QOLS_AVG", "qols_avg", "numeric"),
            ColumnSpec("MEMBER_MONTHS", "member_months", "int"),
        ),
    ),
    TableSpec(
        table_name="patients",
        csv_filename="patients.csv",
        columns=(
            ColumnSpec("Id", "id", "pk_uuid"),
            ColumnSpec("BIRTHDATE", "birthdate", "date"),
            ColumnSpec("DEATHDATE", "deathdate", "date"),
            ColumnSpec("SSN", "ssn", "str"),
            ColumnSpec("DRIVERS", "drivers", "str"),
            ColumnSpec("PASSPORT", "passport", "str"),
            ColumnSpec("PREFIX", "prefix", "str"),
            ColumnSpec("FIRST", "first_name", "str"),
            ColumnSpec("LAST", "last_name", "str"),
            ColumnSpec("MARITAL", "marital", "str"),
            ColumnSpec("RACE", "race", "str"),
            ColumnSpec("ETHNICITY", "ethnicity", "str"),
            ColumnSpec("GENDER", "gender", "str"),
            ColumnSpec("BIRTHPLACE", "birthplace", "str"),
            ColumnSpec("ADDRESS", "address", "str"),
            ColumnSpec("CITY", "city", "str"),
            ColumnSpec("STATE", "state", "str"),
            ColumnSpec("COUNTY", "county", "str"),
            ColumnSpec("ZIP", "zip", "str"),
            ColumnSpec("HEALTHCARE_EXPENSES", "healthcare_expenses", "numeric"),
            ColumnSpec("HEALTHCARE_COVERAGE", "healthcare_coverage", "numeric"),
        ),
    ),
    TableSpec(
        table_name="encounters",
        csv_filename="encounters.csv",
        columns=(
            ColumnSpec("Id", "id", "pk_uuid"),
            ColumnSpec("START", "start_time", "timestamp"),
            ColumnSpec("STOP", "stop_time", "timestamp"),
            ColumnSpec("PATIENT", "patient_id", "uuid"),
            ColumnSpec("ORGANIZATION", "organization_id", "uuid"),
            ColumnSpec("PROVIDER", "provider_id", "uuid"),
            ColumnSpec("PAYER", "payer_id", "uuid"),
            ColumnSpec("ENCOUNTERCLASS", "encounter_class", "str"),
            ColumnSpec("CODE", "code", "str"),
            ColumnSpec("DESCRIPTION", "description", "str"),
            ColumnSpec("BASE_ENCOUNTER_COST", "base_encounter_cost", "numeric"),
            ColumnSpec("TOTAL_CLAIM_COST", "total_claim_cost", "numeric"),
            ColumnSpec("PAYER_COVERAGE", "payer_coverage", "numeric"),
            ColumnSpec("REASONCODE", "reason_code", "str"),
            ColumnSpec("REASONDESCRIPTION", "reason_description", "str"),
        ),
    ),
    TableSpec(
        table_name="conditions",
        csv_filename="conditions.csv",
        columns=(
            ColumnSpec("START", "start_date", "date"),
            ColumnSpec("STOP", "stop_date", "date"),
            ColumnSpec("PATIENT", "patient_id", "uuid"),
            ColumnSpec("ENCOUNTER", "encounter_id", "uuid"),
            ColumnSpec("CODE", "code", "str"),
            ColumnSpec("DESCRIPTION", "description", "str"),
        ),
    ),
    TableSpec(
        table_name="medications",
        csv_filename="medications.csv",
        columns=(
            ColumnSpec("START", "start_time", "timestamp"),
            ColumnSpec("STOP", "stop_time", "timestamp"),
            ColumnSpec("PATIENT", "patient_id", "uuid"),
            ColumnSpec("PAYER", "payer_id", "uuid"),
            ColumnSpec("ENCOUNTER", "encounter_id", "uuid"),
            ColumnSpec("CODE", "code", "str"),
            ColumnSpec("DESCRIPTION", "description", "str"),
            ColumnSpec("BASE_COST", "base_cost", "numeric"),
            ColumnSpec("PAYER_COVERAGE", "payer_coverage", "numeric"),
            ColumnSpec("DISPENSES", "dispenses", "int"),
            ColumnSpec("TOTALCOST", "total_cost", "numeric"),
            ColumnSpec("REASONCODE", "reason_code", "str"),
            ColumnSpec("REASONDESCRIPTION", "reason_description", "str"),
        ),
    ),
    TableSpec(
        table_name="observations",
        csv_filename="observations.csv",
        columns=(
            ColumnSpec("DATE", "obs_date", "timestamp"),
            ColumnSpec("PATIENT", "patient_id", "uuid"),
            ColumnSpec("ENCOUNTER", "encounter_id", "uuid"),
            ColumnSpec("CODE", "code", "str"),
            ColumnSpec("DESCRIPTION", "description", "str"),
            ColumnSpec("VALUE", "value", "str"),
            ColumnSpec("UNITS", "units", "str"),
            ColumnSpec("TYPE", "obs_type", "str"),
        ),
    ),
    TableSpec(
        table_name="procedures",
        csv_filename="procedures.csv",
        columns=(
            ColumnSpec("START", "start_time", "timestamp"),
            ColumnSpec("STOP", "stop_time", "timestamp"),
            ColumnSpec("PATIENT", "patient_id", "uuid"),
            ColumnSpec("ENCOUNTER", "encounter_id", "uuid"),
            ColumnSpec("CODE", "code", "str"),
            ColumnSpec("DESCRIPTION", "description", "str"),
            ColumnSpec("BASE_COST", "base_cost", "numeric"),
            ColumnSpec("REASONCODE", "reason_code", "str"),
            ColumnSpec("REASONDESCRIPTION", "reason_description", "str"),
        ),
    ),
    TableSpec(
        table_name="claims",
        csv_filename="claims.csv",
        columns=(
            ColumnSpec("Id", "id", "pk_uuid"),
            ColumnSpec("PATIENTID", "patient_id", "uuid"),
            ColumnSpec("PROVIDERID", "provider_id", "uuid"),
            ColumnSpec("PRIMARYPATIENTINSURANCEID", "primary_patient_insurance_id", "uuid"),
            ColumnSpec("SECONDARYPATIENTINSURANCEID", "secondary_patient_insurance_id", "uuid"),
            ColumnSpec("DEPARTMENTID", "department_id", "int"),
            ColumnSpec("PATIENTDEPARTMENTID", "patient_department_id", "int"),
            ColumnSpec("DIAGNOSIS1", "diagnosis_1", "str"),
            ColumnSpec("DIAGNOSIS2", "diagnosis_2", "str"),
            ColumnSpec("DIAGNOSIS3", "diagnosis_3", "str"),
            ColumnSpec("DIAGNOSIS4", "diagnosis_4", "str"),
            ColumnSpec("CURRENTSTATUS", "current_status", "str"),
            ColumnSpec("OUTSTANDINGBALANCE", "outstanding_balance", "numeric"),
            ColumnSpec("LASTBILLEDDATE", "last_billed_date", "timestamp"),
        ),
    ),
)


@dataclass
class SeedResult:
    """Outcome summary returned after executing a seed operation."""

    target: SeedTarget
    data_dir: Path
    table_counts: dict[str, int] = field(default_factory=dict)
    uploaded_objects: list[str] = field(default_factory=list)
    ddl_statements: str = ""


def _sql_type_for(col: ColumnSpec, dialect: SqlDialect) -> str:
    if dialect == "postgres":
        mapping = {
            "pk_uuid": "VARCHAR(64) PRIMARY KEY",
            "uuid": "VARCHAR(64)",
            "str": "VARCHAR(256)",
            "date": "DATE",
            "timestamp": "TIMESTAMP",
            "numeric": "NUMERIC(14, 6)",
            "int": "INTEGER",
        }
        return mapping[col.kind]
    if dialect == "sqlserver":
        mapping = {
            "pk_uuid": "NVARCHAR(64) NOT NULL PRIMARY KEY",
            "uuid": "NVARCHAR(64)",
            "str": "NVARCHAR(256)",
            "date": "DATE",
            "timestamp": "DATETIME2",
            "numeric": "DECIMAL(14, 6)",
            "int": "INT",
        }
        return mapping[col.kind]
    mapping = {
        "pk_uuid": "VARCHAR2(64) PRIMARY KEY",
        "uuid": "VARCHAR2(64)",
        "str": "VARCHAR2(256)",
        "date": "VARCHAR2(32)",
        "timestamp": "VARCHAR2(40)",
        "numeric": "NUMBER(14, 6)",
        "int": "NUMBER(10)",
    }
    return mapping[col.kind]


def generate_ddl(dialect: SqlDialect, schema: str = "raw_ehr") -> str:
    """Generate idempotent schema and table DDL for PostgreSQL, SQL Server, or Oracle."""
    blocks: list[str] = []
    if dialect == "postgres":
        blocks.append(f"CREATE SCHEMA IF NOT EXISTS {schema};")
        for tbl in SYNTHEA_TABLES:
            cols_sql = ",\n    ".join(
                f"{c.sql_name} {_sql_type_for(c, dialect)}" for c in tbl.columns
            )
            blocks.append(f"CREATE TABLE IF NOT EXISTS {schema}.{tbl.table_name} (\n    {cols_sql}\n);")
    elif dialect == "sqlserver":
        blocks.append(
            f"IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = '{schema}') "
            f"EXEC('CREATE SCHEMA {schema}');"
        )
        for tbl in SYNTHEA_TABLES:
            cols_sql = ",\n    ".join(
                f"{c.sql_name} {_sql_type_for(c, dialect)}" for c in tbl.columns
            )
            blocks.append(
                f"IF OBJECT_ID('{schema}.{tbl.table_name}', 'U') IS NULL\n"
                f"CREATE TABLE {schema}.{tbl.table_name} (\n    {cols_sql}\n);"
            )
    else:
        for tbl in SYNTHEA_TABLES:
            cols_sql = ",\n    ".join(
                f"{c.sql_name} {_sql_type_for(c, dialect)}" for c in tbl.columns
            )
            blocks.append(f"CREATE TABLE {tbl.table_name} (\n    {cols_sql}\n)")
    return "\n\n".join(blocks)


def _coerce_value(raw: str, kind: str) -> Any:
    if raw == "":
        return None
    if kind == "int":
        return int(raw)
    if kind == "numeric":
        return float(raw)
    return raw


def _verify_dataset_files(data_dir: Path) -> None:
    if not data_dir.exists() or not data_dir.is_dir():
        msg = f"Dataset directory does not exist: {data_dir}"
        raise SeederError(msg)
    missing = [
        tbl.csv_filename
        for tbl in SYNTHEA_TABLES
        if not (data_dir / tbl.csv_filename).exists()
    ]
    if missing:
        msg = f"Missing required Synthea CSV files in {data_dir}: {', '.join(missing)}"
        raise SeederError(msg)


def seed_dry_run(data_dir: Path, dump_sql_path: Path | None = None) -> SeedResult:
    """Validate all 10 Synthea CSVs and generate target SQL DDL without live DB dependencies."""
    _verify_dataset_files(data_dir)
    try:
        validated_counts = validate_synthea_directory(data_dir)
    except (FileNotFoundError, ValueError, OSError) as exc:
        msg = f"Dry-run validation failed for {data_dir}: {exc}"
        raise SeederError(msg) from exc

    table_counts = {
        tbl.table_name: validated_counts[tbl.csv_filename] for tbl in SYNTHEA_TABLES
    }
    ddl_pg = generate_ddl("postgres")
    if dump_sql_path is not None:
        dump_sql_path.parent.mkdir(parents=True, exist_ok=True)
        dump_sql_path.write_text(ddl_pg + "\n", encoding="utf-8")

    return SeedResult(
        target="dry-run",
        data_dir=data_dir,
        table_counts=table_counts,
        ddl_statements=ddl_pg,
    )


def seed_postgres(
    data_dir: Path,
    conn_str: str = "postgresql://postgres:password123@localhost:5432/healthdata",
    schema: str = "raw_ehr",
) -> SeedResult:
    """Bulk load all 10 Synthea CSV tables into PostgreSQL using psycopg v3 ``COPY``."""
    _verify_dataset_files(data_dir)
    try:
        import psycopg
    except ImportError as exc:
        msg = "psycopg is not installed. Install optional DB dependencies with `pip install -e '.[db]'`."
        raise SeederError(msg) from exc

    ddl_sql = generate_ddl("postgres", schema=schema)
    table_counts: dict[str, int] = {}

    try:
        with psycopg.connect(conn_str) as conn, conn.cursor() as cur:
            cur.execute(ddl_sql)
            qualified_tables = ", ".join(f"{schema}.{tbl.table_name}" for tbl in SYNTHEA_TABLES)
            cur.execute(f"TRUNCATE TABLE {qualified_tables} RESTART IDENTITY CASCADE;")

            for tbl in SYNTHEA_TABLES:
                csv_path = data_dir / tbl.csv_filename
                col_names = ", ".join(c.sql_name for c in tbl.columns)
                copy_stmt = (
                    f"COPY {schema}.{tbl.table_name} ({col_names}) "
                    "FROM STDIN WITH (FORMAT CSV, HEADER TRUE, NULL '')"
                )
                with csv_path.open("r", encoding="utf-8") as csv_file, cur.copy(copy_stmt) as copy:
                    while chunk := csv_file.read(65536):
                        copy.write(chunk)
                cur.execute(f"SELECT COUNT(*) FROM {schema}.{tbl.table_name};")
                fetched = cur.fetchone()
                table_counts[tbl.table_name] = int(fetched[0]) if fetched else 0
            conn.commit()
    except (psycopg.Error, OSError) as exc:
        msg = f"PostgreSQL seeding failed: {exc}"
        raise SeederError(msg) from exc

    return SeedResult(
        target="postgres",
        data_dir=data_dir,
        table_counts=table_counts,
        ddl_statements=ddl_sql,
    )


def seed_sqlserver(
    data_dir: Path,
    host: str = "localhost",
    port: int = 1433,
    user: str = "sa",
    password: str = "Password123!",
    database: str = "master",
    batch_size: int = 500,
) -> SeedResult:
    """Seed all 10 Synthea CSV tables into SQL Server via ``pymssql`` batched inserts."""
    _verify_dataset_files(data_dir)
    try:
        import pymssql
    except ImportError as exc:
        msg = "pymssql is not installed. Install optional DB dependencies with `pip install -e '.[db]'`."
        raise SeederError(msg) from exc

    ddl_sql = generate_ddl("sqlserver", schema="raw_ehr")
    table_counts: dict[str, int] = {}

    try:
        with pymssql.connect(
            server=host,
            port=port,
            user=user,
            password=password,
            database=database,
        ) as conn, conn.cursor() as cur:
            for statement in ddl_sql.split("\n\n"):
                cur.execute(statement)
            for tbl in reversed(SYNTHEA_TABLES):
                cur.execute(f"TRUNCATE TABLE raw_ehr.{tbl.table_name};")

            for tbl in SYNTHEA_TABLES:
                csv_path = data_dir / tbl.csv_filename
                col_names = ", ".join(c.sql_name for c in tbl.columns)
                placeholders = ", ".join("%s" for _ in tbl.columns)
                insert_sql = f"INSERT INTO raw_ehr.{tbl.table_name} ({col_names}) VALUES ({placeholders})"
                loaded = 0
                batch: list[tuple[Any, ...]] = []
                with csv_path.open("r", encoding="utf-8", newline="") as handle:
                    reader = csv.DictReader(handle)
                    for row in reader:
                        batch.append(
                            tuple(_coerce_value(row[c.csv_header], c.kind) for c in tbl.columns)
                        )
                        if len(batch) >= batch_size:
                            cur.executemany(insert_sql, batch)
                            loaded += len(batch)
                            batch.clear()
                    if batch:
                        cur.executemany(insert_sql, batch)
                        loaded += len(batch)
                table_counts[tbl.table_name] = loaded
            conn.commit()
    except (pymssql.Error, OSError, ValueError) as exc:
        msg = f"SQL Server seeding failed: {exc}"
        raise SeederError(msg) from exc

    return SeedResult(
        target="sqlserver",
        data_dir=data_dir,
        table_counts=table_counts,
        ddl_statements=ddl_sql,
    )


def seed_oracle(
    data_dir: Path,
    dsn: str = "localhost:1521/FREEPDB1",
    user: str = "health_app",
    password: str = "Password123!",
    batch_size: int = 500,
) -> SeedResult:
    """Seed all 10 Synthea CSV tables into Oracle Free via ``oracledb`` batched inserts."""
    _verify_dataset_files(data_dir)
    try:
        import oracledb
    except ImportError as exc:
        msg = "oracledb is not installed. Install optional DB dependencies with `pip install -e '.[db]'`."
        raise SeederError(msg) from exc

    ddl_sql = generate_ddl("oracle")
    table_counts: dict[str, int] = {}

    try:
        with oracledb.connect(user=user, password=password, dsn=dsn) as conn, conn.cursor() as cur:
            for tbl in SYNTHEA_TABLES:
                cols_sql = ", ".join(
                    f"{c.sql_name} {_sql_type_for(c, 'oracle')}" for c in tbl.columns
                )
                try:
                    cur.execute(f"CREATE TABLE {tbl.table_name} ({cols_sql})")
                except oracledb.DatabaseError:
                    cur.execute(f"TRUNCATE TABLE {tbl.table_name}")

                csv_path = data_dir / tbl.csv_filename
                col_names = ", ".join(c.sql_name for c in tbl.columns)
                placeholders = ", ".join(f":{idx + 1}" for idx in range(len(tbl.columns)))
                insert_sql = f"INSERT INTO {tbl.table_name} ({col_names}) VALUES ({placeholders})"
                loaded = 0
                batch: list[tuple[Any, ...]] = []
                with csv_path.open("r", encoding="utf-8", newline="") as handle:
                    reader = csv.DictReader(handle)
                    for row in reader:
                        batch.append(
                            tuple(_coerce_value(row[c.csv_header], c.kind) for c in tbl.columns)
                        )
                        if len(batch) >= batch_size:
                            cur.executemany(insert_sql, batch)
                            loaded += len(batch)
                            batch.clear()
                    if batch:
                        cur.executemany(insert_sql, batch)
                        loaded += len(batch)
                table_counts[tbl.table_name] = loaded
            conn.commit()
    except (oracledb.Error, OSError, ValueError) as exc:
        msg = f"Oracle seeding failed: {exc}"
        raise SeederError(msg) from exc

    return SeedResult(
        target="oracle",
        data_dir=data_dir,
        table_counts=table_counts,
        ddl_statements=ddl_sql,
    )


def seed_minio(
    data_dir: Path,
    endpoint_url: str = "http://localhost:9000",
    access_key: str = "admin",
    secret_key: str = "password123",
    bucket: str = "raw-data",
    prefix: str = "synthea",
) -> SeedResult:
    """Upload all generated Synthea CSVs and optional FHIR Bundles to MinIO / S3."""
    _verify_dataset_files(data_dir)
    try:
        import boto3
        from botocore.exceptions import BotoCoreError, ClientError
    except ImportError as exc:
        msg = "boto3 is not installed. Install optional DB dependencies with `pip install -e '.[db]'`."
        raise SeederError(msg) from exc

    uploaded: list[str] = []
    table_counts: dict[str, int] = {}

    try:
        s3 = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name="us-east-1",
        )
        existing_buckets = {b["Name"] for b in s3.list_buckets().get("Buckets", [])}
        if bucket not in existing_buckets:
            s3.create_bucket(Bucket=bucket)

        for tbl in SYNTHEA_TABLES:
            csv_path = data_dir / tbl.csv_filename
            with csv_path.open("r", encoding="utf-8") as handle:
                table_counts[tbl.table_name] = max(0, sum(1 for _ in handle) - 1)
            key = f"{prefix.strip('/')}/{data_dir.name}/{tbl.csv_filename}"
            s3.upload_file(str(csv_path), bucket, key)
            uploaded.append(f"s3://{bucket}/{key}")

        fhir_dir = data_dir / "fhir"
        if fhir_dir.is_dir():
            for bundle_file in sorted(fhir_dir.glob("*.json")):
                key = f"{prefix.strip('/')}/{data_dir.name}/fhir/{bundle_file.name}"
                s3.upload_file(str(bundle_file), bucket, key)
                uploaded.append(f"s3://{bucket}/{key}")
    except (BotoCoreError, ClientError, OSError) as exc:
        msg = f"MinIO S3 upload failed: {exc}"
        raise SeederError(msg) from exc

    return SeedResult(
        target="minio",
        data_dir=data_dir,
        table_counts=table_counts,
        uploaded_objects=uploaded,
    )


def run_seed(
    *,
    data_dir: Path,
    target: SeedTarget,
    conn_str: str = "postgresql://postgres:password123@localhost:5432/healthdata",
    endpoint_url: str = "http://localhost:9000",
    bucket: str = "raw-data",
    dump_sql_path: Path | None = None,
) -> SeedResult:
    """Dispatch seeding to the requested storage or database backend."""
    if target == "dry-run":
        return seed_dry_run(data_dir=data_dir, dump_sql_path=dump_sql_path)
    if target == "postgres":
        return seed_postgres(data_dir=data_dir, conn_str=conn_str)
    if target == "sqlserver":
        return seed_sqlserver(data_dir=data_dir)
    if target == "oracle":
        return seed_oracle(data_dir=data_dir)
    if target == "minio":
        return seed_minio(data_dir=data_dir, endpoint_url=endpoint_url, bucket=bucket)
    msg = f"Unsupported seed target: {target}"
    raise SeederError(msg)


def build_arg_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser for ``generator.seed_databases``."""
    parser = argparse.ArgumentParser(
        description="Seed generated Synthea EHR CSV tables into platform databases or MinIO"
    )
    parser.add_argument(
        "--data-dir",
        type=str,
        default="data/output/small",
        help="Directory containing generated Synthea CSV files",
    )
    parser.add_argument(
        "--target",
        choices=("postgres", "sqlserver", "oracle", "minio", "dry-run"),
        default="postgres",
        help="Target database or storage backend",
    )
    parser.add_argument(
        "--conn-str",
        type=str,
        default="postgresql://postgres:password123@localhost:5432/healthdata",
        help="PostgreSQL connection URI when --target=postgres",
    )
    parser.add_argument(
        "--endpoint-url",
        type=str,
        default="http://localhost:9000",
        help="MinIO S3 endpoint URL when --target=minio",
    )
    parser.add_argument(
        "--bucket",
        type=str,
        default="raw-data",
        help="Target S3 bucket when --target=minio",
    )
    parser.add_argument(
        "--dump-sql",
        type=str,
        default=None,
        help="Optional file path to write generated PostgreSQL DDL during --target=dry-run",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for ``python -m generator.seed_databases`` with strict exit codes."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    data_dir = Path(args.data_dir)
    dump_sql = Path(args.dump_sql) if args.dump_sql else None
    try:
        result = run_seed(
            data_dir=data_dir,
            target=args.target,
            conn_str=args.conn_str,
            endpoint_url=args.endpoint_url,
            bucket=args.bucket,
            dump_sql_path=dump_sql,
        )
    except SeederError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    total_rows = sum(result.table_counts.values())
    print(
        f"[{result.target}] Processed {len(result.table_counts)} tables "
        f"({total_rows} total rows) from {result.data_dir}"
    )
    if result.uploaded_objects:
        print(f"Uploaded {len(result.uploaded_objects)} objects to MinIO.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
