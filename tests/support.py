import copy
import shutil
import tempfile
import unittest
from pathlib import Path

from chromareel.dispatch import invoke
from chromareel.rehearsal import normal_sheet
from chromareel.store import Store


def spool_directory():
    """Prefer the local RAM filesystem when the test runner provides one."""
    memory = Path('/dev/shm')
    if memory.is_dir():
        try:
            return tempfile.TemporaryDirectory(prefix='chromareel-', dir=memory)
        except PermissionError:
            pass
    return tempfile.TemporaryDirectory(prefix='chromareel-')


class StationCase(unittest.TestCase):
    def setUp(self):
        folder = spool_directory()
        self.addCleanup(folder.cleanup)
        self.store = Store(folder.name)

    def op(self, group, action, /, **body):
        return invoke(self.store, group, action, body)

    def sheet(self, name='sheet', **updates):
        body = normal_sheet(name)
        body.update(updates)
        return self.op('sheet', 'define', **body)

    def acquire(self, name='run', sheet='sheet', tiles=None):
        if tiles is None:
            tiles = {'main': [(32, 6), (80, 6), (128, 6), (176, 6)]}
        self.op('exposure', 'start', run=name, sheet=sheet, tiles=list(tiles))
        for tile, samples in tiles.items():
            self.send(name, tile, samples)
        return self.op('exposure', 'finish', run=name)

    def send(self, run, tile, samples):
        rows = []
        for intensity, area, *mask in samples:
            row = {'intensity': intensity, 'area': area}
            if mask:
                row['valid'] = mask[0]
            rows.append(row)
        return self.op('exposure', 'send', run=run, tile=tile, samples=rows)

    def expose(self, name='reel', selected=('edges', 'middle')):
        self.sheet()
        self.acquire()
        self.op('palette', 'issue', map=name, run='run', groups=list(selected))
        return self.op('film', 'expose', film=name, map=name)

    def install(self, name='panel', selected=('edges', 'middle')):
        portable = self.expose(selected=selected)
        return self.op('viewer', 'install', panel=name, portable=copy.deepcopy(portable))


class AlignedStationCase(StationCase):
    """Seed an immutable normal capture once per suite of station tests."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        folder = spool_directory()
        cls.addClassCleanup(folder.cleanup)
        cls.reference = Store(folder.name)
        actions = [
            ('sheet', 'define', normal_sheet('sheet')),
            ('exposure', 'start', {'run': 'run', 'sheet': 'sheet', 'tiles': ['main']}),
            ('exposure', 'send', {'run': 'run', 'tile': 'main', 'samples': [
                {'intensity': value, 'area': 6} for value in (32, 80, 128, 176)]}),
            ('exposure', 'finish', {'run': 'run'}),
            ('palette', 'issue', {'run': 'run', 'map': 'reel', 'groups': ['edges', 'middle']}),
        ]
        for group, action, data in actions:
            invoke(cls.reference, group, action, data)
        portable = invoke(cls.reference, 'film', 'expose', {'film': 'reel', 'map': 'reel'})
        invoke(cls.reference, 'viewer', 'install', {'panel': 'panel', 'portable': portable})

    def seed_records(self, areas):
        for area in areas:
            shutil.copytree(self.reference.root / area, self.store.root / area)

    def aligned_run(self):
        self.seed_records(('sheets', 'exposures', 'tiles', 'sealed'))

    def aligned_reel(self):
        self.aligned_run()
        self.seed_records(('palettes', 'films'))
        return self.op('film', 'export', film='reel')

    def aligned_panel(self):
        self.aligned_reel()
        self.seed_records(('panels',))
        return self.op('viewer', 'show', panel='panel')
