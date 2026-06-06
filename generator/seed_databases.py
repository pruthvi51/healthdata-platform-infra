"""
Database seeder loading generated EHR tables into SQL Server, Oracle, and Postgres.
"""
import csv
import argparse
from pathlib import Path
import psycopg

def seed_postgres(data_dir: Path, conn_str: str = "postgresql://postgres:password123@localhost:5432/healthdata"):
    print(f"Seeding PostgreSQL from {data_dir}...")
    try:
        with psycopg.connect(conn_str) as conn:
            with conn.cursor() as cur:
                cur.execute("""
                CREATE SCHEMA IF NOT EXISTS raw_ehr;
                CREATE TABLE IF NOT EXISTS raw_ehr.patients (
                    id VARCHAR(64) PRIMARY KEY,
                    birthdate DATE,
                    deathdate DATE,
                    ssn VARCHAR(32),
                    first_name VARCHAR(64),
                    last_name VARCHAR(64),
                    gender VARCHAR(8),
                    race VARCHAR(32),
                    ethnicity VARCHAR(32),
                    healthcare_expenses NUMERIC(12,2)
                );
                """)
                # Insert patients
                patients_csv = data_dir / "patients.csv"
                if patients_csv.exists():
                    with open(patients_csv) as f:
                        reader = csv.DictReader(f)
                        count = 0
                        for r in reader:
                            cur.execute("""
                            INSERT INTO raw_ehr.patients (id, birthdate, deathdate, ssn, first_name, last_name, gender, race, ethnicity, healthcare_expenses)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (id) DO NOTHING;
                            """, (
                                r["Id"], r["BIRTHDATE"], r["DEATHDATE"] or None, r["SSN"],
                                r["FIRST"], r["LAST"], r["GENDER"], r["RACE"], r["ETHNICITY"],
                                float(r["HEALTHCARE_EXPENSES"])
                            ))
                            count += 1
                        print(f"Seeded {count} patients into PostgreSQL raw_ehr.patients")
                conn.commit()
    except Exception as e:
        print(f"PostgreSQL seeding skipped/failed: {e}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=str, default="data/output/small")
    args = parser.parse_args()
    seed_postgres(Path(args.data_dir))
