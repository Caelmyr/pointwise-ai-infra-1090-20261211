"""Assemble declared capture tiles and close a reproducible exposure."""

from ..sheets.service import get_sheet
from ..wire import Invalid, digest, fields, identifier, integer
from .batch import build_tile, inventory, samples_at, seal, specification, summarize, tile_key
from .batch import capture_audit, compare_captures


def get_run(store, key):
    return store.get('exposures', identifier(key, 'run'))


def start(store, body):
    fields(body, ('run', 'sheet', 'tiles'))
    record = specification(body, get_sheet(store, body['sheet']))
    return store.publish('exposures', record['run'], record)


def send(store, body):
    fields(body, ('run', 'tile', 'samples'))
    run = get_run(store, body['run'])
    key = identifier(body['tile'], 'tile')
    tile = build_tile(run, get_sheet(store, run['sheet']), key, body['samples'])
    saved = store.publish('tiles', tile_key(run['run'], key), tile)
    return inventory(saved)


def received_tiles(store, run):
    received = []
    for name in run['tiles']:
        tile = store.find('tiles', tile_key(run['run'], name))
        if tile is not None:
            received.append(tile)
    return received


def finish(store, body):
    fields(body, ('run',))
    run = get_run(store, body['run'])
    received = received_tiles(store, run)
    pending = sorted(set(run['tiles']) - {tile['tile'] for tile in received})
    if pending:
        raise Invalid(f'cannot seal before tiles arrive: {", ".join(pending)}')
    handoff = seal(run, received)
    handoff['stamp'] = digest(handoff)
    return store.publish('sealed', run['run'], handoff)


def load_ready(store, key):
    run = get_run(store, key)
    closed = store.get('sealed', run['run'])
    tiles = [store.get('tiles', tile_key(run['run'], item['tile'])) for item in closed['tiles']]
    if [tile['stamp'] for tile in tiles] != [item['stamp'] for item in closed['tiles']]:
        raise Invalid('sealed tile fingerprints differ from the capture spool')
    return closed, tiles


def status(store, body):
    fields(body, ('run',))
    run = get_run(store, body['run'])
    closed = store.find('sealed', run['run'])
    result = summarize(run, received_tiles(store, run), closed is not None)
    result['seal_stamp'] = closed['stamp'] if closed else None
    return result


def tile_info(store, body):
    fields(body, ('run', 'tile'), ('offset', 'limit'))
    run = get_run(store, body['run'])
    key = identifier(body['tile'], 'tile')
    tile = store.get('tiles', tile_key(run['run'], key))
    offset = integer(body.get('offset', 0), 'offset', 0, len(tile['samples']))
    limit = integer(body.get('limit', 64), 'limit', 1, 512)
    return {**inventory(tile), 'offset': offset, 'page': tile['samples'][offset:offset + limit]}


def trace(store, body):
    fields(body, ('run', 'intensity'))
    run = get_run(store, body['run'])
    intensity = integer(body['intensity'], 'intensity', 0, 4095)
    details = samples_at(received_tiles(store, run), intensity)
    return {'run': run['run'], 'intensity': intensity, 'tiles': details,
            'area': sum(item['area'] for item in details)}


ACTIONS = {'start': start, 'send': send, 'finish': finish, 'status': status, 'tile': tile_info, 'trace': trace}


def compare(store, body):
    fields(body, ('left', 'right'))
    left = get_run(store, body['left'])
    right = get_run(store, body['right'])
    delta = compare_captures(received_tiles(store, left), received_tiles(store, right))
    return {'left': left['run'], 'right': right['run'], 'same_sheet': left['sheet_stamp'] == right['sheet_stamp'],
            **delta}


def audit(store, body):
    fields(body, ('run',), ('first', 'last'))
    run = get_run(store, body['run'])
    first = integer(body.get('first', 0), 'first', 0, 4095)
    last = integer(body.get('last', 4095), 'last', first, 4095)
    return {'run': run['run'], 'first': first, 'last': last,
            'entries': capture_audit(received_tiles(store, run), first, last)}


ACTIONS.update({'compare': compare, 'audit': audit})
