import io
import json
import os
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from pathlib import Path

from chromareel.__main__ import main
from chromareel.http import StationServer
from chromareel.rehearsal import normal_sheet
from chromareel.store import Store
from chromareel.wire import Conflict, Invalid, decode
from support import StationCase

ROOT = Path(__file__).resolve().parents[1]


class TestEntry(StationCase):
    def cli(self, *args, data=None):
        return subprocess.run([sys.executable, '-m', 'chromareel', '--state', str(self.store.root), *args],
                              input=data, capture_output=True, text=True, cwd=ROOT, check=False,
                              env={**os.environ, 'PYTHONPATH': str(ROOT / 'src')})

    def call_cli(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            status = main(['--state', str(self.store.root), *args])
        return status, stdout.getvalue(), stderr.getvalue()

    def test_cli_demo_persists_reel_and_receipt_for_next_process(self):
        result = self.cli('demo', '--name', 'check')
        self.assertEqual(result.returncode, 0, result.stderr)
        demo = json.loads(result.stdout)
        self.assertEqual(demo['rows'], [[0, 1, 2, 3], [3, 2, 1, 0]])
        saved = self.cli('reader', 'show', '-', data='{"pickup":"check"}')
        self.assertEqual(saved.returncode, 0, saved.stderr)
        self.assertEqual(json.loads(saved.stdout), demo['receipt'])

    def test_cli_failure_for_unknown_palette_is_structured(self):
        status, stdout, stderr = self.call_cli('film', 'expose', '{"film":"reel","map":"missing"}')
        self.assertEqual(status, 2)
        self.assertFalse(stdout)
        self.assertIn('missing was not found', json.loads(stderr)['error'])
        self.assertEqual(self.store.keys('films'), [])

    def test_http_supports_health_commands_and_conflict_responses(self):
        with StationServer(('127.0.0.1', 0), self.store) as service:
            thread = threading.Thread(target=service.serve_forever, kwargs={'poll_interval': 0.01})
            thread.start()
            connection = HTTPConnection(*service.server_address, timeout=1.0)

            def query(method, path, body=None):
                connection.request(method, path, body=None if body is None else json.dumps(body))
                response = connection.getresponse()
                return response.status, json.loads(response.read())

            try:
                self.assertEqual(query('GET', '/healthz'), (200, {'status': 'ok'}))
                status, created = query('POST', '/v1/sheet/define', normal_sheet('http'))
                self.assertEqual(status, 200)
                self.assertEqual(created, self.op('sheet', 'show', sheet='http'))
                diff = normal_sheet('http')
                diff['anchors'] = [30, 178]
                self.assertEqual(query('POST', '/v1/sheet/define', diff)[0], 409)
                self.assertEqual(query('POST', '/v1/sheet/show', {'sheet': 'absent'})[0], 404)
                self.assertEqual(query('POST', '/v1/sheet/show', {'sheet': True})[0], 400)
                self.assertEqual(query('GET', '/bad')[0], 404)
            finally:
                connection.close()
                service.shutdown()
                thread.join(timeout=1.0)
            self.assertFalse(thread.is_alive())

    def test_publish_commits_only_one_concurrent_revision(self):
        gate = threading.Barrier(4)

        def create(version):
            store = Store(self.store.root)
            gate.wait(timeout=2)
            try:
                return ('saved', store.publish('race', 'reel', {'value': version}))
            except Conflict:
                return ('conflict', version)

        with ThreadPoolExecutor(max_workers=4) as workers:
            results = list(workers.map(create, [1, 2, 1, 2]))
        winner = self.store.get('race', 'reel')
        self.assertEqual([value for state, value in results if state == 'saved'], [winner, winner])
        self.assertEqual(len([state for state, _value in results if state == 'conflict']), 2)
        self.assertEqual([path.name for path in (self.store.root / 'race').iterdir()], ['reel.json'])

    def test_duplicate_keys_and_non_finite_inputs_are_rejected(self):
        for source in ('{"sheet":"a","sheet":"b"}', '{"area":NaN}', b'\xff'):
            with self.subTest(source=source), self.assertRaises(Invalid):
                decode(source)
        self.assertEqual(decode('{"sheet":"a","area":4}'), {'sheet': 'a', 'area': 4})

    def test_fault_replay_rejects_corruption_leaving_reference_collectible(self):
        status, stdout, stderr = self.call_cli('fault-replay', '--seed', '17', '--repeat', '6')
        self.assertEqual(status, 0, stderr)
        payload = json.loads(stdout)
        self.assertEqual(payload, {'attempts': 6, 'rejected': 6, 'accepted_unbroken_groups': ['edges', 'middle']})
        self.assertEqual(self.store.keys('panels'), ['fault-reference'])


class TestDeliveryEntry(TestEntry):
    def test_cli_deliver_persists_receipt_and_recheck_for_a_new_process(self):
        groups = [{'group': 'fiber', 'points': [[0, 0], [0, 1], [0, 2]]},
                  {'group': 'seal', 'points': [[1, 0], [1, 1], [1, 2]]}]
        self.op('sheet', 'define', sheet='field', anchors=[10, 90],
                grid=[[10, 20, 30], [70, 80, 90]], groups=groups)
        self.op('exposure', 'start', run='field', sheet='field', tiles=['fiber', 'seal'])
        self.op('exposure', 'send', run='field', tile='fiber', samples=[
            {'intensity': value, 'area': area} for value, area in ((10, 40), (20, 30), (30, 20))])
        self.op('exposure', 'send', run='field', tile='seal', samples=[
            {'intensity': value, 'area': area} for value, area in ((70, 2), (80, 1), (90, 1))])
        self.op('exposure', 'finish', run='field')
        delivered = self.cli('palette', 'deliver', '{"run":"field","groups":["seal","fiber"]}')
        self.assertEqual(delivered.returncode, 0, delivered.stderr)
        result = json.loads(delivered.stdout)
        self.assertEqual(result['selected'], ['fiber'])
        saved = self.cli('reader', 'show', '{"pickup":"fiber"}')
        self.assertEqual(json.loads(saved.stdout)['codes'], [0, 2, 3])
        checked = self.cli('reader', 'recheck', '{"pickup":"fiber","panel":"field"}')
        self.assertTrue(json.loads(checked.stdout)['compatible'])
