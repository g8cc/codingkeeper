#!/usr/bin/env python3
"""Generation/attempt/process-bound TUI identities, without provider calls."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import socket
import struct
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
A = '21a1e211-6de4-7b12-a07f-217fd0c2cef4'
B = '31a1e211-6de4-7b12-a07f-217fd0c2cef4'


class SessionBindingAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = ROOT / 'ck-session.py'
        if not path.is_file():
            raise AssertionError('no durable pane-generation binding implementation')
        spec = importlib.util.spec_from_file_location('ck_session_audit', path)
        cls.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.m)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='ck-binding-audit-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.project = self.root / 'project'
        self.project.mkdir()
        self.home = self.root / 'home'
        self.sessions = self.home / 'sessions'
        self.sessions.mkdir(parents=True)
        self.environment = patch.dict(os.environ, CODEX_HOME=str(self.home))
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.binding = self.m.Binding(self.project, 'codex', '%1', str(os.getpid()), 'a' * 32)
        self.binding.prepare()

    def transcript(self, sid=A, *, project=None, source='cli'):
        path = self.sessions / ('rollout-' + sid + '.jsonl')
        path.write_text(json.dumps({'type': 'session_meta', 'payload': {
            'id': sid, 'cwd': str(project or self.project), 'source': source}}) + '\n')
        return path

    def bind(self, binding=None, sid=A, path=None, *, new_thread=False):
        binding = binding or self.binding
        attempt = binding.begin()
        self.assertTrue(binding.claim(attempt))
        self.assertTrue(binding.publish(attempt, dict(state='bound', thread_id=sid,
                                                    source=str(path or self.transcript(sid)),
                                                    project=str(self.project), new_thread=new_thread)))
        return attempt

    def test_managed_claude_and_pi_rollouts_require_exact_live_pane_generation(self):
        watcher_spec = importlib.util.spec_from_file_location('ck_watcher_binding_audit', ROOT / 'ck-watcher.py')
        watcher = importlib.util.module_from_spec(watcher_spec)
        watcher_spec.loader.exec_module(watcher)
        generation = 'a' * 32
        for tool in ('claude', 'pi'):
            with self.subTest(tool=tool):
                if tool == 'claude':
                    directory = self.home / '.claude/projects' / str(self.project).replace('/', '-').replace('.', '-')
                    sid_key = 'sessionId'
                    session_row = lambda sid: {'type': 'user', 'sessionId': sid, 'cwd': str(self.project),
                                               'message': {'role': 'user', 'content': 'task'}}
                else:
                    directory = self.home / '.pi/agent/sessions' / ('-' + str(self.project).replace('/', '-') + '-')
                    sid_key = 'id'
                    session_row = lambda sid: {'type': 'session', 'id': sid, 'cwd': str(self.project)}
                directory.mkdir(parents=True, exist_ok=True)
                selected = directory / 'selected.jsonl'
                stale = directory / 'stale.jsonl'
                selected.write_text(json.dumps(session_row('session-current')) + '\n')
                stale.write_text(json.dumps(session_row('session-stale')) + '\n')
                state_dir = self.project / '.codingkeeper'
                state_dir.mkdir(exist_ok=True)
                state_path = state_dir / 'provider-supervisor-1.json'
                state = {'tool': tool, 'pane': '%1', 'owner': str(os.getpid()),
                         'project': str(self.project), 'generation': generation,
                         'pid': os.getpid(), 'session_id': 'session-current', 'session_pending': False}
                state_path.write_text(json.dumps(state))
                self.assertEqual(watcher.managed_file_rollout(tool, directory, self.project, '%1',
                                                              str(os.getpid()), generation), str(selected))
                state['generation'] = 'b' * 32
                state_path.write_text(json.dumps(state))
                self.assertEqual(watcher.managed_file_rollout(tool, directory, self.project, '%1',
                                                              str(os.getpid()), generation), '')

    def test_pending_precedes_watcher_and_never_selects_an_old_project_thread(self):
        self.transcript()
        self.assertEqual(self.binding.source(), '')
        self.assertEqual(json.loads(self.binding.path.read_text())['state'], 'pending')
        result = subprocess.run([sys.executable, str(ROOT / 'ck-session.py'), 'select', 'codex',
                                 '%1', str(os.getpid()), 'a' * 32, str(self.project)],
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, '')

    def test_two_panes_same_directory_keep_distinct_materialized_threads(self):
        other = self.m.Binding(self.project, 'codex', '%2', str(os.getpid()), 'b' * 32)
        other.prepare()
        self.bind()
        self.bind(other, B)
        self.assertEqual(self.binding.source(), str(self.transcript(A)))
        self.assertEqual(other.source(), str(self.transcript(B)))

    def test_rpc_can_precede_materialization_but_consumers_wait_for_metadata(self):
        path = self.sessions / ('rollout-' + A + '.jsonl')
        self.bind(path=path)
        self.assertEqual(self.binding.source(), '')
        self.transcript()
        self.assertEqual(self.binding.source(), str(path))

    def test_only_new_thread_feed_can_precede_transcript_materialization(self):
        path = self.sessions / ('rollout-' + A + '.jsonl')
        self.bind(path=path, new_thread=True)
        self.assertEqual(self.binding.source(), '')
        self.assertEqual(self.binding.source(for_feed=True), str(path))
        self.transcript()
        self.assertEqual(self.binding.source(), str(path))
        self.assertEqual(self.binding.source(for_feed=True), str(path))

    def test_pending_feed_does_not_adopt_missing_resume_or_escape_or_symlink(self):
        path = self.sessions / ('rollout-' + A + '.jsonl')
        self.bind(path=path)
        self.assertEqual(self.binding.source(for_feed=True), '')
        outside = self.root / ('rollout-' + A + '.jsonl')
        for candidate in (outside, self.sessions / 'wrong-id.jsonl'):
            with self.subTest(candidate=str(candidate)):
                self.bind(path=candidate, new_thread=True)
                self.assertEqual(self.binding.source(for_feed=True), '')
        path.symlink_to(outside)
        self.bind(path=path, new_thread=True)
        self.assertEqual(self.binding.source(for_feed=True), '')

    def test_changed_attempt_rejects_late_publish_and_cleanup(self):
        old = self.bind()
        new = self.binding.begin()
        self.assertNotEqual(old, new)
        self.assertFalse(self.binding.publish(old, dict(state='bound', thread_id=A,
                                                       source=str(self.transcript()))))
        self.assertFalse(self.binding.close(old))
        self.assertEqual(self.binding.source(), '')
        self.assertEqual(json.loads(self.binding.path.read_text())['attempt'], new)

    def test_new_generation_rejects_old_reader_writer_and_release(self):
        owner = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'], start_new_session=True)
        self.addCleanup(lambda: owner.poll() is None and owner.kill())
        old_binding = self.m.Binding(self.project, 'codex', '%1', str(owner.pid), 'a' * 32)
        old_binding.prepare()
        old = self.bind(old_binding)
        owner.terminate()
        owner.wait(timeout=3)
        new = self.m.Binding(self.project, 'codex', '%1', str(os.getpid()), 'b' * 32)
        new.prepare()
        self.assertFalse(old_binding.publish(old, dict(state='invalid')))
        self.assertFalse(old_binding.release())
        self.assertEqual(old_binding.source(), '')
        self.assertTrue(new.path.exists())

    def test_live_generation_cannot_be_overwritten_by_same_pane_id(self):
        attempt = self.bind()
        before = self.binding.path.read_bytes()
        replacement = self.m.Binding(self.project, 'codex', '%1', str(os.getpid()), 'b' * 32)
        with self.assertRaises(ValueError):
            replacement.prepare()
        self.assertEqual(self.binding.path.read_bytes(), before)
        self.assertEqual(self.binding.current(attempt)['generation'], 'a' * 32)

    def test_same_live_generation_cannot_be_reprepared_after_binding(self):
        self.bind()
        before = self.binding.path.read_bytes()
        with self.assertRaises(ValueError):
            self.binding.prepare()
        self.assertEqual(self.binding.path.read_bytes(), before)

    def test_release_rejects_a_late_attempt_after_retry_started(self):
        old = self.bind()
        new = self.binding.begin()
        self.assertFalse(self.binding.release(old))
        self.assertEqual(self.binding.current(new)['attempt'], new)

    def test_unqualified_release_cannot_remove_an_active_attempt(self):
        attempt = self.binding.begin()
        self.assertFalse(self.binding.release())
        self.assertEqual(self.binding.current(attempt)['attempt'], attempt)

    def test_pending_or_invalid_switch_drops_the_previous_thread(self):
        attempt = self.bind()
        for state in ('pending', 'invalid'):
            with self.subTest(state=state):
                self.binding.publish(attempt, dict(state=state))
                self.assertEqual(self.binding.source(), '')
                self.assertNotIn('source', json.loads(self.binding.path.read_text()))
                self.binding.publish(attempt, dict(state='bound', thread_id=A,
                                                   source=str(self.transcript()), project=str(self.project)))

    def test_metadata_id_project_subagent_and_symlink_cannot_supply_identity(self):
        path = self.transcript()
        self.bind(path=path)
        variants = [dict(id=B, cwd=str(self.project), source='cli'),
                    dict(id=A, cwd=str(self.root), source='cli'),
                    dict(id=A, cwd=str(self.project), source={'subagent': {'parent_thread_id': B}})]
        for meta in variants:
            with self.subTest(meta=meta):
                path.write_text(json.dumps(dict(type='session_meta', payload=meta)) + '\n')
                self.assertEqual(self.binding.source(), '')
        path.unlink()
        outside = self.root / 'outside.jsonl'
        outside.write_text(json.dumps(dict(type='session_meta', payload=dict(id=A, cwd=str(self.project), source='cli'))) + '\n')
        path.symlink_to(outside)
        self.assertEqual(self.binding.source(), '')

    def test_reused_owner_supervisor_and_observer_pids_are_rejected(self):
        self.bind()
        original = json.loads(self.binding.path.read_text())
        for field in ('owner_birth', 'supervisor_birth', 'observer_birth'):
            with self.subTest(field=field):
                record = dict(original, **{field: 'previous incarnation'})
                self.m.atomic(self.binding.path, record)
                self.assertEqual(self.binding.source(), '')
        self.m.atomic(self.binding.path, original)
        self.assertTrue(self.binding.source())

    def test_non_regular_oversized_corrupt_state_and_directory_symlink_fail_closed(self):
        self.bind()
        for data in ('{', '[]', 'x' * 65537):
            self.binding.path.write_text(data)
            self.assertEqual(self.binding.source(), '')
        self.binding.path.unlink()
        os.mkfifo(self.binding.path)
        self.assertEqual(self.binding.source(), '')
        self.binding.path.unlink()
        self.binding.path.symlink_to(self.transcript())
        self.assertEqual(self.binding.source(), '')
        self.binding.path.unlink()
        directory = self.project / '.codingkeeper'
        for path in directory.iterdir():
            path.unlink()
        directory.rmdir()
        outside = self.root / 'outside-state'
        outside.mkdir()
        directory.symlink_to(outside)
        with self.assertRaises(ValueError):
            self.binding.prepare()
        self.assertEqual(list(outside.iterdir()), [])

    def test_record_is_private_bounded_and_cannot_persist_arbitrary_rpc_payloads(self):
        attempt = self.bind()
        self.binding.publish(attempt, dict(state='bound', thread_id=A,
                                           source=str(self.transcript()), project=str(self.project),
                                           prompt='PRIVATE_PROMPT', api_key='PRIVATE_KEY'))
        text = self.binding.path.read_text()
        self.assertNotIn('PRIVATE_', text)
        self.assertEqual(self.binding.path.stat().st_mode & 0o777, 0o600)
        self.assertLess(len(text), 4096)

    def test_generation_is_required_for_managed_select_and_missing_state_stays_empty(self):
        self.binding.path.unlink()
        for generation, expected in [('a' * 32, 0), ('', 3)]:
            result = subprocess.run([sys.executable, str(ROOT / 'ck-session.py'), 'select', 'codex',
                                     '%1', str(os.getpid()), generation, str(self.project)],
                                    capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, expected, result.stderr)
            self.assertEqual(result.stdout, '')

    def test_native_launch_rewrite_preserves_values_prompts_and_explicit_directory(self):
        rewrite = self.m.relay_command
        args = ['codex', '-c', 'key="--no-daemon"', '--no-daemon', '--cd', str(self.root),
                'resume', A, '--', '--remote', 'literal prompt']
        command, target, direct = rewrite(args, '/tmp/owned-relay', str(self.project))
        self.assertTrue(direct)
        self.assertIsNone(target)
        self.assertEqual(command, ['codex', '--remote', 'unix:///tmp/owned-relay', '-c',
                                   'key="--no-daemon"', '--cd', str(self.root), 'resume', A,
                                   '--', '--remote', 'literal prompt'])
        command, target, direct = rewrite(['codex', '--remote=unix:///tmp/custom', 'hello'],
                                          '/tmp/owned-relay', str(self.project))
        self.assertEqual(target, '/tmp/custom')
        self.assertFalse(direct)
        self.assertEqual(command[-1], 'hello')
        self.assertIn(str(self.project), command)
        with self.assertRaises(ValueError):
            rewrite(['codex', '--remote', 'wss://example.invalid'], '/tmp/owned-relay', str(self.project))

    def test_native_resume_inherits_permissions_without_replaying_creation_overrides(self):
        permission_options = [
            ['--sandbox', 'read-only'], ['--sandbox=workspace-write'], ['-s', 'read-only'],
            ['-sread-only'], ['-s=read-only'], ['--ask-for-approval', 'never'],
            ['--ask-for-approval=never'], ['-a', 'never'], ['-anever'], ['-a=never'],
            ['--dangerously-bypass-approvals-and-sandbox'], ['--approve-for-me'],
        ]
        for options in permission_options:
            with self.subTest(options=options):
                original = ['codex'] + options + ['--model', 'pinned', '--add-dir', str(self.root),
                                                 '--no-daemon', 'resume', A, 'continue']
                before = list(original)
                command, endpoint, direct = self.m.relay_command(original, '/tmp/owned-relay', str(self.project))
                self.assertTrue(direct)
                self.assertIsNone(endpoint)
                for option in options:
                    self.assertNotIn(option, command)
                self.assertEqual(command[-3:], ['resume', A, 'continue'])
                self.assertIn('pinned', command)
                self.assertIn('--add-dir', command)
                self.assertIn(str(self.root), command)
                self.assertEqual(original, before)
                fresh = ['codex'] + options + ['new task']
                fresh_command, _, _ = self.m.relay_command(fresh, '/tmp/owned-relay', str(self.project))
                for option in options:
                    self.assertIn(option, fresh_command, 'new threads must keep their explicit permission policy')

    def test_native_resume_permission_scan_respects_values_and_prompt_separator(self):
        # Option values and positional prompts that say resume are not commands.
        variants = [
            ['codex', '-c', 'name="resume"', '--sandbox', 'read-only', 'task'],
            ['codex', '--model', 'resume', '--sandbox', 'read-only', 'task'],
            ['codex', '--sandbox', 'read-only', '--', 'resume', '--sandbox', 'literal'],
        ]
        for original in variants:
            with self.subTest(original=original):
                command, _, _ = self.m.relay_command(original, '/tmp/owned-relay', str(self.project))
                self.assertEqual(command[5:], original[1:])
        original = ['codex', '--sandbox', 'read-only', 'resume', A, '--', '--sandbox', 'literal']
        command, _, _ = self.m.relay_command(original, '/tmp/owned-relay', str(self.project))
        self.assertEqual(command[5:], ['resume', A, '--', '--sandbox', 'literal'])

    def start_transport(self, endpoint_kind='socket'):
        listener = socket.socket(socket.AF_UNIX)
        self.addCleanup(listener.close)
        upstream = self.root / 'upstream.sock'
        listener.bind(str(upstream)); listener.listen(2); listener.settimeout(5)
        endpoint = upstream
        if endpoint_kind != 'socket':
            endpoint = self.root / 'native.endpoint'
            if endpoint_kind == 'symlink':
                endpoint.symlink_to(upstream.name)
            elif endpoint_kind == 'broken':
                endpoint.symlink_to('missing.sock')
            elif endpoint_kind == 'regular':
                endpoint.write_text('not a Unix socket')
            else:
                raise ValueError('unknown test endpoint')
        executable = self.root / 'native-codex'
        executable.write_text('#!/bin/bash\nif [ "$1" = --help ]; then printf -- "--remote\\n"; '
                              'else printf \'%s\\n\' \'{"socketPath":"' + str(endpoint) + '"}\'; fi\n')
        executable.chmod(0o755)
        attempt = self.binding.begin()
        transport = self.m.CodexTransport(self.binding, attempt, [str(executable)], dict(os.environ))
        self.addCleanup(transport.close)
        command = transport.start()
        self.assertEqual(command[1:3], ['--remote', 'unix://' + transport.path])
        resumed = transport.rewrite(['codex', '--no-daemon', 'resume', A, 'continue'])
        self.assertEqual(resumed[1:3], ['--remote', 'unix://' + transport.path])
        self.assertIn(A, resumed)
        return transport, listener

    def fresh_native_fixture(self):
        settings = self.root / 'native-configuration'
        settings.write_text('old-configuration')
        executable = self.root / 'native-config-codex'
        executable.write_text('#!' + sys.executable + '\n' + r'''import os,signal,socket,sys
from pathlib import Path
if sys.argv[1:] == ['--help']:
    print('--remote');sys.exit(0)
assert sys.argv[1:3] == ['app-server', '--listen'], sys.argv[1:]
path=sys.argv[3].removeprefix('unix://')
value=Path(os.environ['AUDIT_NATIVE_CONFIGURATION']).read_text().encode()
server=socket.socket(socket.AF_UNIX);server.bind(path);server.listen(5);server.settimeout(.1)
stopped=False
def stop(*args):
    global stopped
    stopped=True
for sig in (signal.SIGTERM,signal.SIGINT,signal.SIGHUP):signal.signal(sig,stop)
try:
    while not stopped:
        try:connection,_=server.accept()
        except socket.timeout:continue
        with connection:connection.sendall(value)
finally:
    server.close();Path(path).unlink(missing_ok=True)
''')
        executable.chmod(0o755)
        env = dict(os.environ, AUDIT_NATIVE_CONFIGURATION=str(settings))
        attempt = self.binding.begin()
        transport = self.m.CodexTransport(self.binding, attempt,
                                         [str(executable), '--no-daemon'], env)
        self.addCleanup(transport.close)
        transport.start()
        return transport, settings, executable, env

    def native_configuration(self, path):
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(5)
            client.connect(path)
            return client.recv(4096).decode()

    def test_provider_recovery_recreates_the_owned_native_server_with_current_configuration(self):
        transport, settings, executable, env = self.fresh_native_fixture()
        old_process, old_path, old_attempt = transport.process, transport.path, transport.attempt
        self.assertEqual(self.native_configuration(old_path), 'old-configuration')
        settings.write_text('new-configuration')
        self.assertEqual(self.native_configuration(old_path), 'old-configuration',
                         'the running native server deliberately caches its initial settings')
        command = transport.restart([str(executable), '--no-daemon', 'resume', A, 'continue'], env)
        self.assertIsNotNone(old_process.poll())
        self.assertFalse(Path(old_path).exists())
        self.assertNotEqual(old_attempt, transport.attempt)
        self.assertNotEqual(old_path, transport.path)
        self.assertEqual(self.native_configuration(transport.path), 'new-configuration')
        self.assertEqual(command[-3:], ['resume', A, 'continue'])
        self.assertEqual(self.binding.current()['attempt'], transport.attempt)
        self.assertFalse(self.binding.close(old_attempt), 'old helper cannot invalidate the new attempt')

    def test_native_recovery_start_failure_reaps_old_and_failed_helpers(self):
        transport, settings, executable, env = self.fresh_native_fixture()
        old_process, old_path = transport.process, transport.path
        unsupported = self.root / 'unsupported-native'
        unsupported.write_text('#!/bin/bash\nprintf old-cli\n');unsupported.chmod(0o755)
        with self.assertRaises(ValueError):
            transport.restart([str(unsupported), '--no-daemon', 'resume', A], env)
        self.assertIsNotNone(old_process.poll())
        self.assertFalse(Path(old_path).exists())
        self.assertIsNone(transport.process)
        self.assertEqual(self.binding.source(), '')

    def test_native_endpoint_symlink_connects_to_the_exact_socket_without_deleting_it(self):
        # Current real Codex publishes unix:// endpoints as symlinks to its
        # actual socket. The relay must inspect the target instead of treating
        # the symlink inode as a non-socket and silently losing native binding.
        transport, listener = self.start_transport('symlink')
        endpoint = self.root / 'native.endpoint'
        target_before = os.readlink(endpoint)
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(5)
            client.connect(transport.path)
            with listener.accept()[0] as backend:
                backend.settimeout(5)
                client.sendall(b'GET / HTTP/1.1\r\n')
                self.assertEqual(backend.recv(128), b'GET / HTTP/1.1\r\n')
        transport.close()
        self.assertTrue(endpoint.is_symlink())
        self.assertEqual(os.readlink(endpoint), target_before)
        self.assertTrue((self.root / 'upstream.sock').exists(),
                        'an external native socket is not owned by the relay')

    def test_native_endpoint_regular_file_and_broken_link_are_rejected(self):
        for kind in ('regular', 'broken'):
            with self.subTest(kind=kind):
                with self.assertRaises((OSError, ValueError)):
                    self.start_transport(kind)
                endpoint = self.root / 'native.endpoint'
                self.assertTrue(endpoint.exists() or endpoint.is_symlink())
                endpoint.unlink()
                (self.root / 'upstream.sock').unlink()

    def test_transport_binds_only_its_own_rpc_and_reaps_helper_and_socket(self):
        transport, listener = self.start_transport()
        process, socket_path = transport.process, Path(transport.path)
        with socket.socket(socket.AF_UNIX) as client:
            client.settimeout(5); client.connect(str(socket_path))
            with listener.accept()[0] as backend:
                backend.settimeout(5)
                request = json.dumps(dict(id=1, method='thread/start', params={})).encode()
                key = b'abcd'
                masked = bytes(value ^ key[index % 4] for index, value in enumerate(request))
                sent = b'GET / HTTP/1.1\r\nUpgrade: websocket\r\n\r\n' + bytes([0x81, 0x80 | len(request)]) + key + masked
                client.sendall(sent)
                received = b''
                while len(received) < len(sent): received += backend.recv(65536)
                self.assertEqual(received, sent)
                source = self.transcript()
                response = json.dumps(dict(id=1, result=dict(thread=dict(id=A, source='cli',
                    cwd=str(self.project), path=str(source))))).encode()
                packet = b'HTTP/1.1 101 Switching Protocols\r\n\r\n' + bytes([0x81,126]) + struct.pack('!H', len(response)) + response
                backend.sendall(packet)
                received = b''
                while len(received) < len(packet): received += client.recv(65536)
                self.assertEqual(received, packet)
                deadline = time.monotonic() + 5
                while not self.binding.source() and time.monotonic() < deadline: time.sleep(.025)
                self.assertEqual(self.binding.source(), str(source))
        transport.close()
        self.assertIsNotNone(process.poll())
        self.assertFalse(socket_path.exists())
        self.assertFalse(socket_path.parent.exists())
        self.assertEqual(self.binding.source(), '')

    def test_transport_close_still_reaps_helper_when_state_invalidation_errors(self):
        transport, _listener = self.start_transport()
        process = transport.process
        with patch.object(self.binding, 'close', side_effect=OSError('injected state failure')):
            with self.assertRaises(OSError):
                transport.close()
        self.assertIsNotNone(process.poll(), 'state write failure must not leave an owned helper running')

    def test_unsupported_cli_probe_releases_its_unlaunched_generation(self):
        executable = self.root / 'old-codex'
        executable.write_text('#!/bin/bash\nprintf old-cli\n')
        executable.chmod(0o755)
        attempt = self.binding.begin()
        transport = self.m.CodexTransport(self.binding, attempt, [str(executable)], dict(os.environ))
        with self.assertRaises(ValueError):
            transport.start()
        self.assertIsNone(transport.process)
        self.assertFalse(self.binding.path.exists())
        self.assertEqual(self.binding.source(), '')



if __name__ == '__main__':
    unittest.main(verbosity=2)
