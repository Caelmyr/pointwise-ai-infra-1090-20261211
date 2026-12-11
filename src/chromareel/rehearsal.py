"""Local operational demo and diagnostic inputs."""

from random import Random
from tempfile import TemporaryDirectory
from time import perf_counter

from .dispatch import invoke
from .store import Store
from .wire import Invalid, digest


def normal_sheet(key):
    return {'sheet': key, 'anchors': [32, 176], 'grid': [[32, 80, 128, 176], [176, 128, 80, 32]],
            'groups': [{'group': 'edges', 'points': [[0, 0], [0, 3]]},
                       {'group': 'middle', 'points': [[1, 1], [1, 2]]}]}


def run_demo(store, key):
    invoke(store, 'sheet', 'define', normal_sheet(key))
    invoke(store, 'exposure', 'start', {'run': key, 'sheet': key, 'tiles': ['scan']})
    samples = [{'intensity': value, 'area': area} for value, area in ((32, 6), (80, 6), (128, 6), (176, 6))]
    invoke(store, 'exposure', 'send', {'run': key, 'tile': 'scan', 'samples': samples})
    invoke(store, 'exposure', 'finish', {'run': key})
    invoke(store, 'palette', 'issue', {'map': key, 'run': key, 'groups': ['edges', 'middle']})
    portable = invoke(store, 'film', 'expose', {'film': key, 'map': key})
    panel = invoke(store, 'viewer', 'install', {'panel': key, 'portable': portable})
    pickup = invoke(store, 'reader', 'collect', {'pickup': key, 'panel': key, 'group': 'middle'})
    return {'sheet': key, 'film': portable, 'rows': panel['rows'], 'receipt': pickup}


def bench(repeat):
    with TemporaryDirectory(prefix='chromareel-bench-') as state:
        store = Store(state)
        started = perf_counter()
        stamps = [run_demo(store, f'pass-{index}')['receipt']['stamp'] for index in range(repeat)]
        elapsed = perf_counter() - started
    return {'reels': repeat, 'seconds': round(elapsed, 6), 'last_receipt': stamps[-1]}


def fault_replay(store, seed, repeat):
    random = Random(seed)
    original = run_demo(store, 'fault-reference')['film']
    rejected = 0
    for attempt in range(repeat):
        damaged = dict(original['body'])
        payload = bytearray.fromhex(damaged['payload'])
        if attempt % 2 == 0:
            payload[random.randrange(len(payload))] ^= 1 << random.randrange(8)
            damaged['payload'] = payload.hex()
            stamp = original['stamp']
        else:
            damaged['payload'] = payload[:-1].hex()
            stamp = digest(damaged)
        try:
            invoke(store, 'viewer', 'install', {'panel': f'damaged-{attempt}',
                                                'portable': {'body': damaged, 'stamp': stamp}})
        except Invalid:
            rejected += 1
    usable = invoke(store, 'reader', 'scope', {'panel': 'fault-reference'})
    return {'attempts': repeat, 'rejected': rejected, 'accepted_unbroken_groups': usable['available']}
