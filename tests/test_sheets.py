from chromareel.wire import Conflict, Invalid
from support import StationCase


class TestSheets(StationCase):
    def test_define_is_recoverable_and_content_addressed(self):
        sheet = self.sheet()
        saved = self.op('sheet', 'show', sheet='sheet')
        self.assertEqual(saved, sheet)
        self.assertEqual(self.sheet()['stamp'], sheet['stamp'])
        with self.assertRaises(Conflict):
            self.sheet(anchors=[30, 180])
        self.assertEqual(self.op('sheet', 'show', sheet='sheet'), sheet)

    def test_grid_rejects_ragged_rows_and_bool_values(self):
        for grid in ([[32, 50], [65]], [[32, 80, 128, 176], [176, 128, True, 32]]):
            with self.subTest(grid=grid), self.assertRaises(Invalid):
                self.sheet(grid=grid)
        self.assertEqual(self.op('sheet', 'catalog')['sheets'], [])

    def test_geometry_rejects_duplicate_point_and_duplicate_group(self):
        one = {'group': 'edges', 'points': [[0, 0], [0, 0]]}
        with self.assertRaisesRegex(Invalid, 'duplicate position'):
            self.sheet(groups=[one])
        one['points'][1] = [1, 1]
        with self.assertRaisesRegex(Invalid, 'duplicate inspection group'):
            self.sheet(groups=[one, one])
        self.assertEqual(self.op('sheet', 'catalog')['remaining'], 0)

    def test_window_clips_at_physical_end(self):
        self.sheet()
        section = self.op('sheet', 'window', sheet='sheet', window={'row': 1, 'column': 3, 'height': 2, 'width': 2})
        self.assertEqual(section['grid'], [[32]])
        self.assertEqual((section['width'], section['height']), (1, 1))
        self.assertEqual(section['histogram'], [{'intensity': 32, 'pixels': 1}])

    def test_catalog_and_coverage_preserve_group_order(self):
        self.sheet(groups=[{'group': 'odd', 'points': [[0, 3], [0, 1]]},
                           {'group': 'overlap', 'points': [[0, 3], [1, 3]]}])
        catalog = self.op('sheet', 'groups', sheet='sheet')
        self.assertEqual(catalog['groups'][0]['intensities'], [176, 80])
        stats = self.op('sheet', 'stats', sheet='sheet')
        self.assertEqual(stats['coverage']['marked'], 3)
        self.assertEqual(stats['coverage']['shared'], [{'point': [0, 3], 'groups': ['odd', 'overlap']}])
        self.assertEqual(stats['anchors_seen'], [32, 176])

    def test_comparison_records_moved_marker_and_pixel_separately(self):
        self.sheet()
        new = [[33, 80, 128, 176], [176, 128, 80, 32]]
        self.sheet('revision', grid=new, groups=[{'group': 'edges', 'points': [[0, 3], [0, 0]]}])
        delta = self.op('sheet', 'compare', left='sheet', right='revision')
        self.assertEqual(delta['pixels'], [{'point': [0, 0], 'initial': 32, 'final': 33}])
        self.assertEqual(delta['groups']['removed'], ['middle'])
        self.assertEqual(delta['groups']['moved'][0]['after'], [[0, 3], [0, 0]])
        self.assertEqual(self.op('sheet', 'footprint', sheet='revision', group='edges')['box_pixels'], 4)

    def test_pixel_checks_bounds_and_returns_exact_membership(self):
        self.sheet()
        pixel = self.op('sheet', 'pixel', sheet='sheet', point=[1, 2])
        self.assertEqual(pixel['intensity'], 80)
        self.assertEqual(pixel['groups'], ['middle'])
        with self.assertRaises(Invalid):
            self.op('sheet', 'pixel', sheet='sheet', point=[0, 4])
