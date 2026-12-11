import copy

from chromareel.store import Store
from chromareel.wire import Conflict, Invalid, Missing, digest
from support import AlignedStationCase, spool_directory


class TestViewer(AlignedStationCase):
    def test_portable_can_be_mounted_without_original_sheet(self):
        portable = self.aligned_reel()
        with spool_directory() as independent:
            self.store = Store(independent)
            panel = self.op('viewer', 'install', panel='desk', portable=portable)
            self.assertEqual(panel['rows'], [[0, 1, 2, 3], [3, 2, 1, 0]])
            self.assertEqual(self.store.keys('sheets'), [])
            self.assertEqual(self.op('viewer', 'point', panel='desk', point=[1, 0])['code'], 3)
            self.assertEqual(self.op('viewer', 'catalog', film='reel')['panels'][0]['panel'], 'desk')

    def test_panel_replay_cannot_overwrite_a_different_film(self):
        panel = self.aligned_panel()
        original = self.op('film', 'export', film='reel')
        alternative = copy.deepcopy(original)
        alternative['body']['payload'] = '1ae4'
        alternative['stamp'] = digest(alternative['body'])
        with self.assertRaises(Conflict):
            self.op('viewer', 'install', panel='panel', portable=alternative)
        self.assertEqual(self.op('viewer', 'install', panel='panel', portable=original), panel)
        self.assertEqual(self.op('viewer', 'show', panel='panel'), panel)

    def test_corrupt_film_creates_no_panel(self):
        invalid = self.aligned_reel()
        invalid['body']['payload'] = 'ffff'
        with self.assertRaisesRegex(Invalid, 'fingerprint'):
            self.op('viewer', 'install', panel='panel', portable=invalid)
        with self.assertRaises(Missing):
            self.op('viewer', 'show', panel='panel')
        self.assertEqual(self.op('viewer', 'catalog')['panels'], [])

    def test_point_window_preserves_row_and_column_at_right_border(self):
        self.install()
        shown = self.op('viewer', 'window', panel='panel', window={'row': 0, 'column': 3, 'height': 2, 'width': 5})
        self.assertEqual(shown['rows'], [[3], [0]])
        self.assertEqual(shown['shape'], [2, 1])
        self.assertEqual([entry['pixels'] for entry in shown['counts']], [1, 0, 0, 1])
        with self.assertRaises(Invalid):
            self.op('viewer', 'point', panel='panel', point=[2, 0])

    def test_tracks_and_adjacencies_have_physical_orientation(self):
        self.aligned_panel()
        vertical = self.op('viewer', 'adjacent', panel='panel', axis='vertical')
        self.assertEqual(vertical['pairs'][0], {'before': 0, 'after': 3, 'count': 1})
        track = self.op('viewer', 'track', panel='panel', column=1)
        self.assertEqual(track['spans'], [{'first': 0, 'last': 0, 'code': 1}, {'first': 1, 'last': 1, 'code': 2}])
        exam = self.op('viewer', 'examine', panel='panel', points=[[1, 3]])
        self.assertEqual(exam['samples'][0]['neighbors'], [{'point': [0, 3], 'code': 3}, {'point': [1, 2], 'code': 1}])
        self.assertEqual(self.op('viewer', 'boundary', panel='panel')['edges']['bottom']['codes'], [3, 2, 1, 0])

    def test_panel_comparison_lists_changed_coordinates(self):
        left = self.aligned_panel()
        original = self.op('film', 'export', film='reel')
        altered = copy.deepcopy(original)
        altered['body']['payload'] = '1be8'
        altered['stamp'] = digest(altered['body'])
        self.op('viewer', 'install', panel='second', portable=altered)
        delta = self.op('viewer', 'compare', left='panel', right='second')
        self.assertFalse(delta['same_film'])
        self.assertEqual(delta['differences'], [{'point': [1, 2], 'left': 1, 'right': 2}])
        self.assertEqual(self.op('viewer', 'show', panel='panel'), left)

    def test_scan_summary_identifies_transitions_and_bounds(self):
        self.aligned_panel()
        lines = self.op('viewer', 'lines', panel='panel', first=1, count=8)['lines']
        self.assertEqual(lines[0]['transitions'], [1, 2, 3])
        self.assertEqual(lines[0]['codes_present'], [0, 1, 2, 3])
        self.assertEqual(len(lines), 1)
        summary = self.op('viewer', 'summary', panel='panel')
        self.assertEqual(summary['bounds'][0], {'code': 0, 'first': [0, 0], 'last': [1, 3]})
