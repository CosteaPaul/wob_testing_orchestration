import numpy as np
import pytest

from wob_testing.muscle_calibration import conflicting_rows, log_observation, minimax, temperature_factors


def test_temperature_references_and_release():
    np.testing.assert_allclose(temperature_factors(35, 3), [1, 1, 3**1.2, 3**1.2, 1, 1])
    np.testing.assert_allclose(temperature_factors(23, 3)[2:], 1)
    np.testing.assert_allclose(temperature_factors(20, 3)[:2], 2.6**-1.5)
    with pytest.raises(ValueError):
        temperature_factors(35, 0)


def test_conflict_excludes_uninformative_endpoint():
    matrix = np.array([[1.], [1.], [0.]])
    centers = np.array([0., 4., 0.])
    assert conflicting_rows(matrix, np.zeros(3), centers - 1, centers + 1) == [0, 1]
    assert not conflicting_rows(matrix, centers, centers - 1, centers + 1)


def test_clamp_shares_are_log_flux_ratios():
    assert log_observation('Slow_activation_share', 75) == pytest.approx(np.log(3))
    assert log_observation('Slow_reload_s', 75) == pytest.approx(np.log(75))


@pytest.mark.parametrize('offset, expected', [(0, 0), (2, 1), (4, 2)])
def test_opposing_rate_constraints(offset, expected):
    centers = np.array([0., -offset])
    score, rates = minimax(np.array([[1.], [-1.]]), np.zeros(2), centers - 1, centers + 1)
    assert score == pytest.approx(expected)
    assert rates[0] == pytest.approx(offset / 2)


def test_constant_miss_cannot_be_tuned_away():
    score, _ = minimax(np.zeros((1, 1)), np.array([4.]), np.array([-1.]), np.array([1.]))
    assert score == pytest.approx(4)