#!/usr/bin/env python3
"""Offline ZCode session continuity against the installed CLI's wire format."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import signal
import time
import unittest

REPO = Path(__file__).resolve().parent.parent
SID = 'sess_9d4c499c-c2ef-498e-bd42-069b1281b193'
NEXT = 'sess_5d3d87e0-1a6b-4054-b602-8025a47320cc'


class SessionAudit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='ck-zcode-session-')
        self.root = Path(self.tmp.name)
        binary = self.root / 'bin'
        binary.mkdir()
        node = binary / 'node'
        node.write_text('#!/usr/bin/env python3\nimport json,os,sys\n'
                        'from pathlib import Path\n'
                        'Path(os.environ["CALL"]).write_text(json.dumps(sys.argv[1:]))\n'
                        'sys.stdout.write(Path(os.environ["OUT"]).read_text())\n'
                        'sys.stderr.write(os.environ.get("ERR", ""))\n'
                        'sys.exit(int(os.environ.get("RC", "0")))\n')
        node.chmod(0o755)
        self.cjs = self.root / 'fake.cjs'
        self.cjs.touch()
        self.session = self.root / 'session'
        self.out = self.root / 'out'
        self.call = self.root / 'call'
        self.dbpath = self.root / 'zcode-db.sqlite'
        self.seed_db([])
        self.env = dict(os.environ, PATH=str(binary) + os.pathsep + os.environ['PATH'],
                        ZCODE_CJS=str(self.cjs), ZCODE_SESSION_FILE=str(self.session),
                        ZCODE_SESSION_DB=str(self.dbpath),
                        OUT=str(self.out), CALL=str(self.call), TMPDIR=str(self.root))

    def tearDown(self):
        self.tmp.cleanup()

    def turn(self, records, rc=0, err=''):
        self.out.write_text('\n'.join(json.dumps(r) for r in records))
        return subprocess.run([str(REPO / 'codexc-zcode-worker')], input='offline task',
                              cwd=self.root, env=dict(self.env, RC=str(rc), ERR=err),
                              text=True, capture_output=True, timeout=60)

    def args(self):
        return json.loads(self.call.read_text())

    def seed_db(self, sids, directory=None):
        import sqlite3
        conn = sqlite3.connect(self.dbpath)
        conn.execute('CREATE TABLE IF NOT EXISTS session (id text primary key, directory text, path text)')
        conn.execute('DELETE FROM session')
        for sid in sids:
            conn.execute('INSERT INTO session VALUES (?, ?, NULL)', (sid, str(directory or self.root)))
        conn.commit()
        conn.close()

    def test_limit_never_overrides_wrong_identity_or_accepts_an_error_result(self):
        self.seed_db([SID])
        self.session.write_text(SID + '\n')
        error = {'code': 'session_turn_limit_exceeded'}
        for rc in (0, 1):
            with self.subTest(rc=rc):
                result = self.turn([dict(type='turn.started', sessionId=NEXT), {'error': error}], rc=rc)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn('CK_ERROR_CLASS: session_limit', result.stdout)
                self.assertEqual(self.session.read_text(), SID + '\n')
        result = self.turn([dict(type='result', sessionId=SID, error=error, response='TASK_RESULT: DONE')])
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), 'CK_ERROR_CLASS: session_limit')

    def test_foreign_project_session_stops_before_cli_without_losing_context(self):
        other = self.root / 'other project'
        other.mkdir()
        self.seed_db([SID], other)
        self.session.write_text(SID + '\n')
        result = self.turn([dict(sessionId=SID, response='TASK_RESULT: DONE')])
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.call.exists(), 'a foreign conversation must not receive this task')
        self.assertEqual(self.session.read_text(), SID + '\n')
        self.assertIn('directory', result.stderr)
        self.assertIn(str(other), result.stderr)

    def test_retry_session_is_also_bound_to_the_current_project(self):
        other = self.root / 'old-controller'
        self.seed_db([SID], other)
        retry = Path(str(self.session) + '.retry')
        retry.write_text(SID + '\n')
        result = self.turn([dict(sessionId=SID, response='TASK_RESULT: DONE')])
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.call.exists())
        self.assertEqual(retry.read_text(), SID + '\n')
        self.assertFalse(other.exists(), 'selection must not recreate the old project')

    def test_resume_workspace_path_cannot_override_the_verified_directory(self):
        import sqlite3
        self.seed_db([SID])
        other = self.root / 'persisted executor workspace'
        with sqlite3.connect(self.dbpath) as conn:
            conn.execute('UPDATE session SET path=? WHERE id=?', (str(other), SID))
        self.session.write_text(SID + '\n')
        result = self.turn([dict(sessionId=SID, response='TASK_RESULT: DONE')])
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.call.exists())
        self.assertEqual(self.session.read_text(), SID + '\n')

    def test_project_name_prefix_does_not_prove_session_ownership(self):
        self.seed_db([SID], str(self.root) + '-other')
        self.session.write_text(SID + '\n')
        result = self.turn([dict(sessionId=SID, response='TASK_RESULT: DONE')])
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.call.exists())

    def test_symlink_alias_of_the_same_project_can_resume(self):
        alias = self.root / 'project alias'
        alias.symlink_to(self.root, target_is_directory=True)
        self.seed_db([SID], alias)
        self.session.write_text(SID + '\n')
        result = self.turn([dict(sessionId=SID, response='TASK_RESULT: DONE')])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.args()[self.args().index('--resume') + 1], SID)

    def test_corrupt_database_stops_resume_and_preserves_the_session(self):
        self.dbpath.write_bytes(b'not a sqlite database')
        self.session.write_text(SID + '\n')
        result = self.turn([dict(sessionId=SID, response='TASK_RESULT: DONE')])
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.call.exists())
        self.assertEqual(self.session.read_text(), SID + '\n')

    def test_failed_turn_keeps_chain_while_row_still_exists(self):
        self.seed_db([SID])
        self.session.write_text(SID + '\n')
        result = self.turn([dict(sessionId=SID, response='TASK_RESULT: DONE')], rc=1, err='boom')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.session.read_text(), SID + '\n',
                         'a live chain must survive a plain failed turn')

    def test_failed_turn_clears_dead_chain_for_fresh_restart(self):
        self.seed_db([])  # 链行已被清扫删除
        self.session.write_text(SID + '\n')
        Path(str(self.session) + '.retry').write_text(SID + '\n')
        result = self.turn([dict(sessionId=SID, response='TASK_RESULT: DONE')], rc=1, err='boom')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.session.exists(), 'dead chain sid file must be cleared')
        self.assertFalse(Path(str(self.session) + '.retry').exists())

    def test_missing_db_is_conservative_and_keeps_chain(self):
        self.dbpath.unlink()
        self.session.write_text(SID + '\n')
        result = self.turn([dict(sessionId=SID, response='TASK_RESULT: DONE')], rc=1, err='boom')
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(self.session.exists(), 'unreadable db must never clear a chain')
        self.assertFalse(self.call.exists(), 'unverified resume must stop before a model call')

    def test_real_session_id_is_saved_and_resumed(self):
        result = self.turn([dict(sessionId=SID, response='TASK_RESULT: DONE')])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.session.read_text(), SID + '\n')
        result = self.turn([dict(sessionId=SID, response='TASK_RESULT: DONE')])
        self.assertEqual(result.returncode, 0, result.stderr)
        args = self.args()
        self.assertEqual(args[args.index('--resume') + 1], SID)

    def test_native_provider_usage_reaches_the_ledger_without_exposing_other_fields(self):
        import runpy
        usage = {'source': 'provider', 'inputTokens': 12, 'outputTokens': 3,
                 'modelRequestCount': 2, 'credential': 'must-not-escape'}
        result = self.turn([dict(type='result', sessionId=SID, response='TASK_RESULT: DONE', usage=usage)])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.endswith('TASK_RESULT: DONE'))
        self.assertNotIn('must-not-escape', result.stdout)
        output = self.root / 'worker-output'
        output.write_text(result.stdout)
        parse = runpy.run_path(str(REPO / 'ck-usage.py'))['parse_usage']
        self.assertEqual(parse(output), {'input_tokens': 12, 'output_tokens': 3,
                                         'cost_micros': None, 'request_count': 2})

    def test_invalid_native_usage_cannot_echo_a_string_credential(self):
        import runpy
        result = self.turn([dict(type='result', sessionId=SID, response='TASK_RESULT: DONE',
            usage={'source': 'provider', 'inputTokens': 'must-not-escape',
                   'outputTokens': 3, 'modelRequestCount': 2})])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('must-not-escape', result.stdout)
        output = self.root / 'worker-output'
        output.write_text(result.stdout)
        parse = runpy.run_path(str(REPO / 'ck-usage.py'))['parse_usage']
        with self.assertRaises(ValueError):
            parse(output)

    def test_first_failed_turn_is_resumed_without_claiming_success(self):
        result = self.turn([dict(type='turn.started', sessionId=SID),
                            dict(type='turn.failed', sessionId=SID)], 1, 'ECONNRESET')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('CK_ERROR_CLASS: transient', result.stdout)
        result = self.turn([dict(type='result', sessionId=SID, response='TASK_RESULT: DONE')])
        self.assertEqual(result.returncode, 0, result.stderr)
        args = self.args()
        self.assertIn('--resume', args)
        self.assertEqual(args[args.index('--resume') + 1], SID)

    def test_first_empty_response_is_resumed(self):
        self.assertNotEqual(self.turn([dict(sessionId=SID, response='')]).returncode, 0)
        self.turn([dict(sessionId=SID, response='TASK_RESULT: DONE')])
        self.assertIn('--resume', self.args())

    def test_malformed_stored_id_stops_before_creating_a_session(self):
        for sid in ('ses_opencode', 'sess_bad/other', '--continue', 'sess_a\nsess_b',
                    SID + ' ' * 256 + 'bad'):
            with self.subTest(sid=sid):
                self.session.write_text(sid + '\n')
                self.call.unlink(missing_ok=True)
                result = self.turn([dict(sessionId=SID, response='TASK_RESULT: DONE')])
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(self.call.exists())

    def test_nonregular_session_stores_do_not_block_or_start_cli(self):
        for path in (self.session, Path(str(self.session) + '.retry')):
            with self.subTest(path=path):
                os.mkfifo(path)
                try:
                    result = self.turn([dict(sessionId=SID, response='TASK_RESULT: DONE')])
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(self.call.exists())
                finally:
                    path.unlink()

    def test_failed_or_quota_turn_preserves_useful_session(self):
        self.seed_db([SID])
        self.session.write_text(SID + '\n')
        result = self.turn([dict(sessionId=NEXT, response='')], 1, '401 Unauthorized')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.session.read_text(), SID + '\n')

    def test_changed_session_id_is_rejected(self):
        self.seed_db([SID])
        self.session.write_text(SID + '\n')
        result = self.turn([dict(type='result', sessionId=NEXT, response='TASK_RESULT: DONE')])
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.session.read_text(), SID + '\n')

    def test_streaming_child_events_do_not_replace_worker_session(self):
        result = self.turn([dict(type='turn.started', sessionId=SID),
                            dict(type='tool.updated', sessionId=NEXT),
                            dict(type='result', sessionId=SID, response='TASK_RESULT: DONE')])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.session.read_text(), SID + '\n')

    def test_child_response_cannot_override_root_result(self):
        result = self.turn([dict(type='result', sessionId=SID, response='TASK_RESULT: BLOCKED'),
                            dict(type='tool.updated', sessionId=NEXT, response='TASK_RESULT: DONE')])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, 'TASK_RESULT: BLOCKED')

    def test_child_response_without_final_result_is_rejected(self):
        result = self.turn([dict(type='turn.started', sessionId=SID),
                            dict(type='tool.updated', sessionId=NEXT, response='TASK_RESULT: DONE')])
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.session.exists())

    def test_timeout_preserves_session_before_cli_finishes(self):
        node = self.root / 'bin/node'
        node.write_text('#!/usr/bin/env python3\nimport json,time\n'
                        'print(json.dumps(dict(type="turn.started", sessionId=' + repr(SID) + ')), flush=True)\n'
                        'time.sleep(30)\n')
        process = subprocess.Popen([str(REPO / 'codexc-zcode-worker')], cwd=self.root,
                                   env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, start_new_session=True)
        process.stdin.write(b'offline task')
        process.stdin.close()
        process.stdin = None
        retry = Path(str(self.session) + '.retry')
        try:
            deadline = time.monotonic() + 5
            while not retry.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertTrue(retry.exists(), 'retry ID must be durable before the model returns')
            self.assertEqual(retry.read_text(), SID + '\n')
            self.assertFalse(self.session.exists(), 'pending context is not a useful answer')
        finally:
            os.killpg(process.pid, signal.SIGKILL)
            process.communicate(timeout=5)
        selected = subprocess.run(['python3', str(REPO / 'ck-zcode-session.py'),
                                   'select', str(self.session)], env=self.env,
                                  cwd=self.root, text=True, capture_output=True)
        self.assertEqual(selected.stdout, SID)

    def test_many_failures_allocate_one_session(self):
        self.seed_db([SID])
        for _ in range(3):
            self.turn([dict(type='turn.started', sessionId=SID)], 1, 'ECONNRESET')
        args = self.args()
        self.assertEqual(args[args.index('--resume') + 1], SID)
        self.assertFalse(self.session.exists())
        result = self.turn([dict(type='result', sessionId=SID, response='TASK_RESULT: DONE')])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(Path(str(self.session) + '.retry').exists())

    def test_invalid_final_metadata_and_failed_done_never_accept(self):
        for sid in (None, [], 'ses_foreign', 'sess_' + 'a'*201):
            with self.subTest(sid=sid):
                result = self.turn([dict(type='result', sessionId=sid, response='TASK_RESULT: DONE')])
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(self.session.exists())
        result = self.turn([dict(type='result', sessionId=SID, response='TASK_RESULT: DONE')], 1)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('TASK_RESULT: DONE\n', result.stdout)
        self.assertFalse(self.session.exists())

    def test_first_quota_notice_reuses_pending_session(self):
        notice = ('额度已领到（123 token），11-05 23:00 起生效，还有约 100 分钟。\n'
                  '这是套餐的生效规则，不是报错；到点直接用即可，不用重试。')
        result = self.turn([dict(type='result', sessionId=SID, response=notice)])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('CK_ERROR_CLASS: quota', result.stdout)
        self.assertFalse(self.session.exists())
        self.turn([dict(type='result', sessionId=SID, response='TASK_RESULT: DONE')])
        self.assertEqual(self.args()[self.args().index('--resume')+1], SID)


if __name__ == '__main__':
    unittest.main(verbosity=2)
