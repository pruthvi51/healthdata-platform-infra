"""Comprehensive clinical, statistical, referential, and schema tests for the Synthea generator."""

from __future__ import annotations

import csv
import json
from datetime import date, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from generator.schemas.clinical_models import (
    CSV_MODEL_REGISTRY,
    ConditionRecord,
    EncounterRecord,
    PatientRecord,
    validate_synthea_directory,
)
from generator.synth_generator import (
    generate_dataset,
    resolve_patient_count,
)
from generator.synth_generator import (
    main as generator_main,
)


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_all_ten_synthea_csv_tables_created(tmp_path: Path) -> None:
    output_dir = tmp_path / "cohort"
    summary = generate_dataset(num_patients=30, output_dir=output_dir, seed=123)

    assert summary.patients == 30
    assert summary.organizations == 24
    assert summary.providers == 72
    assert summary.payers == 8
    assert summary.encounters >= 60
    assert summary.observations > summary.encounters
    assert summary.claims == summary.encounters

    for filename in CSV_MODEL_REGISTRY:
        csv_file = output_dir / filename
        assert csv_file.exists(), f"Expected {filename} to exist"
        rows = _read_csv_rows(csv_file)
        assert len(rows) > 0, f"Expected {filename} to contain rows"


def test_deterministic_seed_reproducibility(tmp_path: Path) -> None:
    dir_a = tmp_path / "run_a"
    dir_b = tmp_path / "run_b"
    dir_c = tmp_path / "run_c"

    generate_dataset(num_patients=25, output_dir=dir_a, seed=2026, export_fhir=True)
    generate_dataset(num_patients=25, output_dir=dir_b, seed=2026, export_fhir=True)
    generate_dataset(num_patients=25, output_dir=dir_c, seed=9999, export_fhir=False)

    for filename in CSV_MODEL_REGISTRY:
        bytes_a = (dir_a / filename).read_bytes()
        bytes_b = (dir_b / filename).read_bytes()
        assert bytes_a == bytes_b, f"{filename} differed across identical seeds"

    assert (dir_a / "patients.csv").read_bytes() != (dir_c / "patients.csv").read_bytes()

    bundles_a = sorted(p.name for p in (dir_a / "fhir").glob("*.json"))
    bundles_b = sorted(p.name for p in (dir_b / "fhir").glob("*.json"))
    assert bundles_a == bundles_b
    for bname in bundles_a:
        assert (dir_a / "fhir" / bname).read_bytes() == (dir_b / "fhir" / bname).read_bytes()


def test_scale_tier_resolution() -> None:
    assert resolve_patient_count(tier="small") == 1_000
    assert resolve_patient_count(tier="medium") == 10_000
    assert resolve_patient_count(tier="large") == 100_000
    assert resolve_patient_count(patients=42, tier="large") == 42
    with pytest.raises(ValueError, match="patients must be >= 1"):
        resolve_patient_count(patients=0)


def test_referential_foreign_key_integrity_across_all_tables(tmp_path: Path) -> None:
    out = tmp_path / "fk_cohort"
    generate_dataset(num_patients=40, output_dir=out, seed=77)

    org_ids = {r["Id"] for r in _read_csv_rows(out / "organizations.csv")}
    providers = _read_csv_rows(out / "providers.csv")
    prov_ids = {r["Id"] for r in providers}
    payer_ids = {r["Id"] for r in _read_csv_rows(out / "payers.csv")}
    pat_ids = {r["Id"] for r in _read_csv_rows(out / "patients.csv")}
    encounters = _read_csv_rows(out / "encounters.csv")
    enc_ids = {r["Id"] for r in encounters}

    for prov in providers:
        assert prov["ORGANIZATION"] in org_ids

    for enc in encounters:
        assert enc["PATIENT"] in pat_ids
        assert enc["ORGANIZATION"] in org_ids
        assert enc["PROVIDER"] in prov_ids
        assert enc["PAYER"] in payer_ids

    for cond in _read_csv_rows(out / "conditions.csv"):
        assert cond["PATIENT"] in pat_ids
        assert cond["ENCOUNTER"] in enc_ids

    for med in _read_csv_rows(out / "medications.csv"):
        assert med["PATIENT"] in pat_ids
        assert med["PAYER"] in payer_ids
        assert med["ENCOUNTER"] in enc_ids

    for obs in _read_csv_rows(out / "observations.csv"):
        assert obs["PATIENT"] in pat_ids
        assert obs["ENCOUNTER"] in enc_ids

    for proc in _read_csv_rows(out / "procedures.csv"):
        assert proc["PATIENT"] in pat_ids
        assert proc["ENCOUNTER"] in enc_ids

    for clm in _read_csv_rows(out / "claims.csv"):
        assert clm["PATIENTID"] in pat_ids
        assert clm["PROVIDERID"] in prov_ids
        assert clm["PRIMARYPATIENTINSURANCEID"] in payer_ids
        if clm["SECONDARYPATIENTINSURANCEID"]:
            assert clm["SECONDARYPATIENTINSURANCEID"] in payer_ids


