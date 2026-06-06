"""
Pydantic v2 schemas defining standard clinical data contracts for Synthea EHR models.
"""
from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, Field

class PatientRecord(BaseModel):
    id: str = Field(description="Unique patient UUID")
    birthdate: date
    deathdate: Optional[date] = None
    ssn: str
    drivers_license: Optional[str] = None
    passport: Optional[str] = None
    prefix: Optional[str] = None
    first_name: str
    last_name: str
    marital_status: str
    race: str
    ethnicity: str
    gender: str
    birthplace: str
    address: str
    city: str
    state: str
    county: Optional[str] = None
    zip_code: Optional[str] = None
    healthcare_expenses: float = 0.0
    healthcare_coverage: float = 0.0

class EncounterRecord(BaseModel):
    id: str
    start_time: datetime
    stop_time: Optional[datetime] = None
    patient_id: str
    organization_id: str
    provider_id: str
    payer_id: str
    encounter_class: str
    code: str
    description: str
    base_encounter_cost: float
    total_claim_cost: float
    payer_coverage: float
    reason_code: Optional[str] = None
    reason_description: Optional[str] = None

class ConditionRecord(BaseModel):
    start_date: date
    stop_date: Optional[date] = None
    patient_id: str
    encounter_id: str
    code: str
    description: str

class MedicationRecord(BaseModel):
    start_time: datetime
    stop_time: Optional[datetime] = None
    patient_id: str
    payer_id: str
    encounter_id: str
    code: str
    description: str
    base_cost: float
    payer_coverage: float
    dispenses: int
    total_cost: float
    reason_code: Optional[str] = None
    reason_description: Optional[str] = None

class ObservationRecord(BaseModel):
    date_time: datetime
    patient_id: str
    encounter_id: str
    code: str
    description: str
    value: str
    units: Optional[str] = None
    observation_type: str

class ClaimRecord(BaseModel):
    id: str
    patient_id: str
    provider_id: str
    primary_patient_insurance_id: str
    secondary_patient_insurance_id: Optional[str] = None
    department_id: int
    patient_department_id: int
    diagnosis_1: str
    diagnosis_2: Optional[str] = None
    diagnosis_3: Optional[str] = None
    diagnosis_4: Optional[str] = None
    current_status: str
    outstanding_balance: float
    last_billed_date: datetime
