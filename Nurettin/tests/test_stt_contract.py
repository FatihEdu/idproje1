import json
from main import run_demo


def test_ahmet_metadata_contract(tmp_path):
    job_path = run_demo(1, tmp_path)
    job = json.loads(job_path.read_text(encoding="utf-8"))
    metadata = job["metadata"]

    assert job["schema_version"] == 1
    assert metadata["rds_ps"] == metadata["station"]
    assert metadata["frekans"] == "103.000 kHz"
    assert metadata["timestamp"] == job["created_at"]
    assert job["audio"]["sample_rate"] == 44100
    assert job["audio"]["channels"] == 2
