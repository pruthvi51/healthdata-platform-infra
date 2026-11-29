"""High-performance synthetic EHR generator producing standard Synthea-compatible CSV tables
and optional HL7 FHIR R4 patient clinical history bundles.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Literal

from faker import Faker

from generator.schemas.clinical_models import (
    ClaimRecord,
    ConditionRecord,
    EncounterRecord,
    MedicationRecord,
    ObservationRecord,
    OrganizationRecord,
    PatientRecord,
    PayerRecord,
    ProcedureRecord,
    ProviderRecord,
)

ScaleTier = Literal["small", "medium", "large"]

SCALE_TIERS: dict[ScaleTier, int] = {
    "small": 1_000,
    "medium": 10_000,
    "large": 100_000,
}

DEFAULT_REFERENCE_DATE = date(2026, 1, 1)

ORGANIZATION_HEADERS: tuple[str, ...] = (
    "Id",
    "NAME",
    "ADDRESS",
    "CITY",
    "STATE",
    "ZIP",
    "LAT",
    "LON",
    "PHONE",
    "REVENUE",
    "UTILIZATION",
)
PROVIDER_HEADERS: tuple[str, ...] = (
    "Id",
    "ORGANIZATION",
    "NAME",
    "GENDER",
    "SPECIALITY",
    "ADDRESS",
    "CITY",
    "STATE",
    "ZIP",
    "LAT",
    "LON",
    "UTILIZATION",
)
PAYER_HEADERS: tuple[str, ...] = (
    "Id",
    "NAME",
    "CITY",
    "STATE_HEADQUARTERED",
    "ZIP",
    "PHONE",
    "AMOUNT_COVERED",
    "AMOUNT_UNCOVERED",
    "REVENUE",
    "COVERED_ENCOUNTERS",
    "UNCOVERED_ENCOUNTERS",
    "COVERED_MEDICATIONS",
    "UNCOVERED_MEDICATIONS",
    "COVERED_PROCEDURES",
    "UNCOVERED_PROCEDURES",
    "UNIQUE_CUSTOMERS",
    "QOLS_AVG",
    "MEMBER_MONTHS",
)
PATIENT_HEADERS: tuple[str, ...] = (
    "Id",
    "BIRTHDATE",
    "DEATHDATE",
    "SSN",
    "DRIVERS",
    "PASSPORT",
    "PREFIX",
    "FIRST",
    "LAST",
    "MARITAL",
    "RACE",
    "ETHNICITY",
    "GENDER",
    "BIRTHPLACE",
    "ADDRESS",
    "CITY",
    "STATE",
    "COUNTY",
    "ZIP",
    "HEALTHCARE_EXPENSES",
    "HEALTHCARE_COVERAGE",
)
ENCOUNTER_HEADERS: tuple[str, ...] = (
    "Id",
    "START",
    "STOP",
    "PATIENT",
    "ORGANIZATION",
    "PROVIDER",
    "PAYER",
    "ENCOUNTERCLASS",
    "CODE",
    "DESCRIPTION",
    "BASE_ENCOUNTER_COST",
    "TOTAL_CLAIM_COST",
    "PAYER_COVERAGE",
    "REASONCODE",
    "REASONDESCRIPTION",
)
CONDITION_HEADERS: tuple[str, ...] = (
    "START",
    "STOP",
    "PATIENT",
    "ENCOUNTER",
    "CODE",
    "DESCRIPTION",
)
MEDICATION_HEADERS: tuple[str, ...] = (
    "START",
    "STOP",
    "PATIENT",
    "PAYER",
    "ENCOUNTER",
    "CODE",
    "DESCRIPTION",
    "BASE_COST",
    "PAYER_COVERAGE",
    "DISPENSES",
    "TOTALCOST",
    "REASONCODE",
    "REASONDESCRIPTION",
)
OBSERVATION_HEADERS: tuple[str, ...] = (
    "DATE",
    "PATIENT",
    "ENCOUNTER",
    "CODE",
    "DESCRIPTION",
    "VALUE",
    "UNITS",
    "TYPE",
)
PROCEDURE_HEADERS: tuple[str, ...] = (
    "START",
    "STOP",
    "PATIENT",
    "ENCOUNTER",
    "CODE",
    "DESCRIPTION",
    "BASE_COST",
    "REASONCODE",
    "REASONDESCRIPTION",
)
CLAIM_HEADERS: tuple[str, ...] = (
    "Id",
    "PATIENTID",
    "PROVIDERID",
    "PRIMARYPATIENTINSURANCEID",
    "SECONDARYPATIENTINSURANCEID",
    "DEPARTMENTID",
    "PATIENTDEPARTMENTID",
    "DIAGNOSIS1",
    "DIAGNOSIS2",
    "DIAGNOSIS3",
    "DIAGNOSIS4",
    "CURRENTSTATUS",
    "OUTSTANDINGBALANCE",
    "LASTBILLEDDATE",
)


@dataclass(frozen=True)
class USMetroLocation:
    """Geographic metro region for diversified US patient/facility assignment."""

    city: str
    state: str
    state_abbr: str
    county: str
    zip_prefix: str
    lat: float
    lon: float


US_LOCATIONS: tuple[USMetroLocation, ...] = (
    USMetroLocation("Seattle", "Washington", "WA", "King", "981", 47.6062, -122.3321),
    USMetroLocation("Boston", "Massachusetts", "MA", "Suffolk", "021", 42.3601, -71.0589),
    USMetroLocation("Austin", "Texas", "TX", "Travis", "787", 30.2672, -97.7431),
    USMetroLocation("Chicago", "Illinois", "IL", "Cook", "606", 41.8781, -87.6298),
    USMetroLocation("San Diego", "California", "CA", "San Diego", "921", 32.7157, -117.1611),
    USMetroLocation("New York", "New York", "NY", "New York", "100", 40.7128, -74.0060),
    USMetroLocation("Atlanta", "Georgia", "GA", "Fulton", "303", 33.7490, -84.3880),
    USMetroLocation("Denver", "Colorado", "CO", "Denver", "802", 39.7392, -104.9903),
    USMetroLocation("Philadelphia", "Pennsylvania", "PA", "Philadelphia", "191", 39.9526, -75.1652),
    USMetroLocation("Miami", "Florida", "FL", "Miami-Dade", "331", 25.7617, -80.1918),
    USMetroLocation("Charlotte", "North Carolina", "NC", "Mecklenburg", "282", 35.2271, -80.8431),
    USMetroLocation("Columbus", "Ohio", "OH", "Franklin", "432", 39.9612, -82.9988),
)


@dataclass(frozen=True)
class ConditionProfile:
    """Clinical disease profile linking SNOMED CT, ICD-10-CM, RxNorm meds, and procedures."""

    snomed_code: str
    description: str
    icd10_code: str
    chronic: bool
    medications: tuple[tuple[str, str, float], ...]
    procedures: tuple[tuple[str, str, float], ...]


CONDITION_PROFILES: tuple[ConditionProfile, ...] = (
    ConditionProfile(
        snomed_code="44054006",
        description="Type 2 diabetes mellitus",
        icd10_code="E11.9",
        chronic=True,
        medications=(
            ("860975", "Metformin 500 MG Oral Tablet", 15.00),
            ("897122", "Empagliflozin 10 MG Oral Tablet", 145.00),
        ),
        procedures=(
            ("170747005", "Diabetic retinopathy screening", 180.00),
            ("430193006", "Medication Reconciliation (procedure)", 95.00),
        ),
    ),
    ConditionProfile(
        snomed_code="38341003",
        description="Hypertension",
        icd10_code="I10",
        chronic=True,
        medications=(
            ("311671", "Lisinopril 10 MG Oral Tablet", 10.00),
            ("197361", "Amlodipine 5 MG Oral Tablet", 12.50),
        ),
        procedures=(("268400002", "12 lead ECG", 165.00),),
    ),
    ConditionProfile(
        snomed_code="55822004",
        description="Hyperlipidemia",
        icd10_code="E78.5",
        chronic=True,
        medications=(("197591", "Atorvastatin 20 MG Oral Tablet", 22.00),),
        procedures=(("252160004", "Lipid panel screening", 85.00),),
    ),
    ConditionProfile(
        snomed_code="195967001",
        description="Asthma",
        icd10_code="J45.909",
        chronic=True,
        medications=(
            ("896006", "Fluticasone propionate 0.05 MG/ACTUAT Inhaler", 35.00),
            ("745679", "Albuterol 0.09 MG/ACTUAT Metered Dose Inhaler", 28.00),
        ),
        procedures=(("127783003", "Spirometry (procedure)", 140.00),),
    ),
    ConditionProfile(
        snomed_code="53741008",
        description="Coronary arteriosclerosis",
        icd10_code="I25.10",
        chronic=True,
        medications=(
            ("243670", "Aspirin 81 MG Delayed Release Oral Tablet", 8.50),
            ("200031", "Carvedilol 25 MG Oral Tablet", 19.00),
        ),
        procedures=(("40701008", "Echocardiography (procedure)", 420.00),),
    ),
    ConditionProfile(
        snomed_code="433144002",
        description="Chronic kidney disease stage 3",
        icd10_code="N18.30",
        chronic=True,
        medications=(("311671", "Lisinopril 10 MG Oral Tablet", 10.00),),
        procedures=(("73761001", "Renal function panel assessment", 155.00),),
    ),
    ConditionProfile(
        snomed_code="10509002",
        description="Acute bronchitis",
        icd10_code="J20.9",
        chronic=False,
        medications=(
            ("1049630", "Dextromethorphan Hydrobromide 15 MG Oral Capsule", 11.00),
        ),
        procedures=(("399208008", "Plain chest X-ray (procedure)", 210.00),),
    ),
    ConditionProfile(
        snomed_code="195662009",
        description="Acute viral pharyngitis",
        icd10_code="J02.9",
        chronic=False,
        medications=(("313782", "Acetaminophen 325 MG Oral Tablet", 7.50),),
        procedures=(("117015009", "Throat culture (procedure)", 75.00),),
    ),
)

PREVENTIVE_PROCEDURES: tuple[tuple[str, str, float], ...] = (
    ("430193006", "Medication Reconciliation (procedure)", 95.00),
    ("710824005", "Assessment of health and social care needs", 110.00),
    ("410620009", "Well child visit (procedure)", 125.00),
)

ENCOUNTER_CLASS_SPECS: tuple[tuple[str, str, str, float], ...] = (
    ("wellness", "185349003", "Encounter for check up", 145.00),
    ("ambulatory", "185345009", "Encounter for symptom", 165.00),
    ("urgentcare", "371883000", "Outpatient urgent care procedure", 320.00),
    ("emergency", "50849002", "Emergency room admission", 1250.00),
    ("inpatient", "32485007", "Hospital admission", 4600.00),
)

PROVIDER_SPECIALTIES: tuple[str, ...] = (
    "General Practice",
    "Internal Medicine",
    "Family Medicine",
    "Cardiology",
    "Endocrinology",
    "Pediatrics",
    "Emergency Medicine",
    "Pulmonology",
)

PAYER_TEMPLATES: tuple[tuple[str, str, str, str, float], ...] = (
    ("Medicare", "Baltimore", "MD", "21244", 0.85),
    ("Medicaid", "Baltimore", "MD", "21244", 0.90),
    ("Blue Cross Blue Shield", "Chicago", "IL", "60601", 0.82),
    ("UnitedHealthcare", "Minnetonka", "MN", "55343", 0.80),
    ("Aetna", "Hartford", "CT", "06156", 0.78),
    ("Cigna Health", "Bloomfield", "CT", "06002", 0.80),
    ("Humana", "Louisville", "KY", "40202", 0.79),
    ("NO_INSURANCE", "Self-Pay", "US", "00000", 0.00),
)


@dataclass
class GenerationSummary:
    """Summary counts produced by ``generate_dataset``."""

    output_dir: Path
    seed: int
    patients: int = 0
    organizations: int = 0
    providers: int = 0
    payers: int = 0
    encounters: int = 0
    conditions: int = 0
    medications: int = 0
    observations: int = 0
    procedures: int = 0
    claims: int = 0
    fhir_bundles: int = 0


@dataclass
class _MutableOrg:
    id: str
    name: str
    address: str
    city: str
    state: str
    zip_code: str
    lat: float
    lon: float
    phone: str
    revenue: float = 0.0
    utilization: int = 0


@dataclass
class _MutableProvider:
    id: str
    organization_id: str
    name: str
    gender: str
    speciality: str
    address: str
    city: str
    state: str
    zip_code: str
    lat: float
    lon: float
    utilization: int = 0


@dataclass
class _MutablePayer:
    id: str
    name: str
    city: str
    state_headquartered: str
    zip_code: str
    phone: str
    coverage_ratio: float
    amount_covered: float = 0.0
    amount_uncovered: float = 0.0
    revenue: float = 0.0
    covered_encounters: int = 0
    uncovered_encounters: int = 0
    covered_medications: int = 0
    uncovered_medications: int = 0
    covered_procedures: int = 0
    uncovered_procedures: int = 0
    customers: set[str] = field(default_factory=set)


def _det_uuid(rng: random.Random) -> str:
    """Generate a deterministic RFC 4122 v4 UUID from the seeded RNG."""
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _age_in_years(birth_dt: date, on_date: date) -> float:
    return max(0.0, (on_date - birth_dt).days / 365.25)


def _generate_observations_for_encounter(
    *,
    rng: random.Random,
    patient_id: str,
    encounter_id: str,
    obs_dt: datetime,
    age_years: float,
    adult_height_cm: float,
    adult_bmi_baseline: float,
    active_snomed_codes: set[str],
) -> list[ObservationRecord]:
    """Generate physiologically realistic, correlated LOINC vitals and lab panels."""
    has_htn = "38341003" in active_snomed_codes
    has_dm2 = "44054006" in active_snomed_codes
    has_hld = "55822004" in active_snomed_codes

    sys_mean = 142.0 if has_htn else 118.0
    systolic = round(_clamp(rng.gauss(sys_mean, 8.5), 105.0, 165.0), 1)
    dia_mean = 88.0 if has_htn else 74.0
    diastolic = round(_clamp(rng.gauss(dia_mean, 5.0), 62.0, min(98.0, systolic - 12.0)), 1)

    records: list[ObservationRecord] = [
        ObservationRecord(
            DATE=obs_dt,
            PATIENT=patient_id,
            ENCOUNTER=encounter_id,
            CODE="8480-6",
            DESCRIPTION="Systolic Blood Pressure",
            VALUE=f"{systolic:.1f}",
            UNITS="mmHg",
            TYPE="numeric",
        ),
        ObservationRecord(
            DATE=obs_dt,
            PATIENT=patient_id,
            ENCOUNTER=encounter_id,
            CODE="8462-4",
            DESCRIPTION="Diastolic Blood Pressure",
            VALUE=f"{diastolic:.1f}",
            UNITS="mmHg",
            TYPE="numeric",
        ),
    ]

    if age_years >= 18.0:
        height_cm = round(_clamp(adult_height_cm + rng.uniform(-0.3, 0.3), 150.0, 192.0), 1)
        height_m = height_cm / 100.0
        h2 = height_m * height_m
        bmi_min = max(18.5, 52.2 / h2)
        bmi_max = min(35.8, 111.8 / h2)
        target_bmi = _clamp(adult_bmi_baseline + rng.gauss(0.0, 0.6), bmi_min, bmi_max)
        weight_kg = round(_clamp(target_bmi * h2, 52.0, 112.0), 1)
        bmi_val = round(_clamp(weight_kg / h2, 18.5, 36.0), 1)

        records.extend(
            [
                ObservationRecord(
                    DATE=obs_dt,
                    PATIENT=patient_id,
                    ENCOUNTER=encounter_id,
                    CODE="8302-2",
                    DESCRIPTION="Body Height",
                    VALUE=f"{height_cm:.1f}",
                    UNITS="cm",
                    TYPE="numeric",
                ),
                ObservationRecord(
                    DATE=obs_dt,
                    PATIENT=patient_id,
                    ENCOUNTER=encounter_id,
                    CODE="29463-7",
                    DESCRIPTION="Body Weight",
                    VALUE=f"{weight_kg:.1f}",
                    UNITS="kg",
                    TYPE="numeric",
                ),
                ObservationRecord(
                    DATE=obs_dt,
                    PATIENT=patient_id,
                    ENCOUNTER=encounter_id,
                    CODE="39156-5",
                    DESCRIPTION="Body Mass Index (BMI)",
                    VALUE=f"{bmi_val:.1f}",
                    UNITS="kg/m2",
                    TYPE="numeric",
                ),
            ]
        )
    else:
        ped_weight = round(_clamp(16.0 + age_years * 2.9 + rng.gauss(0.0, 2.2), 14.0, 72.0), 1)
        records.append(
            ObservationRecord(
                DATE=obs_dt,
                PATIENT=patient_id,
                ENCOUNTER=encounter_id,
                CODE="29463-7",
                DESCRIPTION="Body Weight",
                VALUE=f"{ped_weight:.1f}",
                UNITS="kg",
                TYPE="numeric",
            )
        )

    if has_dm2 or rng.random() < 0.45:
        a1c_raw = rng.gauss(7.7, 0.85) if has_dm2 else rng.gauss(5.4, 0.3)
        a1c_low, a1c_high = (6.5, 10.2) if has_dm2 else (4.8, 6.2)
        a1c = round(_clamp(a1c_raw, a1c_low, a1c_high), 1)
        records.append(
            ObservationRecord(
                DATE=obs_dt,
                PATIENT=patient_id,
                ENCOUNTER=encounter_id,
                CODE="4548-4",
                DESCRIPTION="Hemoglobin A1c",
                VALUE=f"{a1c:.1f}",
                UNITS="%",
                TYPE="numeric",
            )
        )

    if has_hld or age_years >= 30.0 or rng.random() < 0.35:
        ldl_raw = rng.gauss(148.0, 15.0) if has_hld else rng.gauss(106.0, 17.0)
        ldl = round(_clamp(ldl_raw, 70.0, 185.0), 1)
        hdl = round(_clamp(rng.gauss(54.0, 9.0), 35.0, 80.0), 1)
        records.extend(
            [
                ObservationRecord(
                    DATE=obs_dt,
                    PATIENT=patient_id,
                    ENCOUNTER=encounter_id,
                    CODE="2089-1",
                    DESCRIPTION="LDL Cholesterol",
                    VALUE=f"{ldl:.1f}",
                    UNITS="mg/dL",
                    TYPE="numeric",
                ),
                ObservationRecord(
                    DATE=obs_dt,
                    PATIENT=patient_id,
                    ENCOUNTER=encounter_id,
                    CODE="2085-9",
                    DESCRIPTION="HDL Cholesterol",
                    VALUE=f"{hdl:.1f}",
                    UNITS="mg/dL",
                    TYPE="numeric",
                ),
            ]
        )

    return records


def _build_fhir_patient_bundle(
    *,
    rng: random.Random,
    patient: PatientRecord,
    org: OrganizationRecord,
    provider: ProviderRecord,
    encounters: list[EncounterRecord],
    conditions: list[ConditionRecord],
    observations: list[ObservationRecord],
    medications: list[MedicationRecord],
    procedures: list[ProcedureRecord],
) -> dict[str, Any]:
    """Build a valid HL7 FHIR R4 collection Bundle JSON for a single patient."""
    gender_map = {"M": "male", "F": "female"}
    entries: list[dict[str, Any]] = []

    patient_resource: dict[str, Any] = {
        "resourceType": "Patient",
        "id": patient.id,
        "identifier": [
            {"system": "http://hl7.org/fhir/sid/us-ssn", "value": patient.ssn},
        ],
        "name": [
            {
                "use": "official",
                "family": patient.last_name,
                "given": [patient.first_name],
            }
        ],
        "gender": gender_map.get(patient.gender, "unknown"),
        "birthDate": patient.birthdate.isoformat(),
        "address": [
            {
                "line": [patient.address],
                "city": patient.city,
                "district": patient.county or "",
                "state": patient.state,
                "postalCode": patient.zip_code or "",
                "country": "US",
            }
        ],
    }
    if patient.deathdate is not None:
        patient_resource["deceasedDateTime"] = patient.deathdate.isoformat()
    entries.append({"fullUrl": f"urn:uuid:{patient.id}", "resource": patient_resource})

    entries.append(
        {
            "fullUrl": f"urn:uuid:{org.id}",
            "resource": {
                "resourceType": "Organization",
                "id": org.id,
                "name": org.name,
                "telecom": [{"system": "phone", "value": org.phone}],
                "address": [
                    {
                        "line": [org.address],
                        "city": org.city,
                        "state": org.state,
                        "postalCode": org.zip_code,
                        "country": "US",
                    }
                ],
            },
        }
    )

    entries.append(
        {
            "fullUrl": f"urn:uuid:{provider.id}",
            "resource": {
                "resourceType": "Practitioner",
                "id": provider.id,
                "name": [{"text": provider.name}],
                "gender": gender_map.get(provider.gender, "unknown"),
            },
        }
    )

    for enc in encounters:
        entries.append(
            {
                "fullUrl": f"urn:uuid:{enc.id}",
                "resource": {
                    "resourceType": "Encounter",
                    "id": enc.id,
                    "status": "finished",
                    "class": {
                        "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                        "code": enc.encounter_class.upper(),
                    },
                    "type": [
                        {
                            "coding": [
                                {
                                    "system": "http://snomed.info/sct",
                                    "code": enc.code,
                                    "display": enc.description,
                                }
                            ]
                        }
                    ],
                    "subject": {"reference": f"urn:uuid:{patient.id}"},
                    "participant": [
                        {"individual": {"reference": f"urn:uuid:{enc.provider_id}"}}
                    ],
                    "period": {
                        "start": enc.start_time.isoformat(),
                        "end": (enc.stop_time or enc.start_time).isoformat(),
                    },
                    "serviceProvider": {"reference": f"urn:uuid:{enc.organization_id}"},
                },
            }
        )

    for cond in conditions:
        cond_id = _det_uuid(rng)
        cond_res: dict[str, Any] = {
            "resourceType": "Condition",
            "id": cond_id,
            "clinicalStatus": {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                        "code": "resolved" if cond.stop_date else "active",
                    }
                ]
            },
            "verificationStatus": {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/condition-ver-status",
                        "code": "confirmed",
                    }
                ]
            },
            "code": {
                "coding": [
                    {
                        "system": "http://snomed.info/sct",
                        "code": cond.code,
                        "display": cond.description,
                    }
                ],
                "text": cond.description,
            },
            "subject": {"reference": f"urn:uuid:{patient.id}"},
            "encounter": {"reference": f"urn:uuid:{cond.encounter_id}"},
            "onsetDateTime": cond.start_date.isoformat(),
        }
        if cond.stop_date is not None:
            cond_res["abatementDateTime"] = cond.stop_date.isoformat()
        entries.append({"fullUrl": f"urn:uuid:{cond_id}", "resource": cond_res})

    for obs in observations:
        obs_id = _det_uuid(rng)
        obs_res: dict[str, Any] = {
            "resourceType": "Observation",
            "id": obs_id,
            "status": "final",
            "code": {
                "coding": [
                    {
                        "system": "http://loinc.org",
                        "code": obs.code,
                        "display": obs.description,
                    }
                ],
                "text": obs.description,
            },
            "subject": {"reference": f"urn:uuid:{patient.id}"},
            "encounter": {"reference": f"urn:uuid:{obs.encounter_id}"},
            "effectiveDateTime": obs.date_time.isoformat(),
            "valueQuantity": {
                "value": float(obs.value),
                "unit": obs.units or "",
                "system": "http://unitsofmeasure.org",
                "code": obs.units or "",
            },
        }
        entries.append({"fullUrl": f"urn:uuid:{obs_id}", "resource": obs_res})

    for med in medications:
        med_id = _det_uuid(rng)
        entries.append(
            {
                "fullUrl": f"urn:uuid:{med_id}",
                "resource": {
                    "resourceType": "MedicationRequest",
                    "id": med_id,
                    "status": "completed" if med.stop_time else "active",
                    "intent": "order",
                    "medicationCodeableConcept": {
                        "coding": [
                            {
                                "system": "http://www.nlm.nih.gov/research/umls/rxnorm",
                                "code": med.code,
                                "display": med.description,
                            }
                        ],
                        "text": med.description,
                    },
                    "subject": {"reference": f"urn:uuid:{patient.id}"},
                    "encounter": {"reference": f"urn:uuid:{med.encounter_id}"},
                    "authoredOn": med.start_time.isoformat(),
                },
            }
        )

    for proc in procedures:
        proc_id = _det_uuid(rng)
        entries.append(
            {
                "fullUrl": f"urn:uuid:{proc_id}",
                "resource": {
                    "resourceType": "Procedure",
                    "id": proc_id,
                    "status": "completed",
                    "code": {
                        "coding": [
                            {
                                "system": "http://snomed.info/sct",
                                "code": proc.code,
                                "display": proc.description,
                            }
                        ],
                        "text": proc.description,
                    },
                    "subject": {"reference": f"urn:uuid:{patient.id}"},
                    "encounter": {"reference": f"urn:uuid:{proc.encounter_id}"},
                    "performedPeriod": {
                        "start": proc.start_time.isoformat(),
                        "end": (proc.stop_time or proc.start_time).isoformat(),
                    },
                },
            }
        )

    return {
        "resourceType": "Bundle",
        "id": _det_uuid(rng),
        "type": "collection",
        "entry": entries,
    }


def resolve_patient_count(patients: int | None = None, tier: ScaleTier | None = None) -> int:
    """Resolve requested cohort size from explicit ``--patients`` or named ``--tier``."""
    if patients is not None:
        if patients < 1:
            msg = f"patients must be >= 1, got {patients}"
            raise ValueError(msg)
        return patients
    if tier is not None:
        return SCALE_TIERS[tier]
    return SCALE_TIERS["small"]


def generate_dataset(
    num_patients: int,
    output_dir: Path,
    seed: int = 42,
    *,
    export_fhir: bool = False,
    fhir_max_bundles: int | None = None,
    reference_date: date = DEFAULT_REFERENCE_DATE,
) -> GenerationSummary:
    """Generate a complete 10-table Synthea EHR dataset with Pydantic v2 contract validation."""
    if num_patients < 1:
        msg = f"num_patients must be >= 1, got {num_patients}"
        raise ValueError(msg)

    rng = random.Random(seed)
    fake = Faker("en_US")
    fake.seed_instance(seed)

    output_dir.mkdir(parents=True, exist_ok=True)
    fhir_dir = output_dir / "fhir"
    if export_fhir:
        fhir_dir.mkdir(parents=True, exist_ok=True)

    summary = GenerationSummary(output_dir=output_dir, seed=seed)

    # 1. Initialize Organizations & Providers across all 12 US metro areas
    orgs: list[_MutableOrg] = []
    providers_by_org: dict[str, list[_MutableProvider]] = {}
    all_providers: list[_MutableProvider] = []

    for loc in US_LOCATIONS:
        for idx, suffix in enumerate(("Medical Center", "Community Health Clinic")):
            org_id = _det_uuid(rng)
            zip_code = f"{loc.zip_prefix}{10 + idx * 12:02d}"
            org = _MutableOrg(
                id=org_id,
                name=f"{loc.city} {suffix}",
                address=fake.street_address(),
                city=loc.city,
                state=loc.state,
                zip_code=zip_code,
                lat=round(loc.lat + rng.uniform(-0.04, 0.04), 6),
                lon=round(loc.lon + rng.uniform(-0.04, 0.04), 6),
                phone=fake.numerify(text="###-###-####"),
            )
            orgs.append(org)
            org_provs: list[_MutableProvider] = []
            for _ in range(3):
                p_gender = rng.choice(("M", "F"))
                p_first = (
                    fake.first_name_male() if p_gender == "M" else fake.first_name_female()
                )
                prov = _MutableProvider(
                    id=_det_uuid(rng),
                    organization_id=org_id,
                    name=f"Dr. {p_first} {fake.last_name()}",
                    gender=p_gender,
                    speciality=rng.choice(PROVIDER_SPECIALTIES),
                    address=org.address,
                    city=loc.city,
                    state=loc.state,
                    zip_code=zip_code,
                    lat=org.lat,
                    lon=org.lon,
                )
                org_provs.append(prov)
                all_providers.append(prov)
            providers_by_org[org_id] = org_provs

    # 2. Initialize Payers
    payers: list[_MutablePayer] = [
        _MutablePayer(
            id=_det_uuid(rng),
            name=name,
            city=city,
            state_headquartered=st,
            zip_code=zp,
            phone=fake.numerify(text="800-###-####"),
            coverage_ratio=cov_ratio,
        )
        for name, city, st, zp, cov_ratio in PAYER_TEMPLATES
    ]

    # Map metro index -> organizations in that metro
    orgs_by_metro: dict[str, list[_MutableOrg]] = {}
    for org in orgs:
        orgs_by_metro.setdefault(org.city, []).append(org)

    patients_csv = output_dir / "patients.csv"
    encounters_csv = output_dir / "encounters.csv"
    conditions_csv = output_dir / "conditions.csv"
    medications_csv = output_dir / "medications.csv"
    observations_csv = output_dir / "observations.csv"
    procedures_csv = output_dir / "procedures.csv"
    claims_csv = output_dir / "claims.csv"

    chronic_profiles = [c for c in CONDITION_PROFILES if c.chronic]
    acute_profiles = [c for c in CONDITION_PROFILES if not c.chronic]

    with (
        patients_csv.open("w", encoding="utf-8", newline="") as f_pat,
        encounters_csv.open("w", encoding="utf-8", newline="") as f_enc,
        conditions_csv.open("w", encoding="utf-8", newline="") as f_con,
        medications_csv.open("w", encoding="utf-8", newline="") as f_med,
        observations_csv.open("w", encoding="utf-8", newline="") as f_obs,
        procedures_csv.open("w", encoding="utf-8", newline="") as f_prc,
        claims_csv.open("w", encoding="utf-8", newline="") as f_clm,
    ):
        w_pat = csv.writer(f_pat)
        w_enc = csv.writer(f_enc)
        w_con = csv.writer(f_con)
        w_med = csv.writer(f_med)
        w_obs = csv.writer(f_obs)
        w_prc = csv.writer(f_prc)
        w_clm = csv.writer(f_clm)

        w_pat.writerow(PATIENT_HEADERS)
        w_enc.writerow(ENCOUNTER_HEADERS)
        w_con.writerow(CONDITION_HEADERS)
        w_med.writerow(MEDICATION_HEADERS)
        w_obs.writerow(OBSERVATION_HEADERS)
        w_prc.writerow(PROCEDURE_HEADERS)
        w_clm.writerow(CLAIM_HEADERS)

        for _ in range(num_patients):
            pid = _det_uuid(rng)
            loc = rng.choice(US_LOCATIONS)
            gender = rng.choice(("M", "F"))
            first_name = (
                fake.first_name_male() if gender == "M" else fake.first_name_female()
            )
            last_name = fake.last_name()

            age_days = rng.randint(5 * 365, 85 * 365)
            birth_dt = reference_date - timedelta(days=age_days)

            is_deceased = rng.random() < 0.08
            death_dt: date | None = None
            if is_deceased:
                min_death = birth_dt + timedelta(days=max(365, int(age_days * 0.55)))
                if min_death >= reference_date:
                    min_death = reference_date - timedelta(days=30)
                span_days = max(1, (reference_date - min_death).days)
                death_dt = min_death + timedelta(days=rng.randint(0, span_days))

            end_limit_date = death_dt if death_dt is not None else reference_date
            age_at_end = _age_in_years(birth_dt, end_limit_date)

            # Primary & optional secondary payer selection based on age
            if age_at_end >= 65.0:
                primary_payer = payers[0]  # Medicare
            elif rng.random() < 0.14:
                primary_payer = payers[1]  # Medicaid
            elif rng.random() < 0.05:
                primary_payer = payers[-1]  # NO_INSURANCE
            else:
                primary_payer = rng.choice(payers[2:-1])
            primary_payer.customers.add(pid)

            secondary_payer: _MutablePayer | None = None
            if primary_payer.name == "Medicare" and rng.random() < 0.35:
                secondary_payer = rng.choice(payers[2:-1])
                secondary_payer.customers.add(pid)

            home_org = rng.choice(orgs_by_metro[loc.city])
            home_provider = rng.choice(providers_by_org[home_org.id])

            adult_height = _clamp(
                rng.gauss(175.0 if gender == "M" else 163.0, 6.2),
                150.0,
                192.0,
            )
            adult_bmi = _clamp(rng.gauss(26.2, 3.8), 19.5, 34.0)

            # Predetermine patient's chronic susceptibilities based on age
            max_chronic = 0 if age_at_end < 18 else (2 if age_at_end < 45 else 3)
            susceptible_chronic = rng.sample(
                chronic_profiles,
                k=rng.randint(0, max_chronic),
            )

            # Build chronologically sorted encounter start dates safely inside [birth, end_limit]
            earliest_enc = max(
                birth_dt + timedelta(days=30),
                end_limit_date - timedelta(days=365 * 8),
            )
            latest_enc = end_limit_date - timedelta(days=4)
            if earliest_enc > latest_enc:
                earliest_enc = birth_dt
                latest_enc = end_limit_date

            num_enc = rng.randint(2, 8)
            window_days = max(0, (latest_enc - earliest_enc).days)
            sampled_offsets = sorted(
                rng.randint(0, window_days) for _ in range(num_enc)
            )

            active_chronic: dict[str, ConditionProfile] = {}
            patient_total_expenses = 0.0
            patient_total_coverage = 0.0

            pat_encounters: list[EncounterRecord] = []
            pat_conditions: list[ConditionRecord] = []
            pat_medications: list[MedicationRecord] = []
            pat_observations: list[ObservationRecord] = []
            pat_procedures: list[ProcedureRecord] = []

            end_cutoff_dt = datetime.combine(end_limit_date, time(23, 0, 0))

            for enc_idx, day_offset in enumerate(sampled_offsets):
                enc_id = _det_uuid(rng)
                enc_date = earliest_enc + timedelta(days=day_offset)
                start_dt = datetime.combine(
                    enc_date,
                    time(hour=rng.randint(8, 16), minute=rng.choice((0, 15, 30, 45))),
                )
                if start_dt > end_cutoff_dt:
                    start_dt = datetime.combine(end_limit_date, time(9, 0, 0))

                enc_class, enc_code, enc_desc, base_cost = rng.choices(
                    ENCOUNTER_CLASS_SPECS,
                    weights=(35, 38, 12, 10, 5),
                    k=1,
                )[0]
                duration_hours = (
                    rng.randint(24, 72) if enc_class == "inpatient" else rng.randint(1, 3)
                )
                stop_dt = min(start_dt + timedelta(hours=duration_hours), end_cutoff_dt)

                enc_org = home_org if rng.random() < 0.85 else rng.choice(orgs)
                enc_prov = (
                    home_provider
                    if enc_org.id == home_org.id and rng.random() < 0.75
                    else rng.choice(providers_by_org[enc_org.id])
                )

                # Diagnose a new chronic or acute condition on selected encounters
                newly_diagnosed: ConditionProfile | None = None
                remaining_chronic = [
                    c for c in susceptible_chronic if c.snomed_code not in active_chronic
                ]
                if remaining_chronic and (enc_idx == 0 or rng.random() < 0.55):
                    newly_diagnosed = remaining_chronic[0]
                    active_chronic[newly_diagnosed.snomed_code] = newly_diagnosed
                elif enc_class in ("ambulatory", "urgentcare", "emergency") and rng.random() < 0.35:
                    newly_diagnosed = rng.choice(acute_profiles)

                reason_profile: ConditionProfile | None = newly_diagnosed or (
                    rng.choice(list(active_chronic.values())) if active_chronic else None
                )

                tot_claim_cost = round(base_cost + rng.uniform(25.0, 420.0), 2)
                cov_amt = round(tot_claim_cost * primary_payer.coverage_ratio, 2)
                uncov_amt = round(max(0.0, tot_claim_cost - cov_amt), 2)

                enc_record = EncounterRecord(
                    Id=enc_id,
                    START=start_dt,
                    STOP=stop_dt,
                    PATIENT=pid,
                    ORGANIZATION=enc_org.id,
                    PROVIDER=enc_prov.id,
                    PAYER=primary_payer.id,
                    ENCOUNTERCLASS=enc_class,
                    CODE=enc_code,
                    DESCRIPTION=enc_desc,
                    BASE_ENCOUNTER_COST=round(base_cost, 2),
                    TOTAL_CLAIM_COST=tot_claim_cost,
                    PAYER_COVERAGE=cov_amt,
                    REASONCODE=reason_profile.snomed_code if reason_profile else None,
                    REASONDESCRIPTION=reason_profile.description if reason_profile else None,
                )
                w_enc.writerow(enc_record.to_csv_row(ENCOUNTER_HEADERS))
                pat_encounters.append(enc_record)
                summary.encounters += 1

                enc_org.utilization += 1
                enc_org.revenue = round(enc_org.revenue + tot_claim_cost, 2)
                enc_prov.utilization += 1
                if cov_amt > 0:
                    primary_payer.covered_encounters += 1
                    primary_payer.amount_covered = round(
                        primary_payer.amount_covered + cov_amt, 2
                    )
                else:
                    primary_payer.uncovered_encounters += 1
                primary_payer.amount_uncovered = round(
                    primary_payer.amount_uncovered + uncov_amt, 2
                )
                primary_payer.revenue = round(primary_payer.revenue + tot_claim_cost * 1.12, 2)
                patient_total_expenses += tot_claim_cost
                patient_total_coverage += cov_amt

                # Record condition if newly diagnosed
                if newly_diagnosed is not None:
                    cond_stop: date | None = None
                    if not newly_diagnosed.chronic:
                        resolved_date = start_dt.date() + timedelta(days=rng.randint(5, 18))
                        cond_stop = min(resolved_date, end_limit_date)
                    cond_record = ConditionRecord(
                        START=start_dt.date(),
                        STOP=cond_stop,
                        PATIENT=pid,
                        ENCOUNTER=enc_id,
                        CODE=newly_diagnosed.snomed_code,
                        DESCRIPTION=newly_diagnosed.description,
                    )
                    w_con.writerow(cond_record.to_csv_row(CONDITION_HEADERS))
                    pat_conditions.append(cond_record)
                    summary.conditions += 1

                # Observations (physiologically bounded & correlated with active conditions)
                enc_age = _age_in_years(birth_dt, start_dt.date())
                active_codes = set(active_chronic.keys())
                if newly_diagnosed is not None:
                    active_codes.add(newly_diagnosed.snomed_code)

                obs_records = _generate_observations_for_encounter(
                    rng=rng,
                    patient_id=pid,
                    encounter_id=enc_id,
                    obs_dt=start_dt,
                    age_years=enc_age,
                    adult_height_cm=adult_height,
                    adult_bmi_baseline=adult_bmi,
                    active_snomed_codes=active_codes,
                )
                for obs_rec in obs_records:
                    w_obs.writerow(obs_rec.to_csv_row(OBSERVATION_HEADERS))
                pat_observations.extend(obs_records)
                summary.observations += len(obs_records)

                # Medications correlated with patient's diagnosed condition
                if reason_profile is not None and rng.random() < 0.78:
                    med_code, med_desc, med_base = rng.choice(reason_profile.medications)
                    dispenses = rng.randint(1, 6) if reason_profile.chronic else 1
                    med_total = round(med_base * dispenses, 2)
                    med_cov = round(med_total * primary_payer.coverage_ratio, 2)
                    med_stop_candidate = start_dt + timedelta(days=30 * dispenses)
                    med_stop: datetime | None = min(med_stop_candidate, end_cutoff_dt)
                    med_record = MedicationRecord(
                        START=start_dt,
                        STOP=med_stop,
                        PATIENT=pid,
                        PAYER=primary_payer.id,
                        ENCOUNTER=enc_id,
                        CODE=med_code,
                        DESCRIPTION=med_desc,
                        BASE_COST=round(med_base, 2),
                        PAYER_COVERAGE=med_cov,
                        DISPENSES=dispenses,
                        TOTALCOST=med_total,
                        REASONCODE=reason_profile.snomed_code,
                        REASONDESCRIPTION=reason_profile.description,
                    )
                    w_med.writerow(med_record.to_csv_row(MEDICATION_HEADERS))
                    pat_medications.append(med_record)
                    summary.medications += 1

                    if med_cov > 0:
                        primary_payer.covered_medications += 1
                        primary_payer.amount_covered = round(
                            primary_payer.amount_covered + med_cov, 2
                        )
                    else:
                        primary_payer.uncovered_medications += 1
                    primary_payer.amount_uncovered = round(
                        primary_payer.amount_uncovered + max(0.0, med_total - med_cov), 2
                    )
                    patient_total_expenses += med_total
                    patient_total_coverage += med_cov

                # Procedures correlated with condition or preventive visit
                if rng.random() < 0.55:
                    if reason_profile is not None:
                        proc_code, proc_desc, proc_cost = rng.choice(reason_profile.procedures)
                        proc_reason_code: str | None = reason_profile.snomed_code
                        proc_reason_desc: str | None = reason_profile.description
                    else:
                        proc_pool = (
                            PREVENTIVE_PROCEDURES[:2]
                            if enc_age >= 18.0
                            else PREVENTIVE_PROCEDURES
                        )
                        proc_code, proc_desc, proc_cost = rng.choice(proc_pool)
                        proc_reason_code = None
                        proc_reason_desc = None

                    proc_stop = min(start_dt + timedelta(minutes=45), stop_dt)
                    proc_record = ProcedureRecord(
                        START=start_dt,
                        STOP=proc_stop,
                        PATIENT=pid,
                        ENCOUNTER=enc_id,
                        CODE=proc_code,
                        DESCRIPTION=proc_desc,
                        BASE_COST=round(proc_cost, 2),
                        REASONCODE=proc_reason_code,
                        REASONDESCRIPTION=proc_reason_desc,
                    )
                    w_prc.writerow(proc_record.to_csv_row(PROCEDURE_HEADERS))
                    pat_procedures.append(proc_record)
                    summary.procedures += 1

                    proc_cov = round(proc_cost * primary_payer.coverage_ratio, 2)
                    if proc_cov > 0:
                        primary_payer.covered_procedures += 1
                        primary_payer.amount_covered = round(
                            primary_payer.amount_covered + proc_cov, 2
                        )
                    else:
                        primary_payer.uncovered_procedures += 1
                    primary_payer.amount_uncovered = round(
                        primary_payer.amount_uncovered + max(0.0, proc_cost - proc_cov), 2
                    )
                    patient_total_expenses += proc_cost
                    patient_total_coverage += proc_cov

                # Claims correlated with patient's actual ICD-10 diagnoses
                icd10_codes: list[str] = []
                if newly_diagnosed is not None:
                    icd10_codes.append(newly_diagnosed.icd10_code)
                for ch_prof in active_chronic.values():
                    if ch_prof.icd10_code not in icd10_codes:
                        icd10_codes.append(ch_prof.icd10_code)
                if not icd10_codes:
                    if enc_class in ("emergency", "urgentcare"):
                        icd10_codes.append("R07.9")
                    elif enc_age < 18.0:
                        icd10_codes.append("Z00.129")
                    else:
                        icd10_codes.append("Z00.00")

                padded_dx: list[str | None] = [
                    icd10_codes[i] if i < len(icd10_codes) else None for i in range(4)
                ]
                is_closed = rng.random() < 0.85
                outstanding = 0.0 if is_closed else uncov_amt
                dept_id = rng.randint(1, 12)
                clm_record = ClaimRecord(
                    Id=_det_uuid(rng),
                    PATIENTID=pid,
                    PROVIDERID=enc_prov.id,
                    PRIMARYPATIENTINSURANCEID=primary_payer.id,
                    SECONDARYPATIENTINSURANCEID=secondary_payer.id if secondary_payer else None,
                    DEPARTMENTID=dept_id,
                    PATIENTDEPARTMENTID=dept_id,
                    DIAGNOSIS1=padded_dx[0] or "Z00.00",
                    DIAGNOSIS2=padded_dx[1],
                    DIAGNOSIS3=padded_dx[2],
                    DIAGNOSIS4=padded_dx[3],
                    CURRENTSTATUS="CLOSED" if is_closed else "BILLED",
                    OUTSTANDINGBALANCE=round(outstanding, 2),
                    LASTBILLEDDATE=stop_dt,
                )
                w_clm.writerow(clm_record.to_csv_row(CLAIM_HEADERS))
                summary.claims += 1

            # Finalize and validate PatientRecord with accumulated clinical expenses
            is_adult = age_at_end >= 18.0
            marital = rng.choice(("M", "S", "D", "W")) if is_adult else "S"
            prefix = ("Mr." if gender == "M" else rng.choice(("Ms.", "Mrs."))) if is_adult else None
            drivers = fake.bothify(text="D#######") if age_at_end >= 16.0 else None
            passport = (
                fake.bothify(text="X########") if is_adult and rng.random() < 0.65 else None
            )
            pat_zip = f"{loc.zip_prefix}{rng.randint(10, 99):02d}"

            patient_record = PatientRecord(
                Id=pid,
                BIRTHDATE=birth_dt,
                DEATHDATE=death_dt,
                SSN=fake.ssn(),
                DRIVERS=drivers,
                PASSPORT=passport,
                PREFIX=prefix,
                FIRST=first_name,
                LAST=last_name,
                MARITAL=marital,
                RACE=rng.choice(("white", "black", "asian", "native", "other")),
                ETHNICITY=rng.choice(("hispanic", "nonhispanic")),
                GENDER=gender,
                BIRTHPLACE=f"{fake.city()} {loc.state_abbr} US",
                ADDRESS=fake.street_address(),
                CITY=loc.city,
                STATE=loc.state,
                COUNTY=loc.county,
                ZIP=pat_zip,
                HEALTHCARE_EXPENSES=round(patient_total_expenses, 2),
                HEALTHCARE_COVERAGE=round(patient_total_coverage, 2),
            )
            w_pat.writerow(patient_record.to_csv_row(PATIENT_HEADERS))
            summary.patients += 1

            if export_fhir and (
                fhir_max_bundles is None or summary.fhir_bundles < fhir_max_bundles
            ):
                org_model = OrganizationRecord(
                    Id=home_org.id,
                    NAME=home_org.name,
                    ADDRESS=home_org.address,
                    CITY=home_org.city,
                    STATE=home_org.state,
                    ZIP=home_org.zip_code,
                    LAT=home_org.lat,
                    LON=home_org.lon,
                    PHONE=home_org.phone,
                    REVENUE=round(home_org.revenue, 2),
                    UTILIZATION=home_org.utilization,
                )
                prov_model = ProviderRecord(
                    Id=home_provider.id,
                    ORGANIZATION=home_provider.organization_id,
                    NAME=home_provider.name,
                    GENDER=home_provider.gender,
                    SPECIALITY=home_provider.speciality,
                    ADDRESS=home_provider.address,
                    CITY=home_provider.city,
                    STATE=home_provider.state,
                    ZIP=home_provider.zip_code,
                    LAT=home_provider.lat,
                    LON=home_provider.lon,
                    UTILIZATION=home_provider.utilization,
                )
                bundle = _build_fhir_patient_bundle(
                    rng=rng,
                    patient=patient_record,
                    org=org_model,
                    provider=prov_model,
                    encounters=pat_encounters,
                    conditions=pat_conditions,
                    observations=pat_observations,
                    medications=pat_medications,
                    procedures=pat_procedures,
                )
                bundle_path = fhir_dir / f"patient_{pid}.json"
                bundle_path.write_text(json.dumps(bundle, indent=2), encoding="utf-8")
                summary.fhir_bundles += 1

    # 3. Write validated Organizations, Providers, and Payers dimension tables
    organizations_csv = output_dir / "organizations.csv"
    with organizations_csv.open("w", encoding="utf-8", newline="") as f_org:
        w_org = csv.writer(f_org)
        w_org.writerow(ORGANIZATION_HEADERS)
        for org in orgs:
            org_rec = OrganizationRecord(
                Id=org.id,
                NAME=org.name,
                ADDRESS=org.address,
                CITY=org.city,
                STATE=org.state,
                ZIP=org.zip_code,
                LAT=org.lat,
                LON=org.lon,
                PHONE=org.phone,
                REVENUE=round(org.revenue, 2),
                UTILIZATION=org.utilization,
            )
            w_org.writerow(org_rec.to_csv_row(ORGANIZATION_HEADERS))
            summary.organizations += 1

    providers_csv = output_dir / "providers.csv"
    with providers_csv.open("w", encoding="utf-8", newline="") as f_prv:
        w_prv = csv.writer(f_prv)
        w_prv.writerow(PROVIDER_HEADERS)
        for prov in all_providers:
            prov_rec = ProviderRecord(
                Id=prov.id,
                ORGANIZATION=prov.organization_id,
                NAME=prov.name,
                GENDER=prov.gender,
                SPECIALITY=prov.speciality,
                ADDRESS=prov.address,
                CITY=prov.city,
                STATE=prov.state,
                ZIP=prov.zip_code,
                LAT=prov.lat,
                LON=prov.lon,
                UTILIZATION=prov.utilization,
            )
            w_prv.writerow(prov_rec.to_csv_row(PROVIDER_HEADERS))
            summary.providers += 1

    payers_csv = output_dir / "payers.csv"
    with payers_csv.open("w", encoding="utf-8", newline="") as f_pay:
        w_pay = csv.writer(f_pay)
        w_pay.writerow(PAYER_HEADERS)
        for payer in payers:
            unique_cust = len(payer.customers)
            payer_rec = PayerRecord(
                Id=payer.id,
                NAME=payer.name,
                CITY=payer.city,
                STATE_HEADQUARTERED=payer.state_headquartered,
                ZIP=payer.zip_code,
                PHONE=payer.phone,
                AMOUNT_COVERED=round(payer.amount_covered, 2),
                AMOUNT_UNCOVERED=round(payer.amount_uncovered, 2),
                REVENUE=round(payer.revenue, 2),
                COVERED_ENCOUNTERS=payer.covered_encounters,
                UNCOVERED_ENCOUNTERS=payer.uncovered_encounters,
                COVERED_MEDICATIONS=payer.covered_medications,
                UNCOVERED_MEDICATIONS=payer.uncovered_medications,
                COVERED_PROCEDURES=payer.covered_procedures,
                UNCOVERED_PROCEDURES=payer.uncovered_procedures,
                UNIQUE_CUSTOMERS=unique_cust,
                QOLS_AVG=round(rng.uniform(0.76, 0.94), 2),
                MEMBER_MONTHS=unique_cust * 12,
            )
            w_pay.writerow(payer_rec.to_csv_row(PAYER_HEADERS))
            summary.payers += 1

    return summary


def build_arg_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser for ``generator.synth_generator``."""
    parser = argparse.ArgumentParser(
        description="Generate deterministic Synthea-compatible longitudinal EHR dataset"
    )
    parser.add_argument(
        "--patients",
        type=int,
        default=None,
        help="Explicit number of patients to generate (overrides --tier)",
    )
    parser.add_argument(
        "--tier",
        choices=("small", "medium", "large"),
        default="small",
        help="Cohort scale preset: small (1k), medium (10k), large (100k)",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="data/output/small",
        help="Destination directory for CSV and optional FHIR R4 output",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Deterministic RNG seed for reproducible output",
    )
    parser.add_argument(
        "--export-fhir",
        action="store_true",
        help="Export HL7 FHIR R4 Patient history Bundle JSON files into <output>/fhir/",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Entry point for running ``python -m generator.synth_generator``."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    cohort_size = resolve_patient_count(patients=args.patients, tier=args.tier)
    out_dir = Path(args.output)
    print(f"Generating {cohort_size} patients (seed={args.seed}) into {out_dir}...")
    summary = generate_dataset(
        num_patients=cohort_size,
        output_dir=out_dir,
        seed=args.seed,
        export_fhir=bool(args.export_fhir),
    )
    print(
        f"Generation complete: {summary.patients} patients, {summary.encounters} encounters, "
        f"{summary.observations} observations, {summary.claims} claims"
        + (f", {summary.fhir_bundles} FHIR bundles" if args.export_fhir else "")
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
