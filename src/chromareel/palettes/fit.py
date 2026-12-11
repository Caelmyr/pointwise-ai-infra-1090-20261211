"""Search monotone four-code palettes under sheet inspection constraints."""

from fractions import Fraction
from itertools import combinations, combinations_with_replacement

LEVELS = 4
MAX_DOMAIN = 32


def scope_indices(values, samples):
    lookup = {value: index for index, value in enumerate(values)}
    return {group: tuple(lookup[value] for value in points) for group, points in samples.items()}


def admissible(codes, points):
    return len({codes[index] for index in points}) == len(points)


def anchored_tables(size):
    for middle in combinations_with_replacement(range(LEVELS), size - 2):
        yield (0, *middle, LEVELS - 1)


def per_intensity_cost(rows):
    return [tuple(area * (Fraction(code, LEVELS - 1) - rank) ** 2 for code in range(LEVELS))
            for _value, area, rank in rows]


def choose(rows, samples):
    values = [row[0] for row in rows]
    if len(values) > MAX_DOMAIN:
        return {'status': 'domain-too-large', 'tested': 0, 'admissible': 0, 'table': [], 'loss': None}
    if not any(row[1] for row in rows):
        return {'status': 'no-exposure', 'tested': 0, 'admissible': 0, 'table': [], 'loss': None}
    requested = scope_indices(values, samples)
    cost = per_intensity_cost(rows)
    best = None
    tested = accepted = 0
    for codes in anchored_tables(len(values)):
        tested += 1
        if not all(admissible(codes, points) for points in requested.values()):
            continue
        accepted += 1
        loss = sum(cost[index][code] for index, code in enumerate(codes))
        candidate = (loss, codes)
        if best is None or candidate < best:
            best = candidate
    if best is None:
        return {'status': 'infeasible', 'tested': tested, 'admissible': 0, 'table': [], 'loss': None}
    loss, codes = best
    return {'status': 'ready', 'tested': tested, 'admissible': accepted,
            'table': [[value, code] for value, code in zip(values, codes, strict=True)], 'loss': str(loss)}


def adopt(rows, samples, candidates):
    """Choose the adoption set without operator selection.

    Prefer the largest set of requested groups that one shared table can
    serve, then the smallest weight-squared error, then the lowest code
    sequence.  Groups that cannot be distinguished even alone are never
    adopted.  Input order has no effect: candidates are sorted first.
    """
    names = sorted(candidates)
    if not any(area for _value, area, _rank in rows):
        return {'status': 'no-exposure', 'tested': 0, 'admissible': 0, 'table': [],
                'loss': None, 'selected': []}
    usable = [name for name in names if len(set(samples[name])) == len(samples[name])]
    for size in range(len(usable), 0, -1):
        best = None
        for subset in combinations(usable, size):
            values = [value for name in subset for value in samples[name]]
            if len(set(values)) > LEVELS:
                continue
            trial = choose(rows, {name: samples[name] for name in subset})
            if trial['status'] != 'ready':
                continue
            key = (Fraction(trial['loss']), tuple(code for _value, code in trial['table']))
            if best is None or key < best[0]:
                best = (key, subset, trial)
        if best is not None:
            _key, subset, trial = best
            return {**trial, 'selected': sorted(subset)}
    return {'status': 'infeasible', 'tested': 0, 'admissible': 0, 'table': [],
            'loss': None, 'selected': []}


def diagnose(samples, table, selected):
    """Explain every requested group that was not part of the adoption set."""
    chosen = set(selected)
    codes = dict(table)
    entries = []
    for name in sorted(samples):
        if name in chosen:
            continue
        values = samples[name]
        if len(set(values)) != len(values):
            reason = 'indistinguishable-intensities'
        elif any(value not in codes for value in values):
            reason = 'outside-issued-table'
        elif len({codes[value] for value in values}) != len(values):
            reason = 'shares-code-with-another-point'
        else:
            reason = 'not-adopted'
        entries.append({'group': name, 'reason': reason, 'intensities': values,
                        'codes': [codes.get(value) for value in values]})
    return entries


def group_codes(samples, table):
    by_value = dict(table)
    result = []
    for group, values in sorted(samples.items()):
        codes = [by_value[value] for value in values] if table else None
        result.append({'group': group, 'intensities': values, 'codes': codes,
                       'distinct': len(set(codes)) if codes is not None else None})
    return result


def table_difference(left, right):
    left_codes = dict(left)
    right_codes = dict(right)
    return [{'intensity': value, 'left': left_codes.get(value), 'right': right_codes.get(value)}
            for value in sorted(left_codes.keys() | right_codes.keys())
            if left_codes.get(value) != right_codes.get(value)]


def occupied_ranges(table, weights):
    slots = [[] for _code in range(LEVELS)]
    for intensity, code in table:
        slots[code].append(intensity)
    result = []
    for code, values in enumerate(slots):
        result.append({'code': code, 'first': values[0] if values else None, 'last': values[-1] if values else None,
                       'calibration_area': sum(weights.get(value, 0) for value in values),
                       'intensities': len(values)})
    return result


def regression_checks(card, samples):
    table = dict(card['table'])
    results = []
    for name, values in sorted(samples.items()):
        missing = sorted(set(values) - table.keys())
        codes = [table.get(value) for value in values]
        selected = name in card['selected']
        distinguishable = not missing and len(codes) == len(set(codes))
        results.append({'group': name, 'issued': selected, 'covered': not missing, 'missing': missing,
                        'codes': codes, 'distinguishable': distinguishable})
    return results
