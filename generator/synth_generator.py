"""
High-performance synthetic EHR generator producing standard Synthea-compatible CSV tables.
"""
import csv
import uuid
import random
import argparse
from datetime import datetime, date, timedelta
from pathlib import Path
from faker import Faker

fake = Faker()

ENCOUNTER_CLASSES = ["ambulatory", "emergency", "inpatient", "wellness", "urgentcare"]
COMMON_CONDITIONS = [
    ("44054006", "Type 2 diabetes mellitus"),
    ("38341003", "Hypertension"),
    ("195967001", "Asthma"),
    ("22298006", "Myocardial infarction"),
    ("230690007", "Stroke"),
    ("10509002", "Acute bronchitis"),
]
OBSERVATIONS_POOL = [
    ("8480-6", "Systolic Blood Pressure", "mmHg", "numeric"),
    ("8462-4", "Diastolic Blood Pressure", "mmHg", "numeric"),
    ("4548-4", "Hemoglobin A1c", "%", "numeric"),
    ("2085-9", "HDL Cholesterol", "mg/dL", "numeric"),
    ("2089-1", "LDL Cholesterol", "mg/dL", "numeric"),
    ("29463-7", "Body Weight", "kg", "numeric"),
]
MEDICATIONS_POOL = [
    ("860975", "Metformin 500 MG Oral Tablet", 15.00),
    ("197361", "Amlodipine 5 MG Oral Tablet", 12.50),
    ("311671", "Lisinopril 10 MG Oral Tablet", 10.00),
    ("197591", "Atorvastatin 20 MG Oral Tablet", 22.00),
    ("896006", "Fluticasone propionate 0.05 MG", 35.00),
]

