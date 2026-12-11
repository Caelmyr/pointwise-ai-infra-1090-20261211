from chromareel.wire import Missing, Invalid
from support import StationCase


class TestRanks(StationCase):
    def setUp(self):
        super().setUp()
        self.sheet()

    def test_single_tile_midpoints_are_exact_rationals(self):
        self.acquire(tiles={'main': [(32, 2), (80, 8), (176, 2)]})
        ranks = self.op('rank', 'report', run='run')
        self.assertEqual(ranks['total_area'], 12)
        self.assertEqual([(x['intensity'], x['rank']) for x in ranks['entries']],
                         [(32, '1/12'), (80, '1/2'), (128, '5/6'), (176, '11/12')])
        self.assertEqual(ranks['entries'][2]['area'], 0)

    def test_empty_denominator_produces_null_ranks(self):
        self.acquire(tiles={'a': [], 'b': [(80, 7, False), (32, 0)]})
        result = self.op('rank', 'report', run='run')
        self.assertEqual(result['total_area'], 0)
        self.assertTrue(all(row['rank'] is None for row in result['entries']))
        counts = self.op('rank', 'counts', run='run')
        self.assertEqual((counts['captured_tiles'], counts['populated_tiles']), (2, 0))

    def test_area_bands_partition_observed_mass_across_tiles(self):
        self.acquire(tiles={'a': [(32, 4), (80, 5), (128, 1)], 'b': [(80, 2), (176, 7), (32, 80, False)]})
        result = self.op('rank', 'bands', run='run', boundaries=[50, 81, 145])
        self.assertEqual((result['before'], result['after'], result['total']), (4, 7, 19))
        self.assertEqual([part['area'] for part in result['bands']], [7, 1])
        with self.assertRaises(Invalid):
            self.op('rank', 'bands', run='run', boundaries=[81, 50, 81])

    def test_masked_and_zero_area_rows_do_not_expand_effective_domain(self):
        self.acquire(tiles={'main': [(34, 0), (39, 99, False), (57, 3), (80, 4)]})
        overview = self.op('rank', 'overview', run='run')
        self.assertEqual(overview['intensity_domain'], [32, 57, 80, 128, 176])
        self.assertEqual(overview['tiles'][0]['bounds'], [57, 80])
        self.assertEqual(overview['tiles'][0]['support_size'], 2)
        self.assertEqual(overview['total_area'], 7)

    def test_equal_composition_repartitions_keep_midpoint_and_mass(self):
        self.acquire('one', tiles={'all': [(32, 6), (176, 6)]})
        self.acquire('split', tiles={'east': [(176, 2), (32, 2)], 'west': [(32, 4), (176, 4)], 'unused': []})
        delta = self.op('rank', 'compare', left='one', right='split')
        self.assertEqual([row['area_delta'] for row in delta['entries']], [0] * 4)
        self.assertEqual([row['rank_delta'] for row in delta['entries']], ['0'] * 4)
        shares = self.op('rank', 'shares', run='split', values=[176, 128])
        self.assertEqual(shares['tiles'][0]['observations'][0]['share'], None)
        self.assertEqual(shares['tiles'][0]['observations'][1]['share'], '1/3')

    def test_band_uses_inclusive_endpoints_at_capture_tile(self):
        self.acquire(tiles={'main': [(32, 1), (80, 4), (128, 5), (176, 6)], 'spare': []})
        result = self.op('rank', 'band', first=80, last=128, run='run')
        self.assertEqual(result['area'], 9)
        self.assertEqual(result['tiles'][0]['portion'], '9/16')
        self.assertIsNone(result['tiles'][1]['portion'])

    def test_unsealed_batch_cannot_supply_calibration(self):
        self.op('exposure', 'start', run='open', sheet='sheet', tiles=['main'])
        self.send('open', 'main', [(80, 9)])
        with self.assertRaises(Missing):
            self.op('rank', 'report', run='open')
        self.op('exposure', 'finish', run='open')
        self.assertEqual(self.op('rank', 'report', run='open')['total_area'], 9)


class TestPooledRanks(StationCase):
    """Ranks must depend only on the sealed effective samples, not tile layout."""

    def setUp(self):
        super().setUp()
        self.sheet()

    def test_same_samples_split_across_tiles_keep_identical_ranks(self):
        pooled = [(32, 6), (80, 5), (128, 1), (176, 7)]
        self.acquire('one', tiles={'all': pooled})
        self.acquire('split', tiles={'west': [(80, 5), (32, 6)], 'east': [(176, 7), (128, 1)], 'spare': []})
        self.acquire('reordered', tiles={'east': [(128, 1), (176, 7)], 'west': [(32, 6), (80, 5)]})
        reports = [self.op('rank', 'report', run=name) for name in ('one', 'split', 'reordered')]
        expected = [(row['intensity'], row['area'], row['rank']) for row in reports[0]['entries']]
        for report in reports[1:]:
            self.assertEqual([(row['intensity'], row['area'], row['rank']) for row in report['entries']], expected)

    def test_resending_one_identical_tile_adds_no_area(self):
        self.acquire('run', tiles={'main': [(32, 3), (176, 4)]})
        before = self.op('rank', 'report', run='run')
        self.send('run', 'main', [(176, 4), (32, 3)])
        after = self.op('rank', 'report', run='run')
        self.assertEqual(before['entries'], after['entries'])
        self.assertEqual(after['total_area'], 7)

    def test_real_repeats_inside_one_tile_still_carry_area(self):
        self.acquire(tiles={'main': [(32, 3), (32, 3), (176, 5)]})
        ranks = {row['intensity']: row['rank'] for row in self.op('rank', 'report', run='run')['entries']}
        self.assertEqual(ranks[32], '3/11')
        self.assertEqual(self.op('rank', 'report', run='run')['total_area'], 11)

    def test_mask_zero_area_and_empty_tiles_contribute_no_support_or_denominator(self):
        self.acquire(tiles={'main': [(34, 0), (39, 99, False)], 'blank': []})
        report = self.op('rank', 'report', run='run')
        self.assertEqual(report['total_area'], 0)
        self.assertTrue(all(row['rank'] is None for row in report['entries']))
        self.assertEqual(report['entries'][0]['area'], 0)