def test_chronological_birth_encounter_condition_medication_death_invariants(
    tmp_path: Path,
) -> None:
    out = tmp_path / "chrono_cohort"
    generate_dataset(num_patients=80, output_dir=out, seed=314)

    patients_by_id: dict[str, tuple[date, date | None]] = {}
    for pat in _read_csv_rows(out / "patients.csv"):
        b_dt = date.fromisoformat(pat["BIRTHDATE"])
        d_dt = date.fromisoformat(pat["DEATHDATE"]) if pat["DEATHDATE"] else None
        if d_dt is not None:
            assert b_dt <= d_dt
        patients_by_id[pat["Id"]] = (b_dt, d_dt)

    enc_bounds: dict[str, tuple[datetime, datetime]] = {}
    for enc in _read_csv_rows(out / "encounters.csv"):
        start_dt = datetime.fromisoformat(enc["START"])
        stop_dt = datetime.fromisoformat(enc["STOP"])
        assert start_dt <= stop_dt
        b_dt, d_dt = patients_by_id[enc["PATIENT"]]
        assert start_dt.date() >= b_dt
        if d_dt is not None:
            assert stop_dt.date() <= d_dt
        enc_bounds[enc["Id"]] = (start_dt, stop_dt)

    for cond in _read_csv_rows(out / "conditions.csv"):
        c_start = date.fromisoformat(cond["START"])
        b_dt, d_dt = patients_by_id[cond["PATIENT"]]
        assert c_start >= b_dt
        if cond["STOP"]:
            c_stop = date.fromisoformat(cond["STOP"])
            assert c_start <= c_stop
            if d_dt is not None:
                assert c_stop <= d_dt

    for med in _read_csv_rows(out / "medications.csv"):
        m_start = datetime.fromisoformat(med["START"])
        m_stop = datetime.fromisoformat(med["STOP"])
        assert m_start <= m_stop
        b_dt, d_dt = patients_by_id[med["PATIENT"]]
        assert m_start.date() >= b_dt
        if d_dt is not None:
            assert m_stop.date() <= d_dt

    for proc in _read_csv_rows(out / "procedures.csv"):
        p_start = datetime.fromisoformat(proc["START"])
        p_stop = datetime.fromisoformat(proc["STOP"])
        e_start, e_stop = enc_bounds[proc["ENCOUNTER"]]
        assert e_start <= p_start <= p_stop <= e_stop


def test_physiological_loinc_vital_and_lab_bounds(tmp_path: Path) -> None:
    out = tmp_path / "physio_cohort"
    generate_dataset(num_patients=90, output_dir=out, seed=55)

    birthdates = {
        r["Id"]: date.fromisoformat(r["BIRTHDATE"])
        for r in _read_csv_rows(out / "patients.csv")
    }

    bp_by_enc: dict[str, dict[str, float]] = {}
    seen_codes: set[str] = set()
    pediatric_weights: list[float] = []
    adult_weights: list[float] = []

    for obs in _read_csv_rows(out / "observations.csv"):
        code = obs["CODE"]
        val = float(obs["VALUE"])
        obs_dt = datetime.fromisoformat(obs["DATE"])
        age_years = (obs_dt.date() - birthdates[obs["PATIENT"]]).days / 365.25
        seen_codes.add(code)

        if code == "8480-6":
            assert 105.0 <= val <= 165.0
            bp_by_enc.setdefault(obs["ENCOUNTER"], {})["sys"] = val
        elif code == "8462-4":
            assert 62.0 <= val <= 98.0
            bp_by_enc.setdefault(obs["ENCOUNTER"], {})["dia"] = val
        elif code == "29463-7":
            if age_years >= 18.0:
                assert 52.0 <= val <= 112.0
                adult_weights.append(val)
            else:
                assert 14.0 <= val <= 72.0
                pediatric_weights.append(val)
        elif code == "8302-2":
            assert 150.0 <= val <= 192.0
        elif code == "39156-5":
            assert 18.5 <= val <= 36.0
        elif code == "4548-4":
            assert 4.8 <= val <= 10.2
        elif code == "2089-1":
            assert 70.0 <= val <= 185.0
        elif code == "2085-9":
            assert 35.0 <= val <= 80.0

    expected_loinc = {
        "8480-6",
        "8462-4",
        "29463-7",
        "8302-2",
        "39156-5",
        "4548-4",
        "2089-1",
        "2085-9",
    }
    assert expected_loinc.issubset(seen_codes)
    assert len(adult_weights) > 0
    assert len(pediatric_weights) > 0
    assert sum(pediatric_weights) / len(pediatric_weights) < sum(adult_weights) / len(adult_weights)

    for bp_pair in bp_by_enc.values():
        assert bp_pair["dia"] < bp_pair["sys"]


