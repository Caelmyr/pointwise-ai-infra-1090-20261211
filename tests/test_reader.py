from chromareel.store import Store
from chromareel.wire import Conflict, Invalid, digest
from support import AlignedStationCase


class TestReader(AlignedStationCase):
    def test_receipt_persists_absolute_codes_and_coordinates_on_reopen(self):
        panel = self.install()
        record = self.op('reader', 'collect', panel='panel', group='middle', pickup='job')
        self.assertEqual(record['codes'], [2, 1])
        self.assertEqual(record['points'], [[1, 1], [1, 2]])
        self.assertEqual(record['panel_stamp'], panel['stamp'])
        self.store = Store(self.store.root)
        self.assertEqual(self.op('reader', 'show', pickup='job'), record)
        self.assertEqual(self.op('reader', 'collect', panel='panel', group='middle', pickup='job'), record)
        self.assertTrue(self.op('reader', 'recheck', pickup='job', panel='panel')['compatible'])

    def test_held_group_can_be_seen_but_cannot_receive_receipt(self):
        self.install(selected=('edges',))
        view = self.op('reader', 'inspect', panel='panel', group='middle')
        self.assertEqual(view['state'], 'held')
        self.assertEqual(view['codes'], [2, 1])
        with self.assertRaisesRegex(Invalid, 'held'):
            self.op('reader', 'collect', panel='panel', group='middle', pickup='held')
        self.assertEqual(self.op('reader', 'catalog')['receipts'], [])
        self.assertEqual(self.op('reader', 'scope', panel='panel')['available'], ['edges'])

    def test_selected_group_is_refused_if_observations_merge(self):
        original = self.aligned_reel()
        original['body']['payload'] = '1be8'
        original['stamp'] = digest(original['body'])
        self.op('viewer', 'install', panel='panel', portable=original)
        view = self.op('reader', 'inspect', panel='panel', group='middle')
        self.assertEqual(view['codes'], [2, 2])
        self.assertEqual(view['repeat_codes'], [2])
        with self.assertRaisesRegex(Invalid, 'indistinguishable'):
            self.op('reader', 'collect', panel='panel', group='middle', pickup='job')

    def test_pickup_cannot_be_reassigned_to_other_scope(self):
        self.aligned_panel()
        a = self.op('reader', 'collect', panel='panel', group='middle', pickup='job')
        with self.assertRaises(Conflict):
            self.op('reader', 'collect', panel='panel', group='edges', pickup='job')
        self.assertEqual(self.op('reader', 'show', pickup='job'), a)
        self.assertEqual(self.op('reader', 'uncollected', panel='panel')['available'], ['edges'])

    def test_receipt_recheck_uses_mounted_panel_fingerprint(self):
        self.aligned_panel()
        self.op('reader', 'collect', panel='panel', group='middle', pickup='job')
        same_film = self.op('film', 'export', film='reel')
        self.op('viewer', 'install', panel='other', portable=same_film)
        stale = self.op('reader', 'recheck', pickup='job', panel='other')
        self.assertFalse(stale['compatible'])
        self.assertEqual(stale['differences'], [])
        self.assertEqual(self.op('reader', 'uptake', panel='other')['groups'][1]['receipts'], [])

    def test_ledger_groups_and_paginates_by_receipt_id(self):
        self.aligned_panel()
        self.op('reader', 'collect', panel='panel', group='middle', pickup='later')
        self.op('reader', 'collect', panel='panel', group='edges', pickup='earlier')
        first = self.op('reader', 'catalog', limit=1)
        self.assertEqual(first['receipts'][0]['pickup'], 'earlier')
        self.assertEqual(first['next_after'], 'earlier')
        second = self.op('reader', 'catalog', limit=1, after=first['next_after'])
        self.assertEqual(second['receipts'][0]['pickup'], 'later')
        self.assertIsNone(second['next_after'])
        ledger = self.op('reader', 'ledger', pickups=['earlier', 'later'])
        self.assertEqual([row['code_counts'] for row in ledger['groups']], [[1, 0, 0, 1], [0, 1, 1, 0]])

    def test_comparison_and_point_trace_use_declared_point_order(self):
        self.aligned_panel()
        self.op('reader', 'collect', panel='panel', group='middle', pickup='left')
        self.op('reader', 'collect', panel='panel', group='middle', pickup='right')
        delta = self.op('reader', 'compare', left='left', right='right')
        self.assertTrue(delta['same_film'])
        self.assertEqual(delta['differences'], [])
        trace = self.op('reader', 'point-trace', panel='panel', point=[1, 2])
        self.assertEqual(trace['groups'], [{'group': 'middle', 'position_in_group': 1, 'selected': True, 'code': 1}])
