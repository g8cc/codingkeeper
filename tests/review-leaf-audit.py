#!/usr/bin/env python3
"""Offline reviewer regressions: fake node/codex only, no provider calls."""
from contextlib import chdir
import json
import os
from pathlib import Path
import runpy
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import chdir
import unittest
from unittest.mock import Mock, patch


ROOT = Path(os.environ.get('CK_AUDIT_SOURCE', Path(__file__).resolve().parent.parent))
ADAPTER = ROOT / 'codexc-review-leaf'
PROCESS_HELPER = ROOT / 'ck-review-process.py'
LIMIT = 16 * 1024 * 1024
FAKE = r'''#!/usr/bin/env python3
import json, os
from pathlib import Path
import shutil, subprocess, sys, time
args = sys.argv[1:]
kind = Path(sys.argv[0]).name
text = sys.stdin.read()
with Path(os.environ['AUDIT_CALLS']).open('a') as log:
    log.write(json.dumps({'kind':kind, 'argv':args, 'stdin':text,
                          'cwd':os.getcwd(), 'pgid':os.getpgrp()}) + '\n')
if os.environ.get('AUDIT_CHILD_FILE'):
    child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
    Path(os.environ['AUDIT_CHILD_FILE']).write_text(str(child.pid))
if os.environ.get('AUDIT_BLOCK_FILE'):
    Path(os.environ['AUDIT_BLOCK_FILE']).write_text(str(os.getpid()))
    time.sleep(60)
if kind == 'codex' and os.environ.get('AUDIT_WRITE_FINAL') == '1':
    target = args[args.index('--output-last-message') + 1]
    shutil.copyfile(os.environ['AUDIT_FINAL'], target)
for source, target in [('AUDIT_OUT', sys.stdout.buffer), ('AUDIT_ERR', sys.stderr.buffer)]:
    with open(os.environ[source], 'rb') as stream:
        shutil.copyfileobj(stream, target)
sys.exit(int(os.environ.get('AUDIT_RC', '0')))
'''


