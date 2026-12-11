#!/usr/bin/env python3
"""Rehearse the field sample: delivery, single-tile control, independent desk.

Run from the repository root:

    PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python3 examples/field_run.py

It is read-only against the checkout: every station uses a fresh temporary
spool directory.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON = [sys.executable, '-m', 'chromareel']


def call(state, *args, stdin=None):
    result = subprocess.run([*PYTHON, '--state', state, *args], input=stdin,
                            capture_output=True, text=True, cwd=ROOT,
                            env={'PYTHONPATH': str(ROOT / 'src'), 'PYTHONDONTWRITEBYTECODE': '1',
                                 'PATH': '/usr/local/bin:/usr/bin:/bin'}, check=False)
    if result.returncode:
        raise SystemExit(f'{args} failed: {result.stderr}')
    return json.loads(result.stdout)


def capture(state, run, tiles, sheet='field'):
    call(state, 'exposure', 'start', json.dumps({'run': run, 'sheet': sheet, 'tiles': list(tiles)}))
    for tile, samples in tiles.items():
        call(state, 'exposure', 'send', json.dumps({'run': run, 'tile': tile, 'samples': [
            {'intensity': intensity, 'area': area} for intensity, area in samples]}))
    return call(state, 'exposure', 'finish', json.dumps({'run': run}))


def main():
    with tempfile.TemporaryDirectory(prefix='chromareel-field-') as source, \
            tempfile.TemporaryDirectory(prefix='chromareel-desk-') as desk:
        call(source, 'sheet', 'define', json.dumps({
            'sheet': 'field', 'anchors': [10, 90], 'grid': [[10, 20, 30], [70, 80, 90]],
            'groups': [{'group': 'fiber', 'points': [[0, 0], [0, 1], [0, 2]]},
                       {'group': 'seal', 'points': [[1, 0], [1, 1], [1, 2]]}]}))
        # Field scene: one tile holds the fiber range, a second holds the seal
        # range.  A single-tile control carries the same effective samples.
        capture(source, 'lot', {'fiber': [(10, 40), (20, 30), (30, 20)],
                                'seal': [(70, 2), (80, 1), (90, 1)]})
        capture(source, 'control', {'all': [(10, 40), (20, 30), (30, 20),
                                            (70, 2), (80, 1), (90, 1)]})

        ranks = {name: [(row['intensity'], row['rank'])
                        for row in call(source, 'rank', 'report', json.dumps({'run': name}))['entries']]
                 for name in ('lot', 'control')}
        delivery = call(source, 'palette', 'deliver', json.dumps({'run': 'lot', 'groups': ['seal', 'fiber']}))
        control = call(source, 'palette', 'quote', json.dumps({'run': 'control', 'groups': ['seal', 'fiber']}))

        portable = call(source, 'film', 'export', json.dumps({'film': delivery['film']}))
        panel = call(desk, 'viewer', 'install', json.dumps({'panel': 'desk', 'portable': portable}))
        pickup = call(desk, 'reader', 'collect', json.dumps(
            {'pickup': 'fiber', 'panel': 'desk', 'group': 'fiber'}))
        recheck = call(desk, 'reader', 'recheck', json.dumps({'pickup': 'fiber', 'panel': 'desk'}))
        withheld = call(desk, 'reader', 'uncollected', json.dumps({'panel': 'desk'}))

    ribbon = {'rank_control_equal': ranks['lot'] == ranks['control'],
              'selected': delivery['selected'], 'held': delivery['held'],
              'withheld': delivery['withheld'],
              'control_selected': control['selected'],
              'payload': portable['body']['payload'],
              'rows': panel['rows'],
              'signed_codes': pickup['codes'],
              'recheck_compatible': recheck['compatible'],
              'desk_recheck': withheld['recheck']}
    print(json.dumps(ribbon, sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
