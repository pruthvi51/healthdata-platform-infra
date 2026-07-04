import pytest
from pathlib import Path
from generator.synth_generator import generate_dataset

def test_synthetic_data_generation(tmp_path: Path):
    output_dir = tmp_path / "data"
    generate_dataset(num_patients=25, output_dir=output_dir, seed=123)

    assert (output_dir / "patients.csv").exists()
    assert (output_dir / "encounters.csv").exists()
    assert (output_dir / "conditions.csv").exists()
    assert (output_dir / "medications.csv").exists()
    assert (output_dir / "observations.csv").exists()
    assert (output_dir / "claims.csv").exists()

    with open(output_dir / "patients.csv") as f:
        lines = f.readlines()
        assert len(lines) == 26  # Header + 25 records
