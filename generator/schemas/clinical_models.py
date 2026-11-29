"""Pydantic v2 schemas defining standard clinical data contracts for Synthea EHR models."""

from __future__ import annotations

import csv
from datetime import date, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class SyntheaBaseModel(BaseModel):
    """Base contract supporting Synthea uppercase CSV column aliases and empty-cell coercion."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _empty_strings_to_none(cls, data: Any) -> Any:
        if isinstance(data, dict):
            return {k: (None if v == "" else v) for k, v in data.items()}
        return data

    def to_csv_row(self, headers: tuple[str, ...]) -> list[str]:
        """Serialize record values in exact Synthea CSV header order."""
        dumped = self.model_dump(by_alias=True, mode="json")
        row: list[str] = []
        for col in headers:
            val = dumped.get(col)
            if val is None:
                row.append("")
            elif isinstance(val, float):
                row.append(f"{val:.2f}")
            else:
                row.append(str(val))
        return row


class OrganizationRecord(SyntheaBaseModel):
    """Healthcare organization facility contract (`organizations.csv`)."""

    id: str = Field(alias="Id")
    name: str = Field(alias="NAME")
    address: str = Field(alias="ADDRESS")
    city: str = Field(alias="CITY")
    state: str = Field(alias="STATE")
    zip_code: str = Field(alias="ZIP")
    lat: float = Field(alias="LAT")
    lon: float = Field(alias="LON")
    phone: str = Field(alias="PHONE")
    revenue: float = Field(default=0.0, ge=0.0, alias="REVENUE")
    utilization: int = Field(default=0, ge=0, alias="UTILIZATION")


class ProviderRecord(SyntheaBaseModel):
    """Clinical practitioner contract (`providers.csv`)."""

    id: str = Field(alias="Id")
    organization_id: str = Field(alias="ORGANIZATION")
    name: str = Field(alias="NAME")
    gender: str = Field(alias="GENDER")
    speciality: str = Field(alias="SPECIALITY")
    address: str = Field(alias="ADDRESS")
    city: str = Field(alias="CITY")
    state: str = Field(alias="STATE")
    zip_code: str = Field(alias="ZIP")
    lat: float = Field(alias="LAT")
    lon: float = Field(alias="LON")
    utilization: int = Field(default=0, ge=0, alias="UTILIZATION")


class PayerRecord(SyntheaBaseModel):
    """Insurance payer organization contract (`payers.csv`)."""

    id: str = Field(alias="Id")
    name: str = Field(alias="NAME")
    city: str | None = Field(default=None, alias="CITY")
    state_headquartered: str | None = Field(default=None, alias="STATE_HEADQUARTERED")
    zip_code: str | None = Field(default=None, alias="ZIP")
    phone: str | None = Field(default=None, alias="PHONE")
    amount_covered: float = Field(default=0.0, ge=0.0, alias="AMOUNT_COVERED")
    amount_uncovered: float = Field(default=0.0, ge=0.0, alias="AMOUNT_UNCOVERED")
    revenue: float = Field(default=0.0, ge=0.0, alias="REVENUE")
    covered_encounters: int = Field(default=0, ge=0, alias="COVERED_ENCOUNTERS")
    uncovered_encounters: int = Field(default=0, ge=0, alias="UNCOVERED_ENCOUNTERS")
    covered_medications: int = Field(default=0, ge=0, alias="COVERED_MEDICATIONS")
    uncovered_medications: int = Field(default=0, ge=0, alias="UNCOVERED_MEDICATIONS")
    covered_procedures: int = Field(default=0, ge=0, alias="COVERED_PROCEDURES")
    uncovered_procedures: int = Field(default=0, ge=0, alias="UNCOVERED_PROCEDURES")
    unique_customers: int = Field(default=0, ge=0, alias="UNIQUE_CUSTOMERS")
    qols_avg: float = Field(default=0.85, ge=0.0, le=1.0, alias="QOLS_AVG")
    member_months: int = Field(default=0, ge=0, alias="MEMBER_MONTHS")


class PatientRecord(SyntheaBaseModel):
    """Patient demographic and financial summary contract (`patients.csv`)."""

    id: str = Field(alias="Id", description="Unique patient UUID")
    birthdate: date = Field(alias="BIRTHDATE")
    deathdate: date | None = Field(default=None, alias="DEATHDATE")
    ssn: str = Field(alias="SSN")
    drivers_license: str | None = Field(default=None, alias="DRIVERS")
    passport: str | None = Field(default=None, alias="PASSPORT")
    prefix: str | None = Field(default=None, alias="PREFIX")
    first_name: str = Field(alias="FIRST")
    last_name: str = Field(alias="LAST")
    marital_status: str | None = Field(default=None, alias="MARITAL")
    race: str = Field(alias="RACE")
    ethnicity: str = Field(alias="ETHNICITY")
    gender: str = Field(alias="GENDER")
    birthplace: str = Field(alias="BIRTHPLACE")
    address: str = Field(alias="ADDRESS")
    city: str = Field(alias="CITY")
    state: str = Field(alias="STATE")
    county: str | None = Field(default=None, alias="COUNTY")
    zip_code: str | None = Field(default=None, alias="ZIP")
    healthcare_expenses: float = Field(default=0.0, ge=0.0, alias="HEALTHCARE_EXPENSES")
    healthcare_coverage: float = Field(default=0.0, ge=0.0, alias="HEALTHCARE_COVERAGE")

    @model_validator(mode="after")
    def _check_dates(self) -> PatientRecord:
        if self.deathdate is not None and self.deathdate < self.birthdate:
            msg = f"deathdate ({self.deathdate}) cannot precede birthdate ({self.birthdate})"
            raise ValueError(msg)
        return self


class EncounterRecord(SyntheaBaseModel):
    """Clinical encounter contract (`encounters.csv`)."""

    id: str = Field(alias="Id")
    start_time: datetime = Field(alias="START")
    stop_time: datetime | None = Field(default=None, alias="STOP")
    patient_id: str = Field(alias="PATIENT")
    organization_id: str = Field(alias="ORGANIZATION")
    provider_id: str = Field(alias="PROVIDER")
    payer_id: str = Field(alias="PAYER")
    encounter_class: str = Field(alias="ENCOUNTERCLASS")
    code: str = Field(alias="CODE")
    description: str = Field(alias="DESCRIPTION")
    base_encounter_cost: float = Field(ge=0.0, alias="BASE_ENCOUNTER_COST")
    total_claim_cost: float = Field(ge=0.0, alias="TOTAL_CLAIM_COST")
    payer_coverage: float = Field(ge=0.0, alias="PAYER_COVERAGE")
    reason_code: str | None = Field(default=None, alias="REASONCODE")
    reason_description: str | None = Field(default=None, alias="REASONDESCRIPTION")

    @model_validator(mode="after")
    def _check_interval(self) -> EncounterRecord:
        if self.stop_time is not None and self.stop_time < self.start_time:
            msg = f"stop_time ({self.stop_time}) cannot precede start_time ({self.start_time})"
            raise ValueError(msg)
        return self


class ConditionRecord(SyntheaBaseModel):
    """SNOMED CT diagnosed condition contract (`conditions.csv`)."""

    start_date: date = Field(alias="START")
    stop_date: date | None = Field(default=None, alias="STOP")
    patient_id: str = Field(alias="PATIENT")
    encounter_id: str = Field(alias="ENCOUNTER")
    code: str = Field(alias="CODE")
    description: str = Field(alias="DESCRIPTION")

    @model_validator(mode="after")
    def _check_dates(self) -> ConditionRecord:
        if self.stop_date is not None and self.stop_date < self.start_date:
            msg = f"stop_date ({self.stop_date}) cannot precede start_date ({self.start_date})"
            raise ValueError(msg)
        return self


class MedicationRecord(SyntheaBaseModel):
    """RxNorm medication prescription contract (`medications.csv`)."""

    start_time: datetime = Field(alias="START")
    stop_time: datetime | None = Field(default=None, alias="STOP")
    patient_id: str = Field(alias="PATIENT")
    payer_id: str = Field(alias="PAYER")
    encounter_id: str = Field(alias="ENCOUNTER")
    code: str = Field(alias="CODE")
    description: str = Field(alias="DESCRIPTION")
    base_cost: float = Field(ge=0.0, alias="BASE_COST")
    payer_coverage: float = Field(ge=0.0, alias="PAYER_COVERAGE")
    dispenses: int = Field(ge=1, alias="DISPENSES")
    total_cost: float = Field(ge=0.0, alias="TOTALCOST")
    reason_code: str | None = Field(default=None, alias="REASONCODE")
    reason_description: str | None = Field(default=None, alias="REASONDESCRIPTION")

    @model_validator(mode="after")
    def _check_interval(self) -> MedicationRecord:
        if self.stop_time is not None and self.stop_time < self.start_time:
            msg = f"stop_time ({self.stop_time}) cannot precede start_time ({self.start_time})"
            raise ValueError(msg)
        return self


class ObservationRecord(SyntheaBaseModel):
    """LOINC clinical observation and laboratory result contract (`observations.csv`)."""

    date_time: datetime = Field(alias="DATE")
    patient_id: str = Field(alias="PATIENT")
    encounter_id: str = Field(alias="ENCOUNTER")
    code: str = Field(alias="CODE")
    description: str = Field(alias="DESCRIPTION")
    value: str = Field(alias="VALUE")
    units: str | None = Field(default=None, alias="UNITS")
    observation_type: str = Field(alias="TYPE")


class ProcedureRecord(SyntheaBaseModel):
    """SNOMED CT clinical procedure contract (`procedures.csv`)."""

    start_time: datetime = Field(alias="START")
    stop_time: datetime | None = Field(default=None, alias="STOP")
    patient_id: str = Field(alias="PATIENT")
    encounter_id: str = Field(alias="ENCOUNTER")
    code: str = Field(alias="CODE")
    description: str = Field(alias="DESCRIPTION")
    base_cost: float = Field(ge=0.0, alias="BASE_COST")
    reason_code: str | None = Field(default=None, alias="REASONCODE")
    reason_description: str | None = Field(default=None, alias="REASONDESCRIPTION")

    @model_validator(mode="after")
    def _check_interval(self) -> ProcedureRecord:
        if self.stop_time is not None and self.stop_time < self.start_time:
            msg = f"stop_time ({self.stop_time}) cannot precede start_time ({self.start_time})"
            raise ValueError(msg)
        return self


class ClaimRecord(SyntheaBaseModel):
    """Healthcare financial claim contract (`claims.csv`)."""

    id: str = Field(alias="Id")
    patient_id: str = Field(alias="PATIENTID")
    provider_id: str = Field(alias="PROVIDERID")
    primary_patient_insurance_id: str = Field(alias="PRIMARYPATIENTINSURANCEID")
    secondary_patient_insurance_id: str | None = Field(
        default=None, alias="SECONDARYPATIENTINSURANCEID"
    )
    department_id: int = Field(ge=1, alias="DEPARTMENTID")
    patient_department_id: int = Field(ge=1, alias="PATIENTDEPARTMENTID")
    diagnosis_1: str = Field(alias="DIAGNOSIS1")
    diagnosis_2: str | None = Field(default=None, alias="DIAGNOSIS2")
    diagnosis_3: str | None = Field(default=None, alias="DIAGNOSIS3")
    diagnosis_4: str | None = Field(default=None, alias="DIAGNOSIS4")
    current_status: str = Field(alias="CURRENTSTATUS")
    outstanding_balance: float = Field(ge=0.0, alias="OUTSTANDINGBALANCE")
    last_billed_date: datetime = Field(alias="LASTBILLEDDATE")


CSV_MODEL_REGISTRY: dict[str, type[SyntheaBaseModel]] = {
    "organizations.csv": OrganizationRecord,
    "providers.csv": ProviderRecord,
    "payers.csv": PayerRecord,
    "patients.csv": PatientRecord,
    "encounters.csv": EncounterRecord,
    "conditions.csv": ConditionRecord,
    "medications.csv": MedicationRecord,
    "observations.csv": ObservationRecord,
    "procedures.csv": ProcedureRecord,
    "claims.csv": ClaimRecord,
}


def validate_synthea_directory(data_dir: Path) -> dict[str, int]:
    """Validate all 10 Synthea CSV tables in ``data_dir`` against Pydantic v2 schemas."""
    counts: dict[str, int] = {}
    for filename, model_cls in CSV_MODEL_REGISTRY.items():
        csv_path = data_dir / filename
        if not csv_path.exists():
            msg = f"Missing expected Synthea table: {csv_path}"
            raise FileNotFoundError(msg)
        row_count = 0
        with csv_path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                model_cls.model_validate(row)
                row_count += 1
        counts[filename] = row_count
    return counts
