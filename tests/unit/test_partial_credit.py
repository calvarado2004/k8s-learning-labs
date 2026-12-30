"""Weighted validators must grant real partial credit without passing."""
from __future__ import annotations

from app.validators import Checks


def test_weighted_partial_credit_is_proportional():
    c = Checks()
    c.add(True, "first requirement", weight=2)
    c.add(False, "second requirement", weight=3)
    result = c.result()
    assert result["passed"] is False
    assert result["pointsEarned"] == 0.4
    assert result["maxPoints"] == 1


def test_full_weight_earns_full_point_only_when_every_check_passes():
    c = Checks()
    c.add(True, "first", weight=2)
    c.add(True, "second", weight=3)
    result = c.result()
    assert result["passed"] is True
    assert result["pointsEarned"] == 1
