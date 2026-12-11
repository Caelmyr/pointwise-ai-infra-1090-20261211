"""Sheet registration and coordinate queries."""

from ..wire import digest, fields, identifier, integer
from .layout import coverage, crop, group_catalog, group_values, intensity_counts, position, read_sheet, window_args
from .layout import footprint, group_revision, raster_delta


def define(store, body):
    sheet = read_sheet(body)
    sheet['stamp'] = digest(sheet)
    return store.publish('sheets', sheet['sheet'], sheet)


def get_sheet(store, key):
    return store.get('sheets', identifier(key, 'sheet'))


def show(store, body):
    fields(body, ('sheet',))
    return get_sheet(store, body['sheet'])


def groups(store, body):
    sheet = show(store, body)
    return {'sheet': sheet['sheet'], 'groups': group_catalog(sheet)}


def group(store, body):
    fields(body, ('sheet', 'group'))
    sheet = get_sheet(store, body['sheet'])
    name = identifier(body['group'], 'group')
    values = group_values(sheet, name)
    return {'sheet': sheet['sheet'], 'group': name, 'points': sheet['groups'][name],
            'intensities': values}


def window(store, body):
    fields(body, ('sheet', 'window'))
    sheet = get_sheet(store, body['sheet'])
    row, column, height, width = window_args(body['window'], sheet['height'], sheet['width'])
    grid = crop(sheet['grid'], row, column, height, width)
    return {'sheet': sheet['sheet'], 'origin': [row, column], 'grid': grid,
            'width': len(grid[0]), 'height': len(grid), 'histogram': intensity_counts(grid)}


def pixel(store, body):
    fields(body, ('sheet', 'point'))
    sheet = get_sheet(store, body['sheet'])
    row, column = position(body['point'], sheet['height'], sheet['width'])
    return {'sheet': sheet['sheet'], 'point': [row, column], 'intensity': sheet['grid'][row][column],
            'groups': [name for name, points in sorted(sheet['groups'].items()) if [row, column] in points]}


def stats(store, body):
    sheet = show(store, body)
    return {'sheet': sheet['sheet'], 'width': sheet['width'], 'height': sheet['height'],
            'histogram': intensity_counts(sheet['grid']), 'coverage': coverage(sheet),
            'anchors_seen': [value for value in sheet['anchors']
                             if any(value in row for row in sheet['grid'])]}


def catalog(store, body):
    fields(body, (), ('limit',))
    limit = integer(body.get('limit', 64), 'limit', 1, 128)
    keys = store.keys('sheets')
    entries = []
    for key in keys[:limit]:
        sheet = get_sheet(store, key)
        entries.append({field: sheet[field] for field in ('sheet', 'width', 'height', 'stamp')})
    return {'sheets': entries, 'remaining': len(keys) - len(entries)}


ACTIONS = {'define': define, 'show': show, 'groups': groups, 'group': group, 'window': window,
           'pixel': pixel, 'stats': stats, 'catalog': catalog}


def footprint_query(store, body):
    fields(body, ('sheet', 'group'))
    sheet = get_sheet(store, body['sheet'])
    name = identifier(body['group'], 'group')
    return {'sheet': sheet['sheet'], 'group': name, **footprint(sheet, name)}


def compare(store, body):
    fields(body, ('left', 'right'))
    left = get_sheet(store, body['left'])
    right = get_sheet(store, body['right'])
    return {'left': left['sheet'], 'right': right['sheet'],
            'pixels': raster_delta(left, right), 'groups': group_revision(left, right)}


ACTIONS.update({'footprint': footprint_query, 'compare': compare})
