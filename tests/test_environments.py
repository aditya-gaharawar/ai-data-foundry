import math

import pytest
from foundry.environments import reach, vortex


def test_arm_convergence_and_limits():
    for seed in range(32):
        episode = reach(seed)
        assert episode == reach(seed)
        assert math.dist(episode["steps"][-1]["tip"], episode["goal"]) < 0.001
        assert all(abs(t) <= 10 for row in episode["steps"] for t in row["torque"])


def test_periodic_flow_mass_and_decay():
    data = vortex(19)
    assert data == vortex(19)
    frames = data["frames"]
    for frame in frames:
        assert frame["density_sum"] == pytest.approx(576, abs=1e-9)
        assert len(frame["velocity"]) == 576
        for axis in zip(*frame["velocity"], strict=True):
            assert sum(axis) == pytest.approx(0, abs=1e-9)
        expected = math.exp(-4 * data["viscosity"] * (2 * math.pi / 24) ** 2 * frame["step"])
        assert frame["kinetic_energy"] / frames[0]["kinetic_energy"] == pytest.approx(expected, rel=0.025)


def test_distributed_shards_reproduce_serial_run(tmp_path):
    import json
    from concurrent.futures import ProcessPoolExecutor

    from foundry.environments import generate_shard

    serial = tmp_path / "serial"
    generate_shard("reach", serial, 75, 11, 1, 0)
    outputs = [tmp_path / f"shard-{i}" for i in range(3)]
    with ProcessPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(generate_shard, "reach", path, 75, 11, 3, i) for i, path in enumerate(outputs)]
        assert [job.result() for job in jobs] == [4, 4, 3]
    combined = [line for path in outputs for line in path.read_text().splitlines()]
    assert sorted(combined, key=lambda line: json.loads(line)["seed"]) == serial.read_text().splitlines()
    with pytest.raises(FileExistsError):
        generate_shard("reach", serial, 75, 3, 1, 0)
    with pytest.raises(ValueError):
        generate_shard("reach", serial, 75, 3, 1, 1)
