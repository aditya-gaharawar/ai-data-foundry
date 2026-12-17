import json
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


@pytest.fixture
def physics(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    import physics_dataset

    return physics_dataset


def test_cpu_physics_pack_is_repeatable_and_labels_all_modalities(tmp_path, physics):
    first = tmp_path / "pack-a"
    second = tmp_path / "pack-b"
    engines = ["reach", "sort", "vortex"]
    a = physics.build(first, 42, 3, engines)
    b = physics.build(second, 42, 3, engines)
    assert a == b
    assert a["origin"] == "simulation"
    assert a["hardware_validated"] is False
    assert {r["seed"] for r in a["episode_groups"]} == {42, 43, 44}
    assert physics.verify_pack(first)["verified_files"] == 3
    (first / "vortex.jsonl").write_text("{}\n")
    with pytest.raises(ValueError, match="inventory"):
        physics.verify_pack(first)


def test_sensor_capture_separate_with_calibration_and_strict_time(tmp_path, physics):
    raw = tmp_path / "raw.jsonl"
    cal = tmp_path / "calibration.json"
    cal.write_text('{"fixture":true}')
    provenance = {
        "session_id": "s1",
        "device_id": "rig1",
        "operator_ref": "fixture",
        "rights_ref": "test",
        "frame": "sensor",
        "channels": {"force": "N"},
        "calibration_sha256": physics.sha(cal),
    }
    records = [
        {"timestamp_ns": 1, "values": {"force": 1.0}},
        {"timestamp_ns": 2, "values": {"force": 2.0}},
    ]
    raw.write_text("".join(json.dumps(row) + "\n" for row in records))
    out = tmp_path / "sensor"
    doc = physics.import_capture(out, raw, cal, provenance)
    assert doc["origin"] == "operator_declared_physical_capture"
    assert doc["observations"] == 2 and not doc["hardware_validated"]
    assert physics.verify_pack(out)["verified_files"] == 2
    records[1]["timestamp_ns"] = 1
    raw.write_text("".join(json.dumps(row) + "\n" for row in records))
    with pytest.raises(ValueError, match="nonmonotonic"):
        physics.import_capture(tmp_path / "invalid-time", raw, cal, provenance)
    assert not (tmp_path / "invalid-time").exists()
    with pytest.raises(ValueError, match="calibration digest"):
        physics.import_capture(
            tmp_path / "invalid-cal", raw, cal, {**provenance, "calibration_sha256": "0" * 64}
        )