def generate_dataset(num_patients: int, output_dir: Path, seed: int = 42):
    random.seed(seed)
    Faker.seed(seed)
    output_dir.mkdir(parents=True, exist_ok=True)

    patients_csv = output_dir / "patients.csv"
    encounters_csv = output_dir / "encounters.csv"
    conditions_csv = output_dir / "conditions.csv"
    medications_csv = output_dir / "medications.csv"
    observations_csv = output_dir / "observations.csv"
    claims_csv = output_dir / "claims.csv"

    print(f"Generating {num_patients} patients into {output_dir}...")

    # Write Patients
    patients = []
    with open(patients_csv, "w", newline="") as f_pat:
        writer = csv.writer(f_pat)
        writer.writerow([
            "Id", "BIRTHDATE", "DEATHDATE", "SSN", "DRIVERS", "PASSPORT", "PREFIX",
            "FIRST", "LAST", "MARITAL", "RACE", "ETHNICITY", "GENDER", "BIRTHPLACE",
            "ADDRESS", "CITY", "STATE", "COUNTY", "ZIP", "HEALTHCARE_EXPENSES", "HEALTHCARE_COVERAGE"
        ])
        for _ in range(num_patients):
            pid = str(uuid.uuid4())
            gender = random.choice(["M", "F"])
            first_name = fake.first_name_male() if gender == "M" else fake.first_name_female()
            last_name = fake.last_name()
            birth_dt = fake.date_of_birth(minimum_age=5, maximum_age=85)
            death_dt = fake.date_between(start_date=birth_dt, end_date="today") if random.random() < 0.08 else ""
            patients.append((pid, birth_dt, death_dt))
            writer.writerow([
                pid, birth_dt.isoformat(), death_dt.isoformat() if death_dt else "",
                fake.ssn(), fake.bothify(text="D#######"), fake.bothify(text="P#######"),
                "Mr." if gender == "M" else "Ms.", first_name, last_name,
                random.choice(["M", "S", "D"]), random.choice(["white", "black", "asian", "other"]),
                random.choice(["hispanic", "nonhispanic"]), gender, fake.city(),
                fake.street_address(), fake.city(), "Washington", "King", fake.zipcode(),
                round(random.uniform(500, 45000), 2), round(random.uniform(300, 38000), 2)
            ])

    # Write Encounters, Conditions, Observations, Medications, Claims
    with open(encounters_csv, "w", newline="") as f_enc, \
         open(conditions_csv, "w", newline="") as f_con, \
         open(medications_csv, "w", newline="") as f_med, \
         open(observations_csv, "w", newline="") as f_obs, \
         open(claims_csv, "w", newline="") as f_clm:

        w_enc = csv.writer(f_enc)
        w_con = csv.writer(f_con)
        w_med = csv.writer(f_med)
        w_obs = csv.writer(f_obs)
        w_clm = csv.writer(f_clm)

        w_enc.writerow(["Id", "START", "STOP", "PATIENT", "ORGANIZATION", "PROVIDER", "PAYER", "ENCOUNTERCLASS", "CODE", "DESCRIPTION", "BASE_ENCOUNTER_COST", "TOTAL_CLAIM_COST", "PAYER_COVERAGE", "REASONCODE", "REASONDESCRIPTION"])
        w_con.writerow(["START", "STOP", "PATIENT", "ENCOUNTER", "CODE", "DESCRIPTION"])
        w_med.writerow(["START", "STOP", "PATIENT", "PAYER", "ENCOUNTER", "CODE", "DESCRIPTION", "BASE_COST", "PAYER_COVERAGE", "DISPENSES", "TOTALCOST", "REASONCODE", "REASONDESCRIPTION"])
        w_obs.writerow(["DATE", "PATIENT", "ENCOUNTER", "CODE", "DESCRIPTION", "VALUE", "UNITS", "TYPE"])
        w_clm.writerow(["Id", "PATIENTID", "PROVIDERID", "PRIMARYPATIENTINSURANCEID", "SECONDARYPATIENTINSURANCEID", "DEPARTMENTID", "PATIENTDEPARTMENTID", "DIAGNOSIS1", "DIAGNOSIS2", "DIAGNOSIS3", "DIAGNOSIS4", "CURRENTSTATUS", "OUTSTANDINGBALANCE", "LASTBILLEDDATE"])

        for pid, b_dt, d_dt in patients:
            end_limit = d_dt if d_dt else date.today()
            num_enc = random.randint(2, 10)
            for _ in range(num_enc):
                enc_id = str(uuid.uuid4())
                start_d = fake.date_between(start_date=b_dt, end_date=end_limit)
                start_dt = datetime.combine(start_d, datetime.min.time()) + timedelta(hours=random.randint(8, 17))
                duration_hours = random.randint(1, 72) if random.random() < 0.2 else random.randint(1, 3)
                stop_dt = start_dt + timedelta(hours=duration_hours)
                enc_class = random.choice(ENCOUNTER_CLASSES)
                base_cost = 150.0 if enc_class == "ambulatory" else (1200.0 if enc_class == "emergency" else 4500.0)
                tot_cost = base_cost + random.uniform(20.0, 500.0)
                payer_cov = round(tot_cost * random.uniform(0.65, 0.95), 2)

                w_enc.writerow([
                    enc_id, start_dt.isoformat(), stop_dt.isoformat(), pid,
                    str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4()),
                    enc_class, "185349003", f"Encounter for {enc_class}",
                    round(base_cost, 2), round(tot_cost, 2), payer_cov, "", ""
                ])

                # Condition
                if random.random() < 0.45:
                    cond_code, cond_desc = random.choice(COMMON_CONDITIONS)
                    w_con.writerow([start_d.isoformat(), "", pid, enc_id, cond_code, cond_desc])

                # Observations
                for obs_code, obs_desc, units, otype in random.sample(OBSERVATIONS_POOL, k=random.randint(1, 4)):
                    obs_val = str(random.randint(90, 160)) if "Pressure" in obs_desc else str(round(random.uniform(5.0, 9.5), 1))
                    w_obs.writerow([start_dt.isoformat(), pid, enc_id, obs_code, obs_desc, obs_val, units, otype])

                # Medication
                if random.random() < 0.35:
                    med_code, med_desc, med_base = random.choice(MEDICATIONS_POOL)
                    dispenses = random.randint(1, 3)
                    med_tot = med_base * dispenses
                    w_med.writerow([
                        start_dt.isoformat(), stop_dt.isoformat(), pid, str(uuid.uuid4()),
                        enc_id, med_code, med_desc, med_base, round(med_tot * 0.8, 2),
                        dispenses, round(med_tot, 2), "", ""
                    ])

                # Claim
                w_clm.writerow([
                    str(uuid.uuid4()), pid, str(uuid.uuid4()), str(uuid.uuid4()), "",
                    random.randint(1, 10), random.randint(1, 10), "E11.9", "", "", "",
                    "PAID", 0.0, start_dt.isoformat()
                ])

    print("Generation complete!")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate synthetic Synthea EHR dataset")
    parser.add_argument("--patients", type=int, default=1000, help="Number of patients to generate")
    parser.add_argument("--output", type=str, default="data/output/small", help="Output directory")
    args = parser.parse_args()
    generate_dataset(args.patients, Path(args.output))
