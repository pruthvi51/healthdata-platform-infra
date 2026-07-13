# Synthetic Clinical EHR Generator

The generator produces high-fidelity patient records with realistic longitudinal histories:
- Demographics & Social Determinants of Health (SDOH)
- Encounters (Ambulatory, Emergency, Inpatient)
- Diagnoses and Conditions (SNOMED CT / ICD-10)
- Medications (RxNorm)
- Observations and Vitals (LOINC)
- Financial Claims and Payer Coverage

```bash
python3 -m generator.synth_generator --patients 1000 --output data/output/small
```
