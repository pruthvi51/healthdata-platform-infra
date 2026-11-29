# Synthetic Clinical EHR Generator & Multi-Target Seeder

The generator (`generator/synth_generator.py`) creates deterministic, longitudinal EHR cohorts across **10 Synthea-compatible CSV tables** with 100% foreign-key integrity and strict Pydantic v2 validation (`generator/schemas/clinical_models.py`):

1. `organizations.csv` — Hospitals and clinics across 12 US metropolitan areas
2. `providers.csv` — Clinicians linked to organizations and specialties
3. `payers.csv` — Commercial and public payers (Medicare, Medicaid, commercial, self-pay)
4. `patients.csv` — Demographics, SDOH geography, chronological birth/death dates, and cumulative expenses
5. `encounters.csv` — Wellness, ambulatory, urgent care, emergency, and inpatient visits
6. `conditions.csv` — Chronic and acute SNOMED CT diagnoses
7. `medications.csv` — Condition-correlated RxNorm prescriptions
8. `observations.csv` — Physiologically bounded LOINC vitals and laboratory results:
   - Systolic BP (`8480-6`): `105–165 mmHg`
   - Diastolic BP (`8462-4`): `62–98 mmHg` (`diastolic < systolic`)
   - Body Weight (`29463-7`): `52–112 kg` (adults) / age-scaled for pediatric patients
   - Body Height (`8302-2`): `150–192 cm`
   - BMI (`39156-5`): `18.5–36.0 kg/m2`
   - Hemoglobin A1c (`4548-4`): `4.8–10.2 %`
   - LDL Cholesterol (`2089-1`): `70–185 mg/dL`
   - HDL Cholesterol (`2085-9`): `35–80 mg/dL`
9. `procedures.csv` — Condition-correlated and preventive SNOMED CT procedures
10. `claims.csv` — Claims carrying ICD-10-CM diagnosis codes correlated with the patient's diagnosed conditions

## Generator Flags
```bash
# Scale presets: small (1,000), medium (10,000), large (100,000)
python3 -m generator.synth_generator --tier small --seed 42 --export-fhir --output data/output/small

# Explicit patient count override
python3 -m generator.synth_generator --patients 250 --seed 123 --export-fhir --output data/output/custom
```

## Multi-Target Database & MinIO Seeder
```bash
# Offline Pydantic schema verification + SQL DDL preview
python3 -m generator.seed_databases --data-dir data/output/small --target dry-run --dump-sql data/output/ddl.sql

# Bulk load into PostgreSQL (raw_ehr schema via psycopg COPY)
python3 -m generator.seed_databases --data-dir data/output/small --target postgres

# Load into SQL Server, Oracle Free, or MinIO S3 bucket
python3 -m generator.seed_databases --data-dir data/output/small --target sqlserver
python3 -m generator.seed_databases --data-dir data/output/small --target oracle
python3 -m generator.seed_databases --data-dir data/output/small --target minio
```