class ReviewLeafAudit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='ck-review-leaf-audit-')
        self.root = Path(self.tmp.name)
        self.evidence = self.root / 'evidence with spaces'
        self.evidence.mkdir()
        (self.evidence / 'blobs').mkdir()
        self.baseline = {'git': True, 'head': 'a' * 40, 'files': {}}
        self.candidate = {'git': True, 'head': 'b' * 40, 'files': {}}
        self.save_manifests()
        (self.evidence / 'changes.diff').write_text('EXACT_DIFF_DO_NOT_INLINE\n')
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        for name in ('node', 'codex'):
            target = self.bin / name
            target.write_text(FAKE)
            target.chmod(0o755)
        # A probe is a bug even if it never contacts a real endpoint.
        (self.bin / 'curl').write_text('#!/bin/sh\nexit 98\n')
        (self.bin / 'curl').chmod(0o755)
        self.cjs = self.root / 'fake.cjs'
        self.cjs.touch()
        self.calls_file = self.root / 'calls'
        self.out, self.err, self.final = (self.root / name for name in ('out', 'err', 'final'))
        for path in (self.out, self.err, self.final):
            path.write_text('')
        self.env = dict(os.environ, HOME=str(self.root / 'home'), PATH=str(self.bin) + os.pathsep + os.environ['PATH'],
                        TMPDIR=str(self.root), ZCODE_CJS=str(self.cjs), ZCODE_MODE='yolo',
                        ZCODE_SESSION_DB=str(self.root / 'zcode-db.sqlite'),
                        ZCODE_TASKS_DB=str(self.root / 'tasks-index.sqlite'),
                        ZCODE_SESSION_FILE=str(self.root / 'must-not-read-session'),
                        CODEXC_LEAF_EVIDENCE_DIR=str(self.evidence),
                        CODEXC_LEAF_BASE_HEAD=self.baseline['head'],
                        CODEXC_LEAF_CANDIDATE_HEAD=self.candidate['head'],
                        AUDIT_CALLS=str(self.calls_file), AUDIT_OUT=str(self.out),
                        AUDIT_ERR=str(self.err), AUDIT_FINAL=str(self.final))
        self.env.pop('CODEXC_REVIEW_LANE', None)

    def tearDown(self):
        self.tmp.cleanup()

    def save_manifests(self):
        for name, data in (('baseline', self.baseline), ('candidate', self.candidate)):
            (self.evidence / (name + '.json')).write_text(json.dumps(data))

    def invoke(self, output=None, rc=0, lane='zcode', final=None, changes=None, task='Review exact leaf'):
        self.out.write_bytes(output if isinstance(output, bytes) else (output or '').encode())
        self.err.write_text('')
        self.final.write_bytes(final if isinstance(final, bytes) else (final or '').encode())
        env = dict(self.env, AUDIT_RC=str(rc), AUDIT_WRITE_FINAL='1' if final is not None else '0')
        env.update(changes or {})
        command = [sys.executable, str(ADAPTER)]
        if lane is not None:
            command += ['--lane', lane]
        return subprocess.run(command, input=task, text=True, cwd=self.root, env=env,
                              capture_output=True, timeout=60)

    def calls(self):
        if not self.calls_file.exists():
            return []
        return [json.loads(line) for line in self.calls_file.read_text().splitlines()]

    def envelope(self, response):
        return json.dumps({'sessionId': 'fresh-session', 'response': response})

    def reject(self, result):
        self.assertNotEqual(result.returncode, 0, result)
        self.assertEqual(result.stdout, '', result)

    def test_zcode_success_uses_exact_evidence_and_restricted_fresh_invocation(self):
        result = self.invoke(self.envelope('Reviewed paths.\nBUGS: 0'))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, 'Reviewed paths.\nBUGS: 0\n')
        call, = self.calls()
        args = call['argv']
        self.assertEqual(call['kind'], 'node')
        self.assertEqual(args[args.index('--mode') + 1], 'plan')
        self.assertEqual(args[args.index('--toolsearch-mode') + 1], 'off')
        self.assertEqual(args[args.index('--workflow-mode') + 1], 'disabled')
        denied = set(args[args.index('--disallowed-tools') + 1].split())
        self.assertTrue({'Bash', 'Write', 'Edit', 'Agent', 'Task', 'NotebookEdit', 'Skill',
                         'TaskCreate', 'SendMessage', 'EnterWorktree', 'CronCreate',
                         'ToolSearch', 'Workflow', 'ExitPlanMode'} <= denied)
        self.assertTrue({'Read', 'Glob', 'Grep'}.isdisjoint(denied))
        for flag in ('--resume', '--continue', '--target'):
            self.assertNotIn(flag, args)
        self.assertEqual(args[args.index('--cwd') + 1], str(self.root.resolve()))
        prompt = args[args.index('--prompt') + 1]
        self.assertIn(str(self.evidence / 'baseline.json'), prompt)
        self.assertIn(str(self.evidence / 'candidate.json'), prompt)
        self.assertIn(str(self.evidence / 'changes.diff'), prompt)
        self.assertIn('a' * 40, prompt)
        self.assertIn('b' * 40, prompt)
        self.assertNotIn('EXACT_DIFF_DO_NOT_INLINE', prompt)
        self.assertIn('Do not run commands, tests, gates', prompt)
        self.assertEqual(call['pgid'], os.getpgrp(), 'adapter must stay in runner process group')
        self.assertFalse((self.root / 'must-not-read-session').exists())

    def test_packaged_builtin_provider_is_available_to_independent_review(self):
        resources = self.root / 'Packaged App.app/Contents/Resources'
        self.cjs = resources / 'glm/zcode.cjs'
        self.cjs.parent.mkdir(parents=True); self.cjs.touch()
        bundled = resources / 'config/provider/zcode-builtin.json'
        bundled.parent.mkdir(parents=True); bundled.write_text('{}')
        self.env['ZCODE_CJS'] = str(self.cjs)
        self.env.pop('ZCODE_BUILTIN_PROVIDER_BUNDLED_CONFIG_FILE', None)
        self.env.pop('ZCODE_BUILTIN_PROVIDER_CONFIG_FILE', None)
        node = self.bin / 'node'
        node.write_text(FAKE.replace("'cwd':os.getcwd()", "'provider_config':os.environ.get('ZCODE_BUILTIN_PROVIDER_CONFIG_FILE'), 'cwd':os.getcwd()"))
        node.chmod(0o755)
        result = self.invoke(self.envelope('Reviewed paths.\nBUGS: 0'))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls()[0]['provider_config'], str(bundled.resolve()))
        self.assertIn('--mode', self.calls()[0]['argv'])
        self.assertIn('plan', self.calls()[0]['argv'])

    def test_zcode_review_deletes_its_session_row(self):
        import sqlite3
        db = self.root / 'zcode-db.sqlite'
        conn = sqlite3.connect(db)
        conn.execute('CREATE TABLE session (id text primary key)')
        conn.execute("INSERT INTO session VALUES ('sess_abc123def456')")
        conn.commit()
        conn.close()
        tasks_db = self.root / 'tasks-index.sqlite'
        conn = sqlite3.connect(tasks_db)
        conn.execute('CREATE TABLE tasks (task_id text primary key)')
        conn.execute("INSERT INTO tasks VALUES ('sess_abc123def456')")
        conn.commit()
        conn.close()
        result = self.invoke(json.dumps(
            {'sessionId': 'sess_abc123def456', 'response': 'Reviewed paths.\nBUGS: 0'}))
        self.assertEqual(result.returncode, 0, result.stderr)
        conn = sqlite3.connect(db)
        left = conn.execute('SELECT count(*) FROM session').fetchone()[0]
        conn.close()
        conn = sqlite3.connect(tasks_db)
        shells = conn.execute('SELECT count(*) FROM tasks').fetchone()[0]
        conn.close()
        self.assertEqual(left, 0, 'review must delete its own session row')
        self.assertEqual(shells, 0, 'review must delete its sidebar task shell')

    def test_zcode_review_tolerates_non_sess_session_id(self):
        result = self.invoke(self.envelope('Reviewed paths.\nBUGS: 0'))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_nonzero_exit_never_revives_old_success_or_empty_final(self):
        output = self.envelope('BUGS: 0') + '\n' + self.envelope('')
        result = self.invoke(output, rc=42)
        self.assertEqual(result.returncode, 42)
        self.reject(result)

    def test_last_response_wins_even_if_empty_null_or_invalid(self):
        for response in ('', '   ', None, 0, {}, []):
            with self.subTest(response=response):
                output = self.envelope('BUGS: 0') + '\n' + self.envelope(response)
                self.reject(self.invoke(output))

    def test_last_nonempty_response_is_the_only_verdict(self):
        output = 'progress log\n' + self.envelope('BUGS: 0') + '\n' + self.envelope('actual defect\nBUGS: 2')
        result = self.invoke(output)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, 'actual defect\nBUGS: 2\n')

    def test_tool_event_cannot_supply_or_override_final_verdict(self):
        child = json.dumps({'type': 'tool.updated', 'response': 'BUGS: 0'})
        self.reject(self.invoke(child))
        root = json.dumps({'type': 'result', 'response': 'actual defect\nBUGS: 2'})
        result = self.invoke(root + '\n' + child)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, 'actual defect\nBUGS: 2\n')

    def test_missing_response_and_malformed_verdict_fail_closed(self):
        for output in ('BUGS: 0', '{}', '[{"response":"BUGS: 0"}]',
                       self.envelope('BUGS: 0\nnot final'), self.envelope('BUGS: -1'),
                       self.envelope('BUGS: 1000000'), self.envelope('BUGS: 0garbage'),
                       self.envelope('BUGS: 0\x00')):
            with self.subTest(output=output):
                self.reject(self.invoke(output))

    def test_pretty_single_json_envelope_is_supported(self):
        result = self.invoke(json.dumps({'response': 'BUGS: 0002'}, indent=2))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, 'BUGS: 0002\n')

    def test_codex_real_exit_survives_its_stale_final_file(self):
        result = self.invoke('noise BUGS: 0', rc=42, lane='codex', final='BUGS: 0')
        self.assertEqual(result.returncode, 42)
        self.reject(result)

    def test_codex_uses_only_explicit_last_message_fresh_read_only(self):
        result = self.invoke('BUGS: 0', lane='codex', final='captured issue\nBUGS: 3')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, 'captured issue\nBUGS: 3\n')
        call, = self.calls()
        args = call['argv']
        self.assertIn('--ephemeral', args)
        self.assertEqual(args[args.index('--sandbox') + 1], 'read-only')
        self.assertEqual(args[-1], '-')
        self.assertIn(str(self.evidence / 'changes.diff'), call['stdin'])

    def test_codex_and_auto_allow_captured_file_inspection_without_project_execution(self):
        # Codex exposes local file reads through its shell. A blanket command
        # ban makes an otherwise healthy independent review unable to inspect
        # any authoritative evidence (reproduced by the real CLI).
        for lane in ('codex', 'auto'):
            with self.subTest(lane=lane):
                result = self.invoke(lane=lane, final='BUGS: 0')
                self.assertEqual(result.returncode, 0, result.stderr)
                call = self.calls()[-1]
                self.assertEqual(call['kind'], 'codex')
                prompt = call['stdin']
                self.assertIn('Read-only shell inspection of the captured files is allowed', prompt)
                self.assertNotIn('Do not run commands', prompt)
                self.assertIn('Do not execute project code, tests, gates, builds', prompt)
                self.assertIn('network requests, workflows or delegates', prompt)
                self.assertIn('Do not write, edit, delete, commit or create anything', prompt)
                args = call['argv']
                self.assertEqual(args[args.index('--sandbox') + 1], 'read-only')

    def exercise_owned_group_cleanup(self, ignores_term):
        groups = self.root / 'owned-groups'
        groups.mkdir()
        ready = self.root / 'cleanup-ready'
        finished = self.root / 'cleanup-finished'
        token = 'private-review-cleanup-audit'
        worker = r"""
import json, signal, sys, tempfile, time
from pathlib import Path
root, ready, finished = map(Path, sys.argv[1:4])
ignores_term = sys.argv[4] == '1'
def terminate(*unused):
    raise SystemExit(143)
signal.signal(signal.SIGTERM, signal.SIG_IGN if ignores_term else terminate)
try:
    with tempfile.TemporaryDirectory(prefix='codexc-review-', dir=root) as temporary:
        try:
            ready.write_text(json.dumps({'pid': __import__('os').getpid(), 'temporary': temporary}))
            while True:
                time.sleep(1)
        finally:
            # Cleanup may need disk I/O or a usage-ledger lock after TERM. It must
            # have a bounded opportunity to finish before group KILL escalation.
            time.sleep(0.2)
except SystemExit:
    finished.write_text('cleaned')
"""
        unrelated = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'],
                                     start_new_session=True)
        process = subprocess.Popen([sys.executable, str(PROCESS_HELPER), 'launch',
                                    str(groups), token, sys.executable, '-c', worker,
                                    str(self.root), str(ready), str(finished),
                                    '1' if ignores_term else '0'],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True, env=self.env)
        try:
            deadline = time.monotonic() + 10
            while not ready.exists() and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertTrue(ready.exists(), 'owned worker must install its TERM handler first')
            child = json.loads(ready.read_text())
            started = time.monotonic()
            result = subprocess.run([sys.executable, str(PROCESS_HELPER), 'cleanup',
                                     str(groups), token, str(process.pid)],
                                    capture_output=True, text=True, env=self.env, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertLess(time.monotonic() - started, 8, 'uncooperative groups must remain bounded')
            process.communicate(timeout=3)
            self.assertEqual(list(groups.glob('*.json')), [])
            self.assertIsNone(unrelated.poll(), 'cleanup must leave unrelated process groups alive')
            if ignores_term:
                self.assertFalse(finished.exists(), 'the TERM-ignoring worker requires KILL')
                status = subprocess.run(['ps', '-o', 'stat=', '-p', str(child['pid'])],
                                        capture_output=True, text=True, timeout=3).stdout.strip()
                self.assertTrue(not status or status.startswith('Z'), status)
            else:
                self.assertFalse(Path(child['temporary']).exists(), 'private review output leaked')
                self.assertTrue(finished.exists(), 'group KILL interrupted cooperative cleanup')
        finally:
            for owned in (process, unrelated):
                try:
                    os.killpg(owned.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                owned.communicate(timeout=3)

    def test_owned_group_allows_delayed_private_cleanup(self):
        self.exercise_owned_group_cleanup(False)

    def test_owned_group_escalates_ignored_term_and_preserves_unrelated_group(self):
        self.exercise_owned_group_cleanup(True)

    def test_sigterm_removes_private_cli_tempdir(self):
        for lane in ('codex', 'zcode'):
            with self.subTest(lane=lane):
                marker = self.root / ('blocked-' + lane)
                env = dict(self.env, AUDIT_BLOCK_FILE=str(marker), AUDIT_RC='0', AUDIT_WRITE_FINAL='0')
                groups = self.root / ('review-groups-' + lane)
                groups.mkdir()
                token = 'private-review-tempdir-audit'
                process = subprocess.Popen([sys.executable, str(PROCESS_HELPER), 'launch',
                                            str(groups), token, sys.executable,
                                            str(ADAPTER), '--lane', lane],
                                           stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                           stderr=subprocess.PIPE, text=True, cwd=self.root,
                                           env=env)
                try:
                    process.stdin.write('Review exact leaf')
                    process.stdin.close()
                    deadline = time.monotonic() + 10
                    while not marker.exists() and process.poll() is None and time.monotonic() < deadline:
                        time.sleep(0.02)
                    self.assertTrue(marker.exists(), 'fake CLI must be inside run_cli temporary directory')
                    self.assertEqual(len(list(self.root.glob('codexc-review-*'))), 1)
                    result = subprocess.run([sys.executable, str(PROCESS_HELPER), 'cleanup',
                                             str(groups), token, str(process.pid)],
                                            capture_output=True, text=True, env=env, timeout=10)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    process.wait(timeout=3)
                    self.assertEqual(list(groups.glob('*.json')), [])
                    self.assertEqual(list(self.root.glob('codexc-review-*')), [],
                                     'SIGTERM must unwind TemporaryDirectory cleanup before group escalation')
                finally:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    if process.poll() is None:
                        process.communicate(timeout=2)
                    if process.stdout is not None:
                        process.stdout.close()
                    if process.stderr is not None:
                        process.stderr.close()

    def test_codex_missing_or_empty_last_file_cannot_use_stdout(self):
        for final in (None, ''):
            with self.subTest(final=final):
                self.reject(self.invoke('BUGS: 0', lane='codex', final=final))

    def test_auto_is_codex_once_without_probe_or_provider_fallback(self):
        result = self.invoke(self.envelope('BUGS: 0'), lane='auto', rc=41, final='BUGS: 0')
        self.assertEqual(result.returncode, 41)
        self.assertEqual([call['kind'] for call in self.calls()], ['codex'])

    def test_interactive_review_requires_attached_worker_without_cli_fallback(self):
        result = self.invoke(lane='codex-tui', changes={'TMUX_PANE': ''})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('attached', result.stderr)
        self.assertEqual(self.calls(), [])

    def test_interactive_redraw_waits_for_same_empty_input_and_refuses_session_change(self):
        module = runpy.run_path(str(ROOT / 'ck-tui-review.py'))
        wait = module['wait_for_input']
        binding = Mock()
        binding.source.return_value = '/missing'
        ready = Mock(side_effect=[False, True])
        owner = Mock()
        with patch.dict(wait.__globals__, composer_empty=ready), patch('time.sleep'):
            wait(owner, binding, '/missing', '%32')
            self.assertEqual(owner.call_count, 2)
            binding.source.return_value = '/different'
            with self.assertRaises(ValueError):
                wait(owner, binding, '/missing', '%32')
        with patch.dict(wait.__globals__, composer_empty=lambda p: False), patch('time.sleep'):
            binding.source.return_value = '/missing'
            with self.assertRaises(ValueError):
                wait(owner, binding, '/missing', '%32')

    def test_interactive_wait_does_not_reserve_usage_until_composer_ready(self):
        run = runpy.run_path(str(ROOT / 'ck-tui-review.py'))['run']
        binding, usage = Mock(), Mock()
        binding.source.return_value = str(self.root / 'not-created.jsonl')
        binding.current.return_value = dict(state='bound', new_thread=True)
        session = dict(Binding=Mock(return_value=binding), birth=Mock(return_value='stamp'))
        def tm(*args, **kwargs):
            if args[0] == 'split-window': return '%32 404'
            if args[0] == 'capture-pane': return '› Ask Codex to do anything\n'
            return ''
        ready = Mock(side_effect=[True, False, False])
        with chdir(self.root), patch.dict(os.environ, TMUX='fixture', TMUX_PANE='%21'), patch.dict(
                run.__globals__, tm=tm, session=session, attached=Mock(return_value='exact-worker'),
                display=Mock(return_value='%32 404 0'), composer_empty=ready), patch(
                'time.monotonic', side_effect=[0, 1, 91]):
            with self.assertRaisesRegex(ValueError, 'readiness timed out'):
                run('review', self.evidence, usage)
        usage.begin.assert_not_called()
        usage.finish_native.assert_not_called()

    def test_interactive_slow_redraw_recovers_before_shared_deadline(self):
        wait = runpy.run_path(str(ROOT / 'ck-tui-review.py'))['wait_for_input']
        binding = Mock(); binding.source.return_value = '/missing'
        ready = Mock(side_effect=[False] * 16 + [True])
        with patch.dict(wait.__globals__, composer_empty=ready), patch('time.sleep'):
            wait(Mock(), binding, '/missing', '%32')
        self.assertEqual(ready.call_count, 17)

    def test_interactive_verdict_pins_turn_thread_input_and_read_only_context(self):
        read = runpy.run_path(str(ROOT / 'ck-tui-review.py'))['turn_result']
        def event(kind, **kwargs):
            return dict(type='event_msg', payload=dict(type=kind, turn_id='t', **kwargs))
        events = [event('task_started'),
                  dict(type='turn_context', payload=dict(turn_id='t', sandbox_policy={'type': 'read-only'})),
                  event('item_completed', thread_id='s', item=dict(type='UserMessage',
                        content=[dict(type='text', text='Review my leaf')])),
                  event('task_complete', last_agent_message='clear\nBUGS: 0')]
        def check(rows):
            return read(rows, 's', 'Review my leaf', read_only=True)
        self.assertEqual(check(events), 'clear\nBUGS: 0')
        self.assertIsNone(check(events[:-1]))
        for i, key, value in [(3, 'error', {'message': '403'}), (3, 'turn_id', 'other'),
                              (1, 'sandbox_policy', {'type': 'workspace-write'}),
                              (2, 'thread_id', 'other'), (2, 'item', dict(type='UserMessage',
                               content=[dict(type='text', text='wrong goal')]))]:
            bad = json.loads(json.dumps(events))
            bad[i]['payload'][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                check(bad)
        for bad in (events[1:], events[:1] + events[2:], events + events, events + [event('error')],
                    events + [event('task_started')], events[:2] + events[3:]):
            with self.assertRaises(ValueError):
                check(bad)

    def test_lane_precedence_and_invalid_config(self):
        (self.root / '.codingkeeper').mkdir()
        (self.root / '.codingkeeper/review-lane').write_text('auto\n')
        result = self.invoke('', lane=None, final='BUGS: 0')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls()[-1]['kind'], 'codex')
        result = self.invoke(self.envelope('BUGS: 0'), lane=None,
                             changes={'CODEXC_REVIEW_LANE': 'zcode'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls()[-1]['kind'], 'node')
        before = len(self.calls())
        self.reject(self.invoke(lane=None, changes={'CODEXC_REVIEW_LANE': 'invalid'}))
        self.assertEqual(len(self.calls()), before)

    def test_missing_relative_or_mismatched_evidence_never_launches_cli(self):
        for env in ({'CODEXC_LEAF_EVIDENCE_DIR': ''}, {'CODEXC_LEAF_EVIDENCE_DIR': 'relative'},
                    {'CODEXC_LEAF_BASE_HEAD': 'wrong'}, {'CODEXC_LEAF_CANDIDATE_HEAD': 'wrong'}):
            with self.subTest(env=env):
                self.reject(self.invoke(self.envelope('BUGS: 0'), changes=env))
        self.assertEqual(self.calls(), [])

    def test_unborn_git_head_uses_empty_environment(self):
        self.baseline['head'] = None
        self.save_manifests()
        result = self.invoke(self.envelope('BUGS: 0'), changes={'CODEXC_LEAF_BASE_HEAD': ''})
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_missing_diff_or_nongit_inventory_fails_before_call(self):
        (self.evidence / 'changes.diff').unlink()
        self.reject(self.invoke(self.envelope('BUGS: 0')))
        (self.evidence / 'changes.diff').touch()
        self.baseline['git'] = False
        self.save_manifests()
        self.reject(self.invoke(self.envelope('BUGS: 0')))
        self.assertEqual(self.calls(), [])

    def test_stdout_and_codex_final_size_limits_reject(self):
        self.reject(self.invoke(b'x' * (LIMIT + 1)))
        self.reject(self.invoke(lane='codex', final=b'x' * (LIMIT + 1)))

    def test_oversized_goal_is_rejected_without_launch(self):
        self.reject(self.invoke(self.envelope('BUGS: 0'), task='x' * (64 * 1024 + 1)))
        self.assertEqual(self.calls(), [])

    def check_orphan_group_cleanup(self, oversized):
        # The actual runner owns an isolated review group. Reproduce its group
        # contract here: the CLI exits but an inherited-stdio child stays alive;
        # cleaning the original owned PGID must still reach the reparented child.
        self.out.write_bytes(b'x' * (LIMIT + 1) if oversized else self.envelope('BUGS: 0').encode())
        child_file = self.root / 'orphan-pid'
        env = dict(self.env, AUDIT_CHILD_FILE=str(child_file), AUDIT_RC='0')
        process = subprocess.Popen([sys.executable, str(ADAPTER), '--lane', 'zcode'],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True, cwd=self.root,
                                   env=env, start_new_session=True)
        child = None
        try:
            out, err = process.communicate('Review exact leaf', timeout=10)
            self.assertTrue(child_file.exists(), err)
            child = int(child_file.read_text())
            # This is the reproduced leak before runner cleanup, not an adapter
            # guarantee of independent descendant cleanup.
            self.assertEqual(os.getpgid(child), process.pid)
            os.kill(child, 0)
            if oversized:
                self.assertNotEqual(process.returncode, 0, out)
                self.assertEqual(out, '')
            else:
                self.assertEqual(process.returncode, 0, err)
                self.assertEqual(out, 'BUGS: 0\n')
            os.killpg(process.pid, signal.SIGKILL)
            for unused in range(50):
                status = subprocess.run(['ps', '-o', 'stat=', '-p', str(child)],
                                        capture_output=True, text=True, timeout=2)
                if not status.stdout.strip() or status.stdout.strip().startswith('Z'):
                    break
                time.sleep(0.02)
            else:
                self.fail('runner-owned process group cleanup left the orphan alive')
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            if process.poll() is None:
                process.communicate(timeout=2)

    def test_normal_cli_exit_orphan_remains_in_runner_owned_group(self):
        self.check_orphan_group_cleanup(False)

    def test_output_limit_orphan_remains_in_runner_owned_group(self):
        self.check_orphan_group_cleanup(True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
