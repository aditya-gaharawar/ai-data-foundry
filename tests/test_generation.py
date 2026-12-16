import pytest
from foundry.verification import Task, assess


def test_verified_repair():
    task = Task("multiplication", 12, 5)
    with pytest.raises(ValueError):
        assess(task, "61", retries=0)
    answer, proof = assess(task, "61")
    assert answer == "60" and proof["original"] == "61" and proof["repairs"] == 1
    for value in ["060", "60.0", "٦٠", "1+59", "", "9" * 5000]:
        assert not task.accepts(value)


def test_verification_identity():
    assert Task("addition", 2, 4).identity() == Task("addition", 4, 2).identity()
    assert Task("inventory", 5, 3).identity() != Task("inventory", 3, 5).identity()
