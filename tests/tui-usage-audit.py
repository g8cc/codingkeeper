#!/usr/bin/env python3
"""Native TUI accounting and admission; private transcripts, no provider calls."""
import importlib.util
from contextlib import closing
import json
import os
from pathlib import Path
import shlex
import sqlite3
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class TuiUsageAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('ck_tui_usage_audit', ROOT / 'ck-usage.py')
        cls.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.m)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='ck-tui-usage-')
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name).resolve()
        (self.project / '.codingkeeper').mkdir()
        self.rollout = self.project / 'rollout.jsonl'
        self.rollout.write_text('')
        self.output = self.project / '.codingkeeper/output'
        self.env = {key: value for key, value in os.environ.items()
                    if not key.startswith(('CODEXC_', 'CODEX_', 'CK_', 'TMUX', 'CLAUDE_', 'PI_', 'OPENCODE_'))}
        self.env.update(HOME=str(self.project / 'home'), CODEXC_ACTIVE_WINDOW='',
                        CODEXC_LOOP_LIB_ONLY='1', CODEXC_REQUIRE_GATE='0', CODEXC_NOTIFY='0',
                        CODEXC_BANNER='0', CODEXC_LOOP_NOTIFY='0')

    def write(self, rows):
        self.rollout.write_text(''.join(json.dumps(row) + '\n' for row in rows))

    def append(self, rows):
        with self.rollout.open('a') as stream:
            for row in rows:
                stream.write(json.dumps(row) + '\n')

    def tc(self, inputs, outputs, last=1):
        return {'type': 'event_msg', 'payload': {'type': 'token_count', 'info': {
            'total_token_usage': {'input_tokens': inputs, 'output_tokens': outputs},
            'last_token_usage': {'input_tokens': last, 'output_tokens': last}}}}

    def finish_native(self, tool, rows, initial=None, source=None):
        self.write(initial or [])
        native = self.m.snapshot_native(tool, str(self.rollout), self.rollout.stat().st_size)
        attempt = self.m.begin(self.project, 'worker', tool, 'leaf-tui', native=native)
        self.append(rows)
        return self.m.finish_native(attempt, source or str(self.rollout), 'success', 0)

    def test_codex_cumulative_delta_skips_repeated_heartbeats_and_previous_turn(self):
        row = self.finish_native('codex', [self.tc(1030, 106, 2), self.tc(1030, 106, 2),
                                           self.tc(1050, 110, 20)], initial=[self.tc(1000, 100)])
        self.assertEqual((row['input_tokens'], row['output_tokens']), (50, 10))
        self.assertEqual(row['request_count'], 2)
        self.assertIsNone(row['cost_micros'])
        self.assertEqual(row['cost_status'], 'unknown')

    def test_codex_response_ids_count_once_and_do_not_add_token_count_again(self):
        event = {'type': 'token_usage_record', 'payload': {
            'response_id': 'response-1', 'usage': {'input_tokens': 8, 'output_tokens': 3}}}
        row = self.finish_native('codex', [event, event, self.tc(1008, 103, 8)],
                                 initial=[self.tc(1000, 100)])
        self.assertEqual((row['input_tokens'], row['output_tokens'], row['request_count']), (8, 3, 1))

    def test_claude_and_pi_native_assistant_messages_count_all_model_responses(self):
        fixtures = {
            'claude': [
                {'type': 'assistant', 'isSidechain': True, 'message': {
                    'id': 'side', 'usage': {'input_tokens': 9000, 'output_tokens': 9000}}},
                {'type': 'assistant', 'message': {'id': 'a', 'usage': {
                    'input_tokens': 4, 'output_tokens': 2}}},
                {'type': 'assistant', 'message': {'id': 'b', 'usage': {
                    'input_tokens': 7, 'output_tokens': 3}}}],
            'pi': [
                {'type': 'message', 'id': 'a', 'message': {'role': 'assistant', 'usage': {
                    'input': 4, 'output': 2, 'cost': {'total': 0.000002}}}},
                {'type': 'message', 'id': 'b', 'message': {'role': 'assistant', 'usage': {
                    'input': 7, 'output': 3, 'cost': {'total': 0.000003}}}}],
        }
        for tool, records in fixtures.items():
            with self.subTest(tool=tool):
                row = self.finish_native(tool, records)
                self.assertEqual((row['input_tokens'], row['output_tokens'], row['request_count']), (11, 5, 2))
                self.assertEqual(row['cost_micros'], None if tool == 'claude' else 5)

    def test_opencode_sqlite_cursor_excludes_history_and_other_session(self):
        database = self.project / 'opencode.db'
        with closing(sqlite3.connect(database)) as con, con:
            con.execute('CREATE TABLE session_message (id TEXT, session_id TEXT, type TEXT, seq INTEGER, data TEXT)')
            old = json.dumps({'tokens': {'input': 900, 'output': 900}, 'cost': 1})
            con.execute('INSERT INTO session_message VALUES (?,?,?,?,?)', ('old','owned','assistant',1,old))
        native = self.m.snapshot_native('opencode', 'owned', 1, database=str(database))
        attempt = self.m.begin(self.project, 'worker', 'opencode', 'leaf-oc', native=native)
        with closing(sqlite3.connect(database)) as con, con:
            for sid, seq in [('owned', 2), ('owned', 3), ('other', 4)]:
                data = json.dumps({'tokens': {'input': 6, 'output': 2}, 'cost': 0.000004})
                con.execute('INSERT INTO session_message VALUES (?,?,?,?,?)', (sid+str(seq),sid,'assistant',seq,data))
        row = self.m.finish_native(attempt, 'owned', 'success', 0)
        self.assertEqual((row['input_tokens'], row['output_tokens'], row['cost_micros'], row['request_count']),
                         (12, 4, 8, 2))

    def test_changed_session_and_replaced_transcript_remain_unknown(self):
        other = self.project / 'other.jsonl'
        other.write_text(json.dumps({'usage': {'input_tokens': 999, 'output_tokens': 999}}) + '\n')
        row = self.finish_native('codex', [self.tc(20, 3)], source=str(other))
        self.assertIsNone(row['input_tokens'])
        native = self.m.snapshot_native('codex', str(self.rollout), self.rollout.stat().st_size)
        attempt = self.m.begin(self.project, 'worker', 'codex', 'replaced', native=native)
        replacement = self.project / 'replacement'
        replacement.write_text(json.dumps(self.tc(9999, 9999)) + '\n')
        os.replace(replacement, self.rollout)
        row = self.m.finish_native(attempt, str(self.rollout), 'success', 0)
        self.assertIsNone(row['input_tokens'])

    def test_decreased_cumulative_counter_and_conflicting_response_are_unknown(self):
        response = {'type': 'token_usage_record', 'payload': {
            'response_id': 'one', 'usage': {'input_tokens': 4, 'output_tokens': 2}}}
        changed = json.loads(json.dumps(response))
        changed['payload']['usage']['output_tokens'] = 3
        for records in ([self.tc(900, 99)], [response, changed]):
            with self.subTest(records=records):
                row = self.finish_native('codex', records, initial=[self.tc(1000, 100)])
                self.assertEqual(row['usage_status'], 'invalid')
                self.assertIsNone(row['input_tokens'])
                self.assertIsNone(row['cost_micros'])

    def test_partial_final_record_is_not_counted_and_missing_usage_stays_unknown(self):
        native = self.m.snapshot_native('codex', str(self.rollout), 0)
        attempt = self.m.begin(self.project, 'worker', 'codex', 'partial', native=native)
        with self.rollout.open('a') as stream:
            stream.write('{"type":"token_usage_record","payload":')
        row = self.m.finish_native(attempt, str(self.rollout), 'timeout', 124)
        self.assertEqual((row['input_tokens'], row['cost_micros'], row['request_count']), (None, None, 1))
        self.assertEqual(row['status'], 'timeout')

    def shell(self, body):
        script = ('source ' + shlex.quote(str(ROOT / 'codexc-loop')) + '\n'
                  'ck_run_check() { return 0; }\nrequire_gate_check() { return 0; }\n'
                  'pane="%1"\nfind_rollout() { printf "%s" "$PWD/rollout.jsonl"; }\n'
                  'feed_msg() { printf sent >> sent; }\n' + body)
        result = subprocess.run(['/bin/bash', '-c', script, str(ROOT / 'codexc-loop')], cwd=self.project, env=self.env,
                                text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def test_tui_budget_denial_happens_before_any_keyboard_write(self):
        (self.project / '.codingkeeper/usage-budget.json').write_text('{"max_requests":0}')
        self.assertEqual(self.shell('feed_turn "private task"; printf "rc=%s" "$?"'), 'rc=1')
        self.assertFalse((self.project / 'sent').exists())
        self.assertTrue((self.project / '.codingkeeper/loop.halt').is_file())

    def test_cleanup_settles_interrupted_turn_after_driver_local_pane_is_gone(self):
        self.shell("""
start() { local pane="%1"; feed_turn "interrupted task"; }
start || exit 1
unset pane
loop_cleanup() { :; }
tui_loop_cleanup
""")
        rows = [json.loads(line) for line in (self.project / '.codingkeeper/usage.jsonl').read_text().splitlines()]
        self.assertEqual([row['status'] for row in rows], ['interrupted'])
        self.assertEqual(list((self.project / '.codingkeeper/usage-attempts').iterdir()), [])

    def test_feed_failure_is_settled_once_and_dry_run_never_reserves(self):
        self.shell("""
feed_msg() { return 1; }
feed_turn "delivery failure"; result=$?
[ "$result" = 1 ] || exit 1
tui_usage_finish failed 1
CODEXC_LOOP_DRY=1
feed_msg() { return 0; }
feed_turn "dry task"
""")
        rows = [json.loads(line) for line in (self.project / '.codingkeeper/usage.jsonl').read_text().splitlines()]
        self.assertEqual([row['status'] for row in rows], ['failed'])
        self.assertEqual(list((self.project / '.codingkeeper/usage-attempts').iterdir()), [])

    def test_tui_feed_and_finish_record_leaf_repair_and_only_new_native_usage(self):
        self.write([self.tc(500, 100)])
        self.shell('''
CODEXC_LEAF_EVIDENCE_DIR="$PWD/.codingkeeper/evidence/owned-leaf"
feed_turn "private task" repair || exit 1
printf '%s\n' '{"type":"token_usage_record","payload":{"response_id":"new-response","usage":{"input_tokens":9,"output_tokens":4}}}' >> rollout.jsonl
tui_usage_finish success 0
''')
        rows = [json.loads(line) for line in (self.project / '.codingkeeper/usage.jsonl').read_text().splitlines()]
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]['leaf_id'], rows[0]['phase'], rows[0]['input_tokens'], rows[0]['output_tokens']),
                         ('owned-leaf', 'repair', 9, 4))
        self.assertNotIn('private task', json.dumps(rows))
        self.assertEqual(list((self.project / '.codingkeeper/usage-attempts').iterdir()), [])


    def test_managed_codex_first_feed_waits_for_exact_session_and_usage_watermark(self):
        older = {'type': 'token_usage_record', 'payload': {
            'response_id': 'older', 'usage': {'input_tokens': 900, 'output_tokens': 90}}}
        self.write([older])
        self.env['CODEXC_TOOL'] = 'codex'
        result = self.shell(r'''
CK_SESSION_BINDING_SCRIPT=/fixture/ck-session.py
CK_PROVIDER_GENERATION=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
CODEXC_NATIVE_READY_TIMEOUT=2
find_rollout() {
  find_calls=0
  [ ! -f find-calls ] || find_calls="$(cat find-calls)"
  find_calls=$((find_calls + 1))
  printf '%s' "$find_calls" > find-calls
  if [ "$find_calls" -ge 2 ]; then printf '%s' "$PWD/rollout.jsonl"; fi
}
sleep() { :; }
feed_msg() {
  printf sent > sent
  printf '%s\n' '{"type":"token_usage_record","payload":{"response_id":"current","usage":{"input_tokens":8,"output_tokens":3}}}' >> rollout.jsonl
}
feed_turn 'private task' worker || exit $?
tui_usage_finish success 0 || exit $?
printf 'find_calls=%s' "$(cat find-calls)"
''')
        self.assertIn('find_calls=3', result)
        self.assertTrue((self.project / 'sent').exists())
        rows = [json.loads(line) for line in
                (self.project / '.codingkeeper/usage.jsonl').read_text().splitlines()]
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]['input_tokens'], rows[0]['output_tokens'], rows[0]['request_count']),
                         (8, 3, 1))
        self.assertEqual(rows[0]['native']['source'], str(self.rollout))
        self.assertGreater(rows[0]['native']['cursor'], 0)

    def test_managed_codex_binding_timeout_does_not_send_or_reserve_request(self):
        self.env['CODEXC_TOOL'] = 'codex'
        result = self.shell(r'''
CK_SESSION_BINDING_SCRIPT=/fixture/ck-session.py
CK_PROVIDER_GENERATION=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb
CODEXC_NATIVE_READY_TIMEOUT=0
find_rollout() { :; }
sleep() { :; }
feed_msg() { printf sent > sent; }
feed_turn 'private task' worker
printf 'rc=%s' "$?"
''')
        self.assertEqual(result, 'rc=1')
        self.assertFalse((self.project / 'sent').exists())
        self.assertFalse((self.project / '.codingkeeper/usage.jsonl').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
