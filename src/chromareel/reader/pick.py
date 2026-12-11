"""Independent physical observations and receipts for released inspection groups."""

from ..viewer import inspect_groups
from ..wire import Invalid, digest


def observe(panel, group):
    if group not in panel['groups']:
        raise Invalid(f'unknown inspection group {group}')
    points = panel['groups'][group]
    codes = inspect_groups(panel, points)
    repeats = repeat_codes(codes)
    selected = group in panel['selected']
    state = 'available'
    if not selected:
        state = 'held'
    elif repeats:
        state = 'indistinguishable'
    return {'panel': panel['panel'], 'group': group, 'points': points, 'codes': codes,
            'repeat_codes': repeats, 'selected': selected, 'state': state, 'film_stamp': panel['film_stamp']}


def repeat_codes(codes):
    seen = set()
    repeated = set()
    for code in codes:
        if code in seen:
            repeated.add(code)
        seen.add(code)
    return sorted(repeated)


def receipt(panel, key, group):
    observation = observe(panel, group)
    if observation['state'] != 'available':
        raise Invalid(f'group {group} cannot be collected: {observation["state"]}')
    record = {field: observation[field] for field in ('panel', 'group', 'points', 'codes', 'film_stamp')}
    record.update({'pickup': key, 'map': panel['map'], 'panel_stamp': panel['stamp']})
    record['stamp'] = digest(record)
    return record


def match_panel(record, panel):
    if record['panel_stamp'] != panel['stamp'] or record['film_stamp'] != panel['film_stamp']:
        return {'compatible': False, 'differences': []}
    expected = observe(panel, record['group'])
    if expected['points'] != record['points']:
        return {'compatible': False, 'differences': []}
    differences = coordinate_changes(record['points'], record['codes'], expected['codes'])
    return {'compatible': True, 'differences': differences, 'state': expected['state']}


def coordinate_changes(points, left, right):
    return [{'point': point, 'left': a, 'right': b}
            for point, a, b in zip(points, left, right, strict=True) if a != b]


def compare_receipts(left, right):
    if left['group'] != right['group'] or left['points'] != right['points']:
        raise Invalid('receipt comparison requires the same group and point order')
    return {'same_film': left['film_stamp'] == right['film_stamp'],
            'differences': coordinate_changes(left['points'], left['codes'], right['codes'])}


def group_overview(panel):
    scopes = {}
    for group in sorted(panel['groups']):
        observation = observe(panel, group)
        scopes[group] = {'state': observation['state'], 'codes': observation['codes'],
                         'points': len(observation['points'])}
    return scopes


def uptake(panel, records):
    by_group = {}
    for record in records:
        if record['panel_stamp'] == panel['stamp'] and record['film_stamp'] == panel['film_stamp']:
            by_group.setdefault(record['group'], []).append(record['pickup'])
    return [{'group': group, 'state': details['state'], 'receipts': sorted(by_group.get(group, []))}
            for group, details in group_overview(panel).items()]


def code_ledger(records):
    distinct_receipts = set()
    group_codes = {}
    for record in records:
        if record['stamp'] in distinct_receipts:
            continue
        distinct_receipts.add(record['stamp'])
        counters = group_codes.setdefault(record['group'], [0, 0, 0, 0])
        for code in record['codes']:
            counters[code] += 1
    return {'receipts': len(distinct_receipts), 'groups': [
        {'group': group, 'code_counts': counts} for group, counts in sorted(group_codes.items())]}


def observations_at(panel, point):
    row, column = point
    return [{'group': name, 'position_in_group': points.index(point), 'selected': name in panel['selected'],
             'code': panel['rows'][row][column]}
            for name, points in sorted(panel['groups'].items()) if point in points]
