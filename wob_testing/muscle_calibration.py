"""Read-only interval diagnostic for muscle clamp and contraction protocols.

Run: python -m wob_testing.muscle_calibration ../wob_literature
Use --saturating for temperature-adjusted clamps and --budget 120 to also
explore contraction tradeoffs. A failed local search cannot prove infeasibility.
The protocols span temperatures. This tests their existing model mappings,
not a joint likelihood or a transferable estimate of physiological rates.
"""

import argparse
from pathlib import Path

import numpy as np
import yaml
from scipy.optimize import linprog, minimize

from wob_physio import load_global_model
from wob_testing.runner import _load_paper_module


CLAMPS = ('lamboley_2014_serca_uptake',)
REPLAYS = ('spriet_1988_isometric_atp', 'burnley_2010_knee_extension_force')
PARAMETERS = tuple(f'M_legs_{pool}_{rate}' for rate in ('k_ATPase', 'k_serca', 'k_ryr')
                   for pool in ('Slow', 'Fast'))


def log_observation(key, value):
    if key.endswith('_activation_share'):
        value = value / (100 - value)
    if not np.isfinite(value) or value <= 0:
        raise ValueError(f'Invalid positive measurement: {key}={value}')
    return np.log(value)


def minimax(sensitivity, baseline, lower, upper):
    """Minimize worst distance from log-window midpoint in window half-widths."""
    half = (upper - lower) / 2
    if np.any(half <= 0):
        raise ValueError('Expected nonempty screening windows')
    center = (upper + lower) / 2 - baseline
    rows = np.vstack((sensitivity, -sensitivity))
    objective = np.r_[np.zeros(sensitivity.shape[1]), 1.0]
    result = linprog(objective, np.column_stack((rows, -np.tile(half, 2))),
                     np.r_[center, -center], bounds=(None, None), method='highs')
    if not result.success:
        raise RuntimeError(result.message)
    return result.fun, result.x[:-1]


def diagnose(root):
    model = load_global_model(reduced_activation=False)
    if model['UseMeasuredSERCA'] or model['UseReducedActivation']:
        raise ValueError('Expected explicit calcium and linear SERCA')
    assays = {name: _load_paper_module(root / 'papers' / name).run_checks
              for name in CLAMPS + REPLAYS}
    initial = np.array([model[key] for key in PARAMETERS])

    def evaluate(log_scale, studies=CLAMPS):
        for key, value in zip(PARAMETERS, initial * np.exp(log_scale)):
            model[f'init({key})'] = float(value)
        records = []
        for study in studies:
            model.resetAll()
            records.extend(assays[study](r=model))
        return records

    zero = np.zeros(len(initial))
    records = evaluate(zero)
    keys = [row['param_key'] for row in records]

    def vector(rows, field='model_value'):
        if [row['param_key'] for row in rows] != keys:
            raise ValueError('Clamp endpoints changed under perturbation')
        return np.array([log_observation(row['param_key'], row[field]) for row in rows])

    baseline = vector(records)
    lower, upper = vector(records, 'ci_min'), vector(records, 'ci_max')
    # At fixed Ca, ATP and Pi the two fluxes scale linearly with their rates.
    # Shares become flux ratios on the odds scale; reload times are reciprocals.
    slopes = np.column_stack([(vector(evaluate(step)) - baseline) / np.log(2)
                              for step in np.eye(len(initial)) * np.log(2)])
    sensitivity = np.rint(slopes)
    np.testing.assert_allclose(slopes, sensitivity, atol=1e-8, rtol=0)
    if sensitivity[:, 4:].any():
        raise ValueError('Unexpected clamp sensitivity; check protocol injection and rate laws')
    print('Clamp rank:', np.linalg.matrix_rank(sensitivity), '/', len(initial))
    for key, column in zip(PARAMETERS, sensitivity.T):
        print(key, 'sensitive endpoints:', np.count_nonzero(column))
    active = sensitivity.any(axis=1)
    for row, varies in zip(records, active):
        if not varies and not row['passed']:
            print(f"Fixed miss {row['param_key']}: {row['model_value']:.4g} outside "
                  f"[{row['ci_min']:.4g}, {row['ci_max']:.4g}]")

    fit = np.array([row['paper_id'] in CLAMPS for row in records])
    for label, mask in [('all', np.ones_like(active)), ('rate-sensitive', active),
                        ('active clamp set', fit)]:
        score, rates = minimax(sensitivity[mask, :4], baseline[mask], lower[mask], upper[mask])
        candidate = np.r_[rates, 0., 0.]
        actual = vector(evaluate(candidate))
        np.testing.assert_allclose(actual, baseline + sensitivity @ candidate, atol=1e-7, rtol=0)
        print(f'{label}: {score:.3f} half-widths (feasible <= 1)')
    print('Diagnostic multipliers, not production values:', np.exp(candidate).round(4))
    before = evaluate(zero, REPLAYS)
    after = evaluate(candidate, REPLAYS)
    print('Out-of-fit replays: baseline -> active-clamp fit (reported)')
    for old, new in zip(before, after, strict=True):
        print(f"{old['param_key']}: {old['model_value']:.4g} -> {new['model_value']:.4g} "
              f"({old['reported_value']:.4g})")

    def replay_values(offset):
        rows = evaluate(offset, REPLAYS)
        if [row['param_key'] for row in rows] != [row['param_key'] for row in before]:
            raise ValueError('Replay endpoints changed under perturbation')
        return np.log([row['model_value'] for row in rows])

    for step in (0.05, 0.025):
        release = np.column_stack([(replay_values(delta) - replay_values(-delta)) / (2 * step)
                                   for delta in np.eye(len(initial))[-2:] * step])
        singular = np.linalg.svd(release, compute_uv=False)
        print(f'Release log sensitivities at baseline (step {step}, slow/fast), '
              f'singular values {singular.round(4)}')
        for row, pair in zip(before, release):
            print(row['param_key'], pair.round(3))


