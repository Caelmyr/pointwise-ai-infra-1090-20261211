import copy

from chromareel.film.codec import build, pack, verify
from chromareel.wire import Invalid, Missing, digest
from support import AlignedStationCase


class TestFilm(AlignedStationCase):
    def test_normal_portable_reel_round_trips_from_separate_state(self):
        portable = self.expose()
        saved = self.op('film', 'export', film='reel')
        self.assertEqual(saved, portable)
        detail = self.op('film', 'validate', portable=saved)
        self.assertEqual(detail['bytes'], 2)
        self.assertEqual(detail['shape'], [2, 4])
        self.assertEqual(detail['groups'], ['edges', 'middle'])

    def test_encoder_preserves_partial_row_tails_and_separate_next_row(self):
        source = [[0, 1, 2, 3, 2], [3, 2, 1, 0, 1]]
        self.assertEqual(pack(source), bytes.fromhex('1b80e440'))
        self.assertEqual(pack([[3], [1], [2]]), bytes.fromhex('c04080'))
        self.assertEqual(pack([[3, 1, 0, 2]]), bytes.fromhex('d2'))

    def test_bad_fingerprint_detects_changed_complete_payload(self):
        original = self.aligned_reel()
        changed = copy.deepcopy(original)
        changed['body']['payload'] = '1be5'
        with self.assertRaisesRegex(Invalid, 'fingerprint mismatch'):
            verify(changed)
        with self.assertRaisesRegex(Invalid, 'fingerprint mismatch'):
            self.op('film', 'validate', portable=changed)
        self.assertEqual(self.op('film', 'export', film='reel'), original)

    def test_signed_but_truncated_payload_fails_layout_validation(self):
        portable = self.aligned_reel()
        portable['body']['payload'] = '1b'
        portable['stamp'] = digest(portable['body'])
        with self.assertRaisesRegex(Invalid, 'byte count'):
            self.op('film', 'validate', portable=portable)
        self.assertEqual(self.op('film', 'metadata', film='reel')['height'], 2)

    def test_invalid_padding_and_scope_cannot_pass_with_recomputed_stamp(self):
        original = self.aligned_reel()
        body = {**original['body'], 'width': 3, 'groups': [{'group': 'rim', 'points': [[0, 0], [1, 2]]}],
                'selected': ['rim'], 'held': [], 'payload': '1be4'}
        with self.assertRaisesRegex(Invalid, 'padding'):
            self.op('film', 'validate', portable={'body': body, 'stamp': digest(body)})
        body['payload'] = '18e4'
        body['held'] = ['rim']
        with self.assertRaisesRegex(Invalid, 'partition'):
            self.op('film', 'validate', portable={'body': body, 'stamp': digest(body)})

    def test_physical_tail_window_returns_actual_byte_spans(self):
        self.aligned_reel()
        result = self.op('film', 'coverage', film='reel', window={'row': 1, 'column': 2, 'height': 4, 'width': 5})
        self.assertEqual(result['first_slot'], 2)
        self.assertEqual(result['width'], 2)
        self.assertEqual(result['rows'], [{'row': 1, 'start': 1, 'end_exclusive': 2, 'hex': 'e4'}])
        self.assertEqual(self.op('film', 'rows', film='reel', first=2)['rows'], [])

    def test_film_requires_issued_map_and_compares_equal_shapes(self):
        with self.assertRaises(Missing):
            self.op('film', 'expose', film='blocked', map='absent')
        self.aligned_reel()
        self.op('film', 'expose', film='same', map='reel')
        delta = self.op('film', 'compare', left='reel', right='same')
        self.assertEqual(delta['bytes_changed'], 0)
        self.assertEqual(self.op('film', 'catalog', map='reel')['films'][1]['film'], 'same')


class TestPlainWidthRows(AlignedStationCase):
    def test_multi_row_film_whose_width_is_not_a_multiple_of_four_round_trips(self):
        sheet = {'sheet': 'odd', 'anchors': [10, 90], 'width': 3, 'height': 2,
                 'grid': [[10, 20, 30], [70, 80, 90]],
                 'groups': {'fiber': [[0, 0], [0, 1], [0, 2]], 'seal': [[1, 0], [1, 1], [1, 2]]},
                 'stamp': '0' * 64}
        card = {'map': 'odd', 'stamp': '1' * 64, 'table': [[10, 0], [20, 1], [30, 2], [70, 2], [80, 3], [90, 3]],
                'selected': ['fiber'], 'held': ['seal']}
        portable = build('odd', sheet, card)
        detail = self.op('film', 'validate', portable=portable)
        self.assertEqual(detail['shape'], [2, 3])
        self.assertEqual(detail['bytes'], 2)
        panel = self.op('viewer', 'install', panel='odd-panel', portable=portable)
        self.assertEqual(panel['rows'], [[0, 1, 2], [2, 3, 3]])
        second = self.op('viewer', 'lines', panel='odd-panel', first=1, count=1)['lines'][0]
        self.assertEqual(second['codes'], [2, 3, 3])
        self.assertEqual(self.op('viewer', 'point', panel='odd-panel', point=[1, 2])['code'], 3)
