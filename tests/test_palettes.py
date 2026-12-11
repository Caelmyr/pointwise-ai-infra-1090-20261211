from chromareel.wire import Invalid, Missing
from support import AlignedStationCase


class TestPalettes(AlignedStationCase):
    def setUp(self):
        super().setUp()
        self.aligned_run()

    def test_first_choice_respects_anchors_and_all_selected_points(self):
        quote = self.op('palette', 'quote', run='run', groups=['middle', 'edges'])
        self.assertEqual(quote['status'], 'ready')
        self.assertEqual(quote['selected'], ['edges', 'middle'])
        self.assertEqual(quote['table'], [[32, 0], [80, 1], [128, 2], [176, 3]])
        self.assertEqual(quote['tested'], 10)
        self.assertEqual(quote['admissible'], 6)
        self.assertEqual(self.op('palette', 'catalog')['maps'], [])

    def test_overlapping_scope_with_identical_material_cannot_be_issued(self):
        self.sheet('twin', grid=[[32, 32, 128, 176], [176, 128, 80, 32]],
                   groups=[{'group': 'twins', 'points': [[0, 0], [0, 1]]}])
        self.acquire('twins', sheet='twin')
        quote = self.op('palette', 'quote', run='twins', groups=['twins'])
        self.assertEqual((quote['status'], quote['admissible']), ('infeasible', 0))
        with self.assertRaisesRegex(Invalid, 'infeasible'):
            self.op('palette', 'issue', run='twins', map='blocked', groups=['twins'])
        with self.assertRaises(Missing):
            self.op('palette', 'show', map='blocked')

    def test_no_exposure_cannot_pose_as_a_real_palette(self):
        self.acquire('empty', tiles={'a': [], 'b': [(80, 0), (128, 14, False)]})
        quote = self.op('palette', 'quote', run='empty', groups=['edges'])
        self.assertEqual(quote['status'], 'no-exposure')
        self.assertIsNone(quote['loss'])
        self.assertEqual(quote['table'], [])
        with self.assertRaisesRegex(Invalid, 'no-exposure'):
            self.op('palette', 'issue', run='empty', groups=['edges'], map='empty')

    def test_issue_pins_scope_and_compatible_material_metadata(self):
        first = self.op('palette', 'issue', run='run', map='card', groups=['edges'])
        shown = self.op('palette', 'show', map='card')
        self.assertEqual(first, shown)
        self.assertEqual(shown['held'], ['middle'])
        natural = self.op('palette', 'provenance', map='card')
        self.assertTrue(natural['sheet_matches'] and natural['seal_matches'] and natural['domain_matches'])
        ranges = self.op('palette', 'ranges', map='card')['ranges']
        self.assertEqual([entry['calibration_area'] for entry in ranges], [6, 6, 6, 6])

    def test_check_sheet_diagnoses_intensity_missing_from_issued_domain(self):
        self.op('palette', 'issue', run='run', map='card', groups=['edges'])
        self.sheet('other', grid=[[36, 80, 128, 176], [176, 128, 80, 32]])
        result = self.op('palette', 'check-sheet', map='card', sheet='other')
        self.assertFalse(result['matches_issued_sheet'])
        self.assertEqual(result['groups'][0]['missing'], [36])
        self.assertEqual(result['groups'][0]['codes'], [None, 3])
        self.assertTrue(result['groups'][1]['covered'])

    def test_inspection_and_change_log_keep_the_signed_scope(self):
        self.op('palette', 'issue', run='run', map='first', groups=['edges'])
        self.op('palette', 'issue', run='run', map='second', groups=['middle'])
        delta = self.op('palette', 'compare', left='first', right='second')
        self.assertTrue(delta['same_exposure'])
        self.assertEqual(delta['newly_held'], ['edges'])
        self.assertEqual(delta['newly_selected'], ['middle'])
        result = self.op('palette', 'inspect', map='second', intensities=[176, 32, 176])
        self.assertEqual([entry['code'] for entry in result['entries']], [3, 0, 3])
        with self.assertRaises(Invalid):
            self.op('palette', 'inspect', map='second', intensities=[99])

    def test_zero_supported_intensities_still_participate_in_deterministic_tie_break(self):
        self.acquire('anchors', tiles={'main': [(32, 1), (176, 1)]})
        quote = self.op('palette', 'quote', run='anchors', groups=['edges'])
        self.assertEqual(quote['table'], [[32, 0], [80, 0], [128, 0], [176, 3]])
        self.assertEqual(self.op('palette', 'quote', run='anchors', groups=['edges'])['loss'], quote['loss'])


class TestAdoption(AlignedStationCase):
    def field(self):
        points = {'fiber': [[0, 0], [0, 1], [0, 2]], 'seal': [[1, 0], [1, 1], [1, 2]]}
        groups = [{'group': name, 'points': value} for name, value in points.items()]
        self.sheet('field', anchors=[10, 90], grid=[[10, 20, 30], [70, 80, 90]], groups=groups)
        self.acquire('field', sheet='field', tiles={'fiber': [(10, 40), (20, 30), (30, 20)],
                                                    'seal': [(70, 2), (80, 1), (90, 1)]})

    def test_quote_adopts_largest_servable_set_independent_of_input_order(self):
        self.field()
        first = self.op('palette', 'quote', run='field', groups=['seal', 'fiber'])
        second = self.op('palette', 'quote', run='field', groups=['fiber', 'seal'])
        self.assertEqual(first, second)
        self.assertEqual((first['status'], first['selected'], first['held']), ('ready', ['fiber'], ['seal']))
        self.assertEqual(first['withheld'][0]['group'], 'seal')
        self.assertEqual(first['withheld'][0]['reason'], 'shares-code-with-another-point')

    def test_issue_refuses_to_silently_drop_a_requested_group(self):
        self.field()
        with self.assertRaisesRegex(Invalid, 'deliver'):
            self.op('palette', 'issue', run='field', map='partial', groups=['fiber', 'seal'])

    def test_a_group_with_repeat_intensities_is_not_adopted_even_alone(self):
        groups = [{'group': 'twins', 'points': [[0, 0], [0, 1]]}]
        self.sheet('twins', anchors=[10, 70], grid=[[20, 20]], groups=groups)
        self.acquire('twins', sheet='twins', tiles={'main': [(20, 5)]})
        quote = self.op('palette', 'quote', run='twins', groups=['twins'])
        self.assertEqual((quote['status'], quote['selected']), ('infeasible', []))

    def test_signing_is_decided_by_physical_points_not_the_capture_histogram(self):
        groups = [{'group': 'spread', 'points': [[0, 0], [0, 1]]},
                  {'group': 'clumped', 'points': [[1, 0], [1, 1]]}]
        self.sheet('physical', grid=[[32, 80, 128, 176], [80, 80, 32, 176]], groups=groups)
        self.acquire('physical', sheet='physical', tiles={'main': [(32, 6), (80, 6), (128, 6), (176, 6)]})
        spread = self.op('palette', 'quote', run='physical', groups=['spread'])
        clumped = self.op('palette', 'quote', run='physical', groups=['clumped'])
        self.assertEqual(spread['status'], 'ready')
        self.assertEqual(clumped['status'], 'infeasible')
        # Same calibration histogram, different physical points.
        rank_rows = [(row['intensity'], row['area']) for row in
                     self.op('rank', 'report', run='physical')['entries']]
        self.assertEqual([value for value, _area in rank_rows],
                         [row[0] for row in spread['table']])
