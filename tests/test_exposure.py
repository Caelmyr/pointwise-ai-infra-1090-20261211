from chromareel.wire import Conflict, Invalid
from support import StationCase


class TestExposure(StationCase):
    def setUp(self):
        super().setUp()
        self.sheet()
        self.op('exposure', 'start', run='trial', sheet='sheet', tiles=['west', 'east'])

    def test_masked_out_of_sheet_samples_are_recorded_without_area(self):
        masked = self.send('trial', 'west', [(4095, 1000, False), (80, 0), (128, 12)])
        self.send('trial', 'east', [])
        self.assertEqual((masked['masked'], masked['zero_area'], masked['effective']), (1, 1, 1))
        seal = self.op('exposure', 'finish', run='trial')
        self.assertEqual(sum(entry['area'] for entry in seal['tiles']), 12)
        audit = self.op('exposure', 'audit', run='trial', first=128)
        self.assertEqual([(row['intensity'], row['area']) for row in audit['entries']], [(128, 12), (4095, 0)])

    def test_reordered_sample_replay_preserves_multiplicity(self):
        samples = [(32, 3), (80, 2), (32, 3), (176, 5)]
        one = self.send('trial', 'west', samples)
        self.send('trial', 'east', [])
        sealed = self.op('exposure', 'finish', run='trial')
        self.assertEqual(self.send('trial', 'west', samples[::-1]), one)
        self.assertEqual(self.op('exposure', 'finish', run='trial'), sealed)
        self.assertEqual(self.op('exposure', 'trace', run='trial', intensity=32)['area'], 6)

    def test_conflicting_replay_stays_isolated(self):
        one = self.send('trial', 'west', [(32, 3)])
        with self.assertRaises(Conflict):
            self.send('trial', 'west', [(32, 10), (128, 9)])
        status = self.op('exposure', 'status', run='trial')
        self.assertEqual(status['received'], [one])
        self.assertEqual(status['pending'], ['east'])
        self.assertFalse(status['sealed'])

    def test_missing_and_unknown_tiles_cannot_seal(self):
        self.send('trial', 'west', [(80, 1)])
        with self.assertRaisesRegex(Invalid, 'east'):
            self.op('exposure', 'finish', run='trial')
        with self.assertRaisesRegex(Invalid, 'not declared'):
            self.send('trial', 'north', [(32, 5)])
        self.assertIsNone(self.op('exposure', 'status', run='trial')['seal_stamp'])

    def test_invalid_active_sample_consumes_no_tile_slot(self):
        with self.assertRaisesRegex(Invalid, 'outside sheet anchors'):
            self.send('trial', 'west', [(80, 8), (14, 7)])
        self.assertEqual(self.op('exposure', 'status', run='trial')['received'], [])
        with self.assertRaisesRegex(Invalid, 'boolean'):
            self.send('trial', 'west', [(80, 8, 1)])
        self.assertEqual(self.op('exposure', 'status', run='trial')['pending'], ['east', 'west'])

    def test_sample_page_has_bounded_last_window(self):
        self.send('trial', 'west', [(128, 1), (32, 3), (32, 1)])
        entry = self.op('exposure', 'tile', run='trial', tile='west', offset=2, limit=5)
        self.assertEqual(entry['page'], [[128, 1, True]])
        self.assertEqual(entry['samples'], 3)
        end = self.op('exposure', 'tile', run='trial', tile='west', offset=3)
        self.assertEqual(end['page'], [])

    def test_acquisition_comparison_finds_identical_samples_with_different_run_ids(self):
        self.send('trial', 'west', [(80, 4)])
        self.send('trial', 'east', [(176, 5)])
        self.acquire('repeat', tiles={'west': [(80, 4)], 'north': [(32, 11)]})
        delta = self.op('exposure', 'compare', left='trial', right='repeat')
        self.assertEqual((delta['only_left'], delta['only_right']), (['east'], ['north']))
        self.assertEqual(delta['net_area'], 6)
        self.assertTrue(delta['shared'][0]['same_samples'])
