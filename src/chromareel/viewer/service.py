"""Mount signed portable reels in a stand-alone viewing station."""

from ..film.service import verify
from ..sheets import crop, position, window_args
from ..wire import Invalid, array, digest, fields, identifier, integer
from .scan import bounding_boxes, changes, decode_rows, quantized_counts, scan_lines
from .scan import adjacent_codes, boundary_codes, examine_points, vertical_tracks


def install(store, body):
    fields(body, ('panel', 'portable'))
    key = identifier(body['panel'], 'panel')
    film, payload, groups = verify(body['portable'])
    panel = {field: film[field] for field in ('film', 'sheet', 'map', 'map_stamp', 'width', 'height', 'selected', 'held')}
    for name in ('reasons', 'alone'):
        if name in film:
            panel[name] = film[name]
    panel.update({'panel': key, 'film_stamp': body['portable']['stamp'], 'groups': groups,
                  'rows': decode_rows(payload, film['width'], film['height'])})
    panel['stamp'] = digest(panel)
    return store.publish('panels', key, panel)


def get_panel(store, key):
    return store.get('panels', identifier(key, 'panel'))


def show(store, body):
    fields(body, ('panel',))
    return get_panel(store, body['panel'])


def point(store, body):
    fields(body, ('panel', 'point'))
    panel = get_panel(store, body['panel'])
    row, column = position(body['point'], panel['height'], panel['width'])
    return {'panel': panel['panel'], 'point': [row, column], 'code': panel['rows'][row][column],
            'film_stamp': panel['film_stamp']}


def window(store, body):
    fields(body, ('panel', 'window'))
    panel = get_panel(store, body['panel'])
    row, column, height, width = window_args(body['window'], panel['height'], panel['width'])
    visible = crop(panel['rows'], row, column, height, width)
    return {'panel': panel['panel'], 'origin': [row, column], 'rows': visible,
            'counts': quantized_counts(visible), 'shape': [len(visible), len(visible[0])]}


def lines(store, body):
    fields(body, ('panel',), ('first', 'count'))
    panel = get_panel(store, body['panel'])
    first = integer(body.get('first', 0), 'first', 0, panel['height'])
    count = integer(body.get('count', 8), 'count', 1, 48)
    return {'panel': panel['panel'], 'lines': scan_lines(panel, first, min(panel['height'], first + count))}


def summary(store, body):
    panel = show(store, body)
    return {'panel': panel['panel'], 'shape': [panel['height'], panel['width']],
            'film': panel['film'], 'counts': quantized_counts(panel['rows']),
            'bounds': bounding_boxes(panel), 'selected': panel['selected'], 'held': panel['held']}


def compare(store, body):
    fields(body, ('left', 'right'))
    left = get_panel(store, body['left'])
    right = get_panel(store, body['right'])
    return {'left': left['panel'], 'right': right['panel'], 'same_film': left['film_stamp'] == right['film_stamp'],
            'differences': changes(left, right)}


def catalog(store, body):
    fields(body, (), ('film',))
    film = identifier(body['film'], 'film') if 'film' in body else None
    panels = []
    for key in store.keys('panels'):
        panel = get_panel(store, key)
        if film is None or panel['film'] == film:
            panels.append({field: panel[field] for field in ('panel', 'film', 'film_stamp', 'stamp')})
    return {'panels': panels}


ACTIONS = {'install': install, 'show': show, 'point': point, 'window': window, 'lines': lines,
           'summary': summary, 'compare': compare, 'catalog': catalog}


def adjacent(store, body):
    fields(body, ('panel', 'axis'))
    panel = get_panel(store, body['panel'])
    axis = body['axis']
    if axis not in ('horizontal', 'vertical'):
        raise Invalid('axis must be horizontal or vertical')
    return {'panel': panel['panel'], 'axis': axis, 'pairs': adjacent_codes(panel, axis)}


def examine(store, body):
    fields(body, ('panel', 'points'))
    panel = get_panel(store, body['panel'])
    points = [position(point, panel['height'], panel['width']) for point in array(body['points'], 'points', 1, 64)]
    return {'panel': panel['panel'], 'samples': examine_points(panel, points)}


def track(store, body):
    fields(body, ('panel', 'column'))
    panel = get_panel(store, body['panel'])
    column = integer(body['column'], 'column', 0, panel['width'] - 1)
    return {'panel': panel['panel'], 'column': column, 'spans': vertical_tracks(panel, column)}


def boundary(store, body):
    panel = show(store, body)
    return {'panel': panel['panel'], 'edges': boundary_codes(panel)}


ACTIONS.update({'adjacent': adjacent, 'examine': examine, 'track': track, 'boundary': boundary})