def temperature_factors(temperature, pump_q10):
    """Myosin referenced to 35 C, uptake to 23 C. No second swelling correction."""
    if not np.isfinite(pump_q10) or pump_q10 <= 0:
        raise ValueError('Expected positive pump Q10')
    return np.repeat([2.6 ** ((temperature - 35) / 10),
                      pump_q10 ** ((temperature - 23) / 10), 1.0], 2)


def conflicting_rows(matrix, base, lower, upper):
    """One irreducible infeasible subset, not necessarily the only conflict."""
    keep = list(range(len(base)))
    for index in keep.copy():
        trial = [other for other in keep if other != index]
        if trial and minimax(matrix[trial], base[trial], lower[trial], upper[trial])[0] > 1 + 1e-8:
            keep = trial
    return keep if minimax(matrix[keep], base[keep], lower[keep], upper[keep])[0] > 1 + 1e-8 else []


def saturating(root, pump_q10, budget):
    """Joint screening, not a likelihood. Release bounds are numerical search limits."""
    model = load_global_model(reduced_activation=False)
    model['init(UseMeasuredSERCA)'] = 1
    model.resetAll()
    if not model['UseMeasuredSERCA'] or model['UseReducedActivation']:
        raise ValueError('Saturating SERCA requires explicit calcium')
    names = [key.replace('k_serca', 'V_SERCA_fibre_s') for key in PARAMETERS]
    studies = CLAMPS + REPLAYS
    paths = [root / 'papers' / study for study in studies]
    checks = [_load_paper_module(path).run_checks for path in paths]
    inputs = [yaml.safe_load((path / 'numbers.yaml').read_text()) for path in paths]
    temperatures = [
        *(inputs[index]['protocol'].get('temperature_c', 35) for index in range(len(CLAMPS))),
        *([35] * len(REPLAYS)),
    ]
    factors = [temperature_factors(temp, pump_q10) for temp in temperatures]
    print('Assumed temperatures (C):', dict(zip(studies, temperatures)), 'pump Q10:', pump_q10)

    def evaluate(log_rates, clamps_only=False):
        results = []
        for index, check in enumerate(checks):
            if clamps_only and index >= len(CLAMPS):
                break
            for key, value in zip(names, np.exp(log_rates) * factors[index]):
                model[f'init({key})'] = float(value)
            model.resetAll()
            for row in check(r=model):
                key = row['param_key']
                if index >= len(CLAMPS):
                    margin = inputs[index]['parameters'][key]['spread']
                    row['ci_min'] = row['reported_value'] - margin
                    row['ci_max'] = row['reported_value'] + margin
                results.append(row)
        return results

    initial = np.log([model[key] for key in names])
    rows = evaluate(initial, True)
    def vector(records, field='model_value'):
        return np.array([log_observation(row['param_key'], row[field]) for row in records])

    base = vector(rows)
    lower, upper = vector(rows, 'ci_min'), vector(rows, 'ci_max')
    slopes = np.column_stack([(vector(evaluate(initial + step, True)) - base) / np.log(2)
                              for step in np.eye(6) * np.log(2)])
    matrix = np.rint(slopes)
    np.testing.assert_allclose(slopes, matrix, atol=1e-8, rtol=0)
    if matrix[:, 4:].any():
        raise ValueError('Unexpected saturating clamp sensitivities')
    floor, change = minimax(matrix[:, :4], base, lower, upper)
    seed = initial + np.r_[change, 0., 0.]
    fitted_clamps = evaluate(seed, True)
    np.testing.assert_allclose(vector(fitted_clamps), base + matrix[:, :4] @ change,
                               atol=1e-7, rtol=0)
    print(f'Clamp-only optimum: {floor:.3f} (feasible <= 1)')
    print('Clamp-only diagnostic rates, not production values:',
          dict(zip(names, np.exp(seed).round(5).tolist())))
    for row in fitted_clamps:
        print(f"{row['param_key']}: {row['model_value']:.4g} "
              f"[{row['ci_min']:.4g}, {row['ci_max']:.4g}] "
              f"{'PASS' if row['passed'] else 'FAIL'}")
    for index in conflicting_rows(matrix[:, :4], base, lower, upper):
        print('Conflict:', rows[index]['param_key'])
    temps = dict(zip(CLAMPS, temperatures))
    q_slope = np.array([(temps[row['paper_id']] - 23) / 10 for row in rows]) * matrix[:, 2:4].sum(axis=1)
    flexible = np.column_stack((matrix[:, :4], q_slope))
    if np.any(q_slope):
        free_floor, free_fit = minimax(flexible, base, lower, upper)
        print(f'Free pump Q10: {pump_q10 * np.exp(free_fit[-1]):.4g}; clamp optimum {free_floor:.3f}')
        if free_floor <= 1:
            maximum = linprog([0, 0, 0, 0, -1], np.vstack((flexible, -flexible)),
                              np.r_[upper - base, base - lower], bounds=(None, None), method='highs')
            if not maximum.success:
                raise RuntimeError(maximum.message)
            print(f'Maximum feasible pump Q10: {pump_q10 * np.exp(maximum.x[-1]):.4g}')
    else:
        print('Pump Q10 is not identifiable from the active clamp temperatures.')
    baseline_all = evaluate(initial)
    clamp_fit_all = evaluate(seed)
    print('Out-of-fit replays: baseline -> active-clamp fit (reported)')
    for old, fitted in zip(baseline_all, clamp_fit_all, strict=True):
        if old['paper_id'] in REPLAYS:
            print(f"{old['param_key']}: {old['model_value']:.4g} -> "
                  f"{fitted['model_value']:.4g} ({old['reported_value']:.4g})")
    if budget == 0:
        return
    # Seed release at approximate pump balance with a resting SR store.
    for index, pool in enumerate(('Slow', 'Fast')):
        prefix = f'M_legs_{pool}_'
        seed[index + 4] = np.log(60 * np.exp(seed[index + 2]) * factors[-1][index + 2]
                                 / model[prefix + 'water_fraction'] / model[prefix + 'Ca_SR'])
    reference = evaluate(seed)
    lo, hi = vector(reference, 'ci_min'), vector(reference, 'ci_max')
    def errors(records):
        return (2 * vector(records) - lo - hi) / (hi - lo)

    def objective(offset):
        return np.max(np.abs(errors(evaluate(seed + offset))))

    limit = np.log([4., 4., 4., 4., 100., 100.])
    print('Search bounds:', np.exp(seed - limit), np.exp(seed + limit))
    best = minimize(objective, np.zeros(6), method='COBYLA', bounds=list(zip(-limit, limit)),
                    options={'maxiter': budget, 'rhobeg': 0.25, 'tol': 1e-4})
    fitted = evaluate(seed + best.x)
    residuals = errors(fitted)
    print(f'Joint search: {best.nfev} evaluations; {best.message}')
    print('Rates:', dict(zip(names, np.exp(seed + best.x).round(5).tolist())))
    print(f'Worst half-widths: {np.max(np.abs(errors(reference))):.3f} -> {max(abs(residuals)):.3f}')
    for row, error in zip(fitted, residuals):
        print(f"{row['param_key']}: {row['model_value']:.4g} "
              f"[{row['ci_min']:.4g}, {row['ci_max']:.4g}] {error:+.2f}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('literature', type=Path)
    parser.add_argument('--saturating', action='store_true')
    parser.add_argument('--pump-q10', type=float, default=3.0)
    parser.add_argument('--budget', type=int, default=0, help='Dynamic evaluations; 0 stops after clamps')
    args = parser.parse_args()
    if args.saturating:
        saturating(args.literature.resolve(), args.pump_q10, args.budget)
    else:
        diagnose(args.literature.resolve())