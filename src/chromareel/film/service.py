"""Expose a portable reel from an issued palette and inspect its framing."""

from ..palettes.service import get_card
from ..sheets.service import get_sheet
from ..sheets import window_args
from ..wire import Invalid, fields, identifier, integer
from .codec import analyze, build, byte_rows, verify
from .codec import byte_coverage, wire_delta


def expose(store, body):
    fields(body, ('film', 'map'))
    key = identifier(body['film'], 'film')
    card = get_card(store, body['map'])
    sheet = get_sheet(store, card['sheet'])
    if sheet['stamp'] != card['sheet_stamp']:
        raise Invalid('palette sheet fingerprint no longer matches')
    portable = build(key, sheet, card)
    verify(portable)
    return store.publish('films', key, portable)


def get_film(store, key):
    return store.get('films', identifier(key, 'film'))


def export(store, body):
    fields(body, ('film',))
    return get_film(store, body['film'])


def metadata(store, body):
    portable = export(store, body)
    film, payload, groups = verify(portable)
    return {'film': film['film'], 'sheet': film['sheet'], 'map': film['map'],
            'width': film['width'], 'height': film['height'], 'stamp': portable['stamp'],
            'layout': analyze(payload, film['width']), 'groups': sorted(groups),
            'selected': film['selected'], 'held': film['held']}


def rows(store, body):
    fields(body, ('film',), ('first', 'count'))
    portable = get_film(store, body['film'])
    film, payload, _groups = verify(portable)
    first = integer(body.get('first', 0), 'first', 0, film['height'])
    count = integer(body.get('count', 8), 'count', 1, 48)
    return {'film': film['film'], 'first': first, 'rows': byte_rows(payload, film['width'], first, count)}


def validate(_store, body):
    fields(body, ('portable',))
    film, payload, groups = verify(body['portable'])
    return {'film': film['film'], 'stamp': body['portable']['stamp'], 'bytes': len(payload),
            'shape': [film['height'], film['width']], 'groups': sorted(groups)}


def catalog(store, body):
    fields(body, (), ('sheet', 'map'))
    sheet = identifier(body['sheet'], 'sheet') if 'sheet' in body else None
    palette = identifier(body['map'], 'map') if 'map' in body else None
    films = []
    for key in store.keys('films'):
        portable = get_film(store, key)
        reel = portable['body']
        if (sheet is None or reel['sheet'] == sheet) and (palette is None or reel['map'] == palette):
            films.append({'film': key, 'sheet': reel['sheet'], 'map': reel['map'], 'stamp': portable['stamp']})
    return {'films': films}


ACTIONS = {'expose': expose, 'export': export, 'metadata': metadata, 'rows': rows,
           'validate': validate, 'catalog': catalog}


def coverage(store, body):
    fields(body, ('film', 'window'))
    film, payload, _groups = verify(get_film(store, body['film']))
    row, column, height, width = window_args(body['window'], film['height'], film['width'])
    return {'film': film['film'], 'origin': [row, column], **byte_coverage(
        payload, film['width'], film['height'], row, column, height, width)}


def compare(store, body):
    fields(body, ('left', 'right'), ('limit',))
    left, left_payload, _left_groups = verify(get_film(store, body['left']))
    right, right_payload, _right_groups = verify(get_film(store, body['right']))
    shape = (left['width'], left['height'])
    if shape != (right['width'], right['height']):
        raise Invalid('wire comparison requires equal film shapes')
    limit = integer(body.get('limit', 64), 'limit', 1, 256)
    return {'left': left['film'], 'right': right['film'], **wire_delta(left_payload, right_payload, *shape, limit)}


ACTIONS.update({'coverage': coverage, 'compare': compare})