def test_clinical_diagnosis_correlation_and_geographic_diversity(tmp_path: Path) -> None:
    out = tmp_path / "corr_cohort"
    generate_dataset(num_patients=100, output_dir=out, seed=88)

    patients = _read_csv_rows(out / "patients.csv")
    states = {r["STATE"] for r in patients}
    counties = {r["COUNTY"] for r in patients}
    assert len(states) >= 8
    assert len(counties) >= 8

    claims = _read_csv_rows(out / "claims.csv")
    distinct_dx1 = {r["DIAGNOSIS1"] for r in claims}
    assert len(distinct_dx1) >= 5
    # Must not hardcode E11.9 onto every claim
    e11_share = sum(1 for r in claims if r["DIAGNOSIS1"] == "E11.9") / len(claims)
    assert e11_share < 0.50

    meds = _read_csv_rows(out / "medications.csv")
    assert len(meds) > 0
    for med in meds:
        assert med["REASONCODE"] != ""
        assert med["REASONDESCRIPTION"] != ""


def test_fhir_r4_bundle_export_validity(tmp_path: Path) -> None:
    out = tmp_path / "fhir_cohort"
    rc = generator_main(
        ["--patients", "12", "--seed", "19", "--export-fhir", "--output", str(out)]
    )
    assert rc == 0

    fhir_files = sorted((out / "fhir").glob("patient_*.json"))
    assert len(fhir_files) == 12

    sample_bundle = json.loads(fhir_files[0].read_text(encoding="utf-8"))
    assert sample_bundle["resourceType"] == "Bundle"
    assert sample_bundle["type"] == "collection"
    entries = sample_bundle["entry"]
    assert len(entries) >= 5

    full_urls = {entry["fullUrl"] for entry in entries}
    resource_types = {entry["resource"]["resourceType"] for entry in entries}
    assert {"Patient", "Organization", "Practitioner", "Encounter", "Observation"}.issubset(
        resource_types
    )

    for entry in entries:
        res = entry["resource"]
        if res["resourceType"] in {"Encounter", "Condition", "Observation", "Procedure"}:
            assert res["subject"]["reference"] in full_urls


def test_pydantic_clinical_models_validation_and_rejection(tmp_path: Path) -> None:
    out = tmp_path / "pydantic_cohort"
    generate_dataset(num_patients=20, output_dir=out, seed=101)

    counts = validate_synthea_directory(out)
    assert counts["patients.csv"] == 20
    assert counts["organizations.csv"] == 24

    with pytest.raises(ValidationError):
        PatientRecord.model_validate(
            {
                "Id": "bad-patient",
                "BIRTHDATE": "2020-05-10",
                "DEATHDATE": "2019-01-01",
                "SSN": "999-00-1111",
                "FIRST": "Jane",
                "LAST": "Doe",
                "RACE": "white",
                "ETHNICITY": "nonhispanic",
                "GENDER": "F",
                "BIRTHPLACE": "Seattle WA US",
                "ADDRESS": "1 Main St",
                "CITY": "Seattle",
                "STATE": "Washington",
            }
        )

    with pytest.raises(ValidationError):
        EncounterRecord.model_validate(
            {
                "Id": "bad-enc",
                "START": "2025-06-02T12:00:00",
                "STOP": "2025-06-01T10:00:00",
                "PATIENT": "p1",
                "ORGANIZATION": "o1",
                "PROVIDER": "pr1",
                "PAYER": "py1",
                "ENCOUNTERCLASS": "wellness",
                "CODE": "185349003",
                "DESCRIPTION": "Checkup",
                "BASE_ENCOUNTER_COST": 100.0,
                "TOTAL_CLAIM_COST": 120.0,
                "PAYER_COVERAGE": 80.0,
            }
        )

    with pytest.raises(ValidationError):
        ConditionRecord.model_validate(
            {
                "START": "2025-05-10",
                "STOP": "2025-05-01",
                "PATIENT": "p1",
                "ENCOUNTER": "e1",
                "CODE": "10509002",
                "DESCRIPTION": "Acute bronchitis",
            }
        )
