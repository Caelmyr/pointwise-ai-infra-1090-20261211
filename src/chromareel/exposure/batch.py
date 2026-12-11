"""Tile payload normalization and acquisition state summaries."""

from collections import Counter

from ..sheets import MAX_INTENSITY
from ..wire import Invalid, array, digest, fields, identifier, integer, names

MAX_SAMPLES = 8192
MAX_AREA = 1_000_000_000


def specification(body, sheet):
    fields(body, ('run', 'sheet', 'tiles'))
    return {'run': identifier(body['run'], 'run'), 'sheet': sheet['sheet'], 'sheet_stamp': sheet['stamp'],
            'tiles': names(body['tiles'], 'tiles')}


def tile_key(run, tile):
    return run + '~' + tile


def sample(value):
    fields(value, ('intensity', 'area'), ('valid',))
    strength = integer(value['intensity'], 'intensity', 0, MAX_INTENSITY)
    area = integer(value['area'], 'area', 0, MAX_AREA)
    valid = value.get('valid', True)
    if type(valid) is not bool:
        raise Invalid('valid must be boolean')
    return strength, area, valid


def qualifies(row):
    return row[2] and row[1] > 0


def build_tile(run, sheet, key, source):
    if key not in run['tiles']:
        raise Invalid(f'tile {key} was not declared')
    rows = sorted(sample(value) for value in array(source, 'samples', 0, MAX_SAMPLES))
    black, white = sheet['anchors']
    if any(qualifies(row) and not black <= row[0] <= white for row in rows):
        raise Invalid('effective intensity falls outside sheet anchors')
    tile = {'run': run['run'], 'tile': key, 'samples': [list(row) for row in rows]}
    tile['stamp'] = digest(tile)
    return tile


def inventory(tile):
    rows = tile['samples']
    totals = Counter()
    for row in rows:
        if not row[2]:
            totals['masked'] += 1
        elif row[1] == 0:
            totals['zero_area'] += 1
        else:
            totals['effective'] += 1
            totals['area'] += row[1]
    return {'tile': tile['tile'], 'stamp': tile['stamp'], 'samples': len(rows),
            **{key: totals[key] for key in ('masked', 'zero_area', 'effective', 'area')}}


def seal(run, tiles):
    return {'run': run['run'], 'sheet': run['sheet'], 'sheet_stamp': run['sheet_stamp'],
            'tiles': [inventory(tile) for tile in tiles]}


def summarize(run, received, sealed):
    summarized = [inventory(tile) for tile in received]
    received_names = {tile['tile'] for tile in received}
    return {'run': run['run'], 'sheet': run['sheet'], 'sealed': sealed, 'received': summarized,
            'pending': sorted(set(run['tiles']) - received_names),
            'effective_area': sum(tile['area'] for tile in summarized)}


def samples_at(tiles, intensity):
    return [{'tile': tile['tile'], 'rows': sum(row[0] == intensity for row in tile['samples']),
             'area': sum(row[1] for row in tile['samples'] if row[0] == intensity and qualifies(row))}
            for tile in tiles]


def compare_captures(left, right):
    before_samples = {tile["tile"]: tile["samples"] for tile in left}
    after_samples = {tile["tile"]: tile["samples"] for tile in right}
    before = {tile['tile']: inventory(tile) for tile in left}
    after = {tile['tile']: inventory(tile) for tile in right}
    shared = []
    for key in sorted(before.keys() & after.keys()):
        a, b = before[key], after[key]
        shared.append({'tile': key, 'same_samples': before_samples[key] == after_samples[key],
                       'effective_delta': b['effective'] - a['effective'], 'area_delta': b['area'] - a['area']})
    return {'only_left': sorted(before.keys() - after.keys()), 'only_right': sorted(after.keys() - before.keys()),
            'shared': shared, 'net_area': sum(item['area'] for item in after.values()) - sum(
                item['area'] for item in before.values())}


def capture_audit(tiles, first, last):
    entries = {}
    for tile in tiles:
        for intensity, area, valid in tile['samples']:
            if not first <= intensity <= last:
                continue
            item = entries.setdefault(intensity, {'intensity': intensity, 'masked': 0, 'zero_area': 0,
                                                  'effective': 0, 'area': 0})
            if not valid:
                item['masked'] += 1
            elif area == 0:
                item['zero_area'] += 1
            else:
                item['effective'] += 1
                item['area'] += area
    return [entries[key] for key in sorted(entries)]
