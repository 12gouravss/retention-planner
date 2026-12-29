import numpy as np
import pytest

import check_test
from retention.safe_test import first_stop, one_look_width, running_effect, safe_width, verdict

LOOKS = np.arange(499, 10_000, 500)


def test_checking_often_is_only_safe_with_the_safe_interval():
    rng = np.random.default_rng(3)
    normal = safe = 0
    for _ in range(300):
        mean, spread, n = running_effect(rng.integers(0, 2, 10_000), rng.random(10_000) < 0.15)     # no effect at all
        normal += first_stop(mean, one_look_width(spread, n), LOOKS) is not None
        safe += first_stop(mean, safe_width(spread, n), LOOKS) is not None
    assert normal / 300 > 0.15
    assert safe / 300 <= 0.05


@pytest.mark.parametrize("effect, answer", [(0.10, "stop: it works"), (-0.10, "stop: it does harm"), (0.0, "keep going")])
def test_verdict(effect, answer):
    rng = np.random.default_rng(4)
    t = rng.integers(0, 2, 8000)
    v = verdict(t, (rng.random(8000) < 0.5 + effect * t).astype(int))
    assert v["answer"] == answer and v["low"] <= effect <= v["high"]


def test_a_very_small_test_never_stops():
    t = np.tile([0, 1], 50)
    assert verdict(t, t)["answer"] == "keep going"


def test_uneven_groups_are_supported():
    rng = np.random.default_rng(5)
    t = (rng.random(20_000) < 0.2).astype(int)
    assert verdict(t, (rng.random(20_000) < 0.3 + 0.08 * t).astype(int), share=0.2)["effect"] == pytest.approx(0.08, abs=0.03)


def test_example_finds_the_built_in_success_rate(capsys):
    check_test.main("--example")
    assert "stop: it works" in capsys.readouterr().out
