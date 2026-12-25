#!/usr/bin/env python3
"""Codex main-session discovery with newer subagent rollouts; no model calls."""
import json
import os
from pathlib import Path
import runpy
import shlex
import signal
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
WATCH = (ROOT / 'codexc').read_text().split('# ---- internal: standalone watcher entry')[0]
LOOP = (ROOT / 'codexc-loop').read_text().split('# ---- dispatch')[0]
LATEST_MAIN = runpy.run_path(str(ROOT / 'ck-watcher.py'))['latest_main_codex_rollout']


class CodexDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='ck-codex-watch-')
        self.addCleanup(self.tmp.cleanup)
        self.world = Path(self.tmp.name).resolve()
        self.home = self.world / 'home'
        self.sessions = self.home / 'sessions/2026/11/16'
        self.sessions.mkdir(parents=True)
        self.parent = self.rollout('parent', 'vscode', 1)
        self.child = self.rollout('child', {'subagent': {'thread_spawn': {
            'parent_thread_id': 'parent', 'depth': 1, 'agent_path': '/root/review'}}}, 2)
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(('CODEXC_', 'CODEX_', 'TMUX'))}
        self.env.update(HOME=str(self.home), CODEX_HOME=str(self.home),
                        CODEXC_NOTIFY='0', CODEXC_LOOP_NOTIFY='0')
        binaries = self.world / 'bin'
        binaries.mkdir()
        self.open_file_fixture = self.world / 'open-files'
        self.open_file_fixture.write_text('n' + str(self.parent) + '\n')
        # The loop invokes both programs via Python, outside the Bash stubs.
        # Only a descendant of the fake pane owns the fixture's open files.
        ps = binaries / 'ps'
        ps.write_text('#!/bin/sh\n[ "$*" = "-axo pid=,ppid=" ] || exit 1\n'
                      'echo "999999998 999999999"\nexit "$CK_FIXTURE_PS_EXIT"\n')
        ps.chmod(0o755)
        self.env['CK_FIXTURE_PS_EXIT'] = '0'
        lsof = binaries / 'lsof'
        lsof.write_text('#!/bin/sh\n[ "$*" = "-Fn -p 999999998,999999999" ] || exit 1\n'
                        'cat ' + shlex.quote(str(self.open_file_fixture)) + '\n')
        lsof.chmod(0o755)
        self.env['PATH'] = str(binaries) + os.pathsep + self.env['PATH']
        self.process = None
        self.output = None

    def tearDown(self):
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    os.killpg(self.process.pid, signal.SIGKILL)
                    self.process.wait(timeout=3)
            if self.output is not None:
                self.output.close()

    def rollout(self, name, source, seconds, cwd=None):
        path = self.sessions / (name + '.jsonl')
        payload = {'id': name, 'cwd': str(cwd or self.world), 'source': source}
        path.write_text(json.dumps({'type': 'session_meta', 'payload': payload}) + '\n')
        stamp = time.time() - 20 + seconds
        os.utime(path, (stamp, stamp))
        return path

    def discover(self, lane, open_files=None, *, managed=False, state_exists=False):
        # All external process/tmux probes are fixtures, never the user server.
        if open_files is None:
            open_files = [self.parent]
        files = '\n'.join('n' + str(path) for path in open_files)
        self.open_file_fixture.write_text(files + '\n')
        environment = dict(self.env)
        if managed:
            environment.update(CODEXC_TOOL='codex', CK_SESSION_BINDING_SCRIPT=str(ROOT / 'ck-session.py'),
                              CK_PROVIDER_GENERATION='a' * 32)
            if state_exists:
                directory = self.world / '.codingkeeper'
                directory.mkdir(exist_ok=True)
                (directory / 'session-1.json').write_text('{}')
        stub = ('\ntmux() { case "$*" in *pane_current_path*) printf %s "$PWD";; '
                '*) printf 999999999;; esac; }\n'
                'pgrep() { :; }\n'
                'lsof() { printf "%s\\n" ' + shlex.quote(files) + '; }\n')
        source = WATCH if lane == 'watcher' else LOOP
        function = 'watcher_find_rollout' if lane == 'watcher' else 'find_rollout'
        result = subprocess.run(['bash', '-c', source + stub + function + ' "%1"',
                                 str(ROOT / ('codexc' if lane == 'watcher' else 'codexc-loop'))],
                                cwd=self.world, env=environment, text=True, capture_output=True, timeout=15)
        # watcher_find_rollout ends with [ -n "$newest" ] when no match exists.
        self.assertFalse(result.stderr, result.stderr)
        self.assertIn(result.returncode, (0, 1) if lane == 'watcher' and not result.stdout else (0,))
        return result.stdout

    def test_process_snapshot_failure_never_falls_back_to_history(self):
        self.env['CK_FIXTURE_PS_EXIT'] = '1'
        self.assertEqual(self.discover('loop', [self.parent]), '')

    def test_pane_without_open_file_proof_rejects_unique_project_history(self):
        for lane in ('watcher', 'loop'):
            with self.subTest(lane=lane):
                self.assertEqual(self.discover(lane, []), '')

    def test_watcher_open_files_ignore_newer_subagent(self):
        self.assertEqual(self.discover('watcher', [self.parent, self.child]), str(self.parent))

    def test_loop_ignores_newer_subagent(self):
        self.assertEqual(self.discover('loop'), str(self.parent))

    def test_open_files_from_other_project_cannot_win(self):
        other = self.rollout('other', 'cli', 3, cwd=self.world / 'other')
        for lane in ('watcher', 'loop'):
            with self.subTest(lane=lane):
                self.assertEqual(self.discover(lane, [other, self.child]), '')
                self.assertEqual(self.discover(lane, [other, self.parent, self.child]), str(self.parent))

    def test_child_only_never_becomes_the_main_thread(self):
        self.parent.unlink()
        for lane in ('watcher', 'loop'):
            with self.subTest(lane=lane):
                self.assertEqual(self.discover(lane, [self.child]), '')

    def test_launcher_persists_binding_before_publishing_pane_owner(self):
        launcher = (ROOT / 'codexc').read_text()
        prepare = launcher.index('prepare codex "$PANE"')
        owner = launcher.index('set-option -p -t "$PANE" @codexc_owner')
        self.assertLess(prepare, owner)
        self.assertIn('could not establish a safe Codex pane/session binding', launcher)
        self.assertIn('exit 1', launcher[prepare:owner])

    def test_managed_codex_without_binding_state_requires_open_file_proof(self):
        for lane in ('watcher', 'loop'):
            with self.subTest(lane=lane):
                self.assertEqual(self.discover(lane, managed=True), str(self.parent))
                self.assertEqual(self.discover(lane, [], managed=True), '')

    def test_managed_codex_with_binding_state_never_falls_back(self):
        for lane in ('watcher', 'loop'):
            with self.subTest(lane=lane):
                self.assertEqual(self.discover(lane, managed=True, state_exists=True), '')

    def test_same_project_multiple_main_sessions_fail_closed(self):
        # cwd alone cannot tell which app-server thread belongs to this pane.
        # A newer sibling must not silently become the loop/watcher's source.
        sibling = self.rollout('sibling', 'vscode', 3)
        for lane in ('watcher', 'loop'):
            with self.subTest(lane=lane):
                self.assertEqual(self.discover(lane, [self.parent, sibling]), '')
                self.assertEqual(self.discover(lane, []), '')

    def test_stale_history_plus_current_main_still_fails_closed(self):
        # A project's old main rollout can remain beside a new one indefinitely.
        # Age does not prove which main thread belongs to the current pane.
        old = time.time() - 2 * 86400
        os.utime(self.parent, (old, old))
        current = self.rollout('current', 'vscode', 20)
        # Age cannot distinguish an old inactive thread from a long-running
        # pane. Directory fallback must reject ambiguity BEFORE age filtering.
        # An explicit open-file candidate can still prove the current thread.
        self.assertEqual(self.discover('loop', []), '')
        self.assertEqual(self.discover('watcher', []), '')
        self.assertEqual(self.discover('watcher', [current]), str(current))

    def test_legacy_header_and_symlinked_cwd_still_match(self):
        alias = self.world / 'project-alias'
        alias.symlink_to(self.world, target_is_directory=True)
        self.parent.write_text(json.dumps({'payload': {'cwd': str(alias)}}) + '\n')
        for lane in ('watcher', 'loop'):
            with self.subTest(lane=lane):
                self.assertEqual(self.discover(lane), str(self.parent))

    def test_bad_header_fifo_symlink_and_outside_candidate_are_ignored(self):
        (self.sessions / 'broken.jsonl').write_text('{not json\n')
        os.mkfifo(self.sessions / 'fifo.jsonl')
        (self.sessions / 'link.jsonl').symlink_to(self.parent)
        outside = self.world / 'outside.jsonl'
        outside.write_text(self.parent.read_text())
        bad = [outside, self.sessions / 'broken.jsonl', self.sessions / 'fifo.jsonl',
               self.sessions / 'link.jsonl']
        for lane in ('watcher', 'loop'):
            with self.subTest(lane=lane):
                self.assertEqual(self.discover(lane, bad), '')
                self.assertEqual(self.discover(lane, bad + [self.parent]), str(self.parent))

    def test_broken_paths_do_not_hide_a_valid_main_session(self):
        cycle = self.sessions / 'cycle.jsonl'
        cycle.symlink_to(cycle.name)
        malformed = self.rollout('bad-cwd', 'cli', 3, cwd='/bad\x00path')
        for bad in (cycle, malformed):
            for lane in ('watcher', 'loop'):
                with self.subTest(lane=lane, bad=bad.name):
                    self.assertEqual(self.discover(lane, [bad, self.parent]), str(self.parent))
        self.assertEqual(LATEST_MAIN(self.home / 'sessions'), str(self.parent))

    def test_parent_thread_id_alone_disqualifies_a_child_in_all_selectors(self):
        child = json.loads(self.child.read_text())
        child['payload'].update(source='cli', parentThreadId='parent')
        self.child.write_text(json.dumps(child) + '\n')
        for lane in ('watcher', 'loop'):
            with self.subTest(lane=lane):
                self.assertEqual(self.discover(lane, [self.child]), '')
                self.assertEqual(self.discover(lane, [self.child, self.parent]), str(self.parent))
        self.assertEqual(LATEST_MAIN(self.home / 'sessions'), str(self.parent))

    def test_old_root_remains_available_when_open_file_proves_owner(self):
        old = time.time() - 600
        os.utime(self.parent, (old, old))
        for lane in ('watcher', 'loop'):
            with self.subTest(lane=lane):
                self.assertEqual(self.discover(lane), str(self.parent))
                self.assertEqual(self.discover(lane, []), '')

    def wait_for(self, predicate, message, timeout=8):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            if self.process is not None and self.process.poll() is not None:
                break
            time.sleep(.025)
        log = self.world / 'watch.log'
        output = self.world / 'process.log'
        self.fail(message + '\n' + (log.read_text() if log.exists() else '') + '\n' +
                  (output.read_text() if output.exists() else ''))

    def append(self, path, payload):
        with path.open('a') as output:
            output.write(json.dumps({'type': 'event_msg', 'payload': payload}) + '\n')

    def sent(self):
        path = self.world / 'sent'
        return path.read_text().splitlines() if path.exists() else []

    def start_watcher(self):
        # Keep history to prove that starting the watcher does not replay errors.
        self.append(self.parent, {'type': 'task_complete', 'error': {'message': '429 Too Many Requests'}})
        # Appending the historical event changes parent mtime; restore the
        # incident's child-is-newer ordering before the watcher first binds.
        os.utime(self.child, (time.time() + 2, time.time() + 2))
        script = WATCH + r'''
CODEXC_POLL=1
CODEXC_COOLDOWN=0
CODEXC_MAX_CONTINUES=1
WATCHLOG="$PWD/watch.log"
touch alive
kill() { [ -f alive ]; }
pgrep() { :; }
lsof() { printf 'n%s\n' "$PWD/home/sessions/2026/11/16/parent.jsonl"; }
sleep() { command sleep .04; }
tmux() {
    case "$1" in
        display-message) printf '%%1\n' ;;
        capture-pane) printf 'Ask Codex to do anything\n' ;;
        send-keys) printf '%s\n' "$*" >> sent ;;
    esac
}
write_status() { printf '%s\n' "$1" >> statuses; }
watch_and_run "$$" '%1'
'''
        self.output = (self.world / 'process.log').open('w')
        self.process = subprocess.Popen(['bash', '-c', script, str(ROOT / 'codexc')],
                                        cwd=self.world, env=self.env, stdout=self.output,
                                        stderr=subprocess.STDOUT, start_new_session=True)
        self.wait_for(lambda: (self.world / 'statuses').exists(), 'watcher did not reach its first heartbeat')
        time.sleep(.12)
        self.assertEqual(self.sent(), [], 'historical failures must not replay')

    def test_parent_429_continues_once_while_subagent_is_newer_and_quota_does_not(self):
        self.start_watcher()
        self.append(self.child, {'type': 'task_complete', 'last_agent_message': 'CHILD_COMPLETION'})
        self.append(self.parent, {'type': 'task_complete', 'error': {'message':
            'exceeded retry limit, last status: 429 Too Many Requests'}})
        os.utime(self.child, (time.time() + 2, time.time() + 2))
        self.wait_for(lambda: len(self.sent()) == 2, 'main 429 was not continued')
        self.assertIn('-l -- continue', self.sent()[0])
        self.assertTrue(self.sent()[1].endswith(' Enter'))
        time.sleep(.2)
        self.assertEqual(len(self.sent()), 2, 'one terminal error must send only once')
        self.assertNotIn('CHILD_COMPLETION', (self.world / 'statuses').read_text())
        self.append(self.parent, {'type': 'task_complete', 'error': {'message':
            'usage limit: 429 Too Many Requests'}})
        self.wait_for(lambda: 'usage limit' in (self.world / 'watch.log').read_text(),
                      'quota terminal event was not consumed')
        time.sleep(.15)
        self.assertEqual(len(self.sent()), 2, 'quota must never send continue')
        self.append(self.parent, {'type': 'task_complete', 'error': {'message': 'server error'}})
        self.process.wait(timeout=5)
        self.assertIn('reached max continues (1)', (self.world / 'watch.log').read_text())
        self.assertEqual(len(self.sent()), 2, 'retry ceiling must still apply')


if __name__ == '__main__':
    unittest.main(verbosity=2)
