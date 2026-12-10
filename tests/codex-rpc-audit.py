#!/usr/bin/env python3
"""Exact Codex connection identity and bounded passive WebSocket observation."""
import importlib.util
import json
import os
from pathlib import Path
import socket
import struct
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
A = '21a1e211-6de4-7b12-a07f-217fd0c2cef4'
B = '31a1e211-6de4-7b12-a07f-217fd0c2cef4'


def frame(value, *, opcode=1, fin=True, masked=False):
    body = value if isinstance(value, bytes) else json.dumps(value).encode()
    length = len(body)
    header = bytes([(0x80 if fin else 0) | opcode, (0x80 if masked else 0) |
                    (length if length < 126 else 126 if length < 65536 else 127)])
    if length >= 126:
        header += struct.pack('!H' if length < 65536 else '!Q', length)
    if masked:
        key = b'\x12\x34\x56\x78'
        body = bytes(v ^ key[i % 4] for i, v in enumerate(body))
        header += key
    return header + body


class CodexRpcAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = ROOT / 'ck-codex-rpc.py'
        if not path.is_file():
            raise AssertionError('missing per-connection native Codex identity observer')
        spec = importlib.util.spec_from_file_location('ck_codex_rpc', path)
        cls.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.module)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='ck-rpc-audit-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.project = self.root / 'project'
        self.sessions = self.root / 'sessions'
        self.project.mkdir()
        self.sessions.mkdir()
        self.events = []
        self.tracker = self.module.SessionTracker(self.project, self.sessions, self.events.append)

    def thread(self, sid=A, **overrides):
        data = dict(id=sid, cwd=str(self.project), source='cli', parentThreadId=None,
                    path=str(self.sessions / ('rollout-' + sid + '.jsonl')))
        data.update(overrides)
        return data

    def request(self, ident=1, method='thread/start', **params):
        self.tracker.client(dict(id=ident, method=method, params=params))

    def response(self, ident=1, thread=None):
        self.tracker.server(dict(id=ident, result=dict(thread=thread or self.thread())))

    def test_own_request_response_binds_even_before_transcript_exists(self):
        self.request()
        self.assertEqual(self.events[-1]['state'], 'pending')
        self.response()
        self.assertEqual(self.events[-1]['thread_id'], A)
        self.assertFalse(Path(self.events[-1]['source']).exists())
        self.assertEqual(set(self.events[-1]), {'state', 'thread_id', 'source', 'project', 'new_thread'})

    def test_only_thread_start_proves_an_empty_new_conversation(self):
        for index, method in enumerate(('thread/start', 'thread/resume', 'thread/fork'), 1):
            with self.subTest(method=method):
                self.request(index, method, **({} if method == 'thread/start' else {'threadId': A}))
                self.response(index)
                self.assertIs(self.events[-1].get('new_thread'), method == 'thread/start')

    def test_broadcast_and_unrelated_rpc_cannot_bind_or_replace(self):
        self.request(); self.response()
        for item in [dict(method='thread/started', params=dict(thread=self.thread(B))),
                     dict(id=99, result=dict(thread=self.thread(B))),
                     dict(id=1, result=dict(thread=self.thread(B)))]:
            self.tracker.server(item)
        self.assertEqual(self.events[-1]['thread_id'], A)

    def test_same_cwd_panes_use_distinct_connection_responses(self):
        other_events = []
        other = self.module.SessionTracker(self.project, self.sessions, other_events.append)
        self.request()
        other.client(dict(id=1, method='thread/start', params={}))
        other.server(dict(id=1, result=dict(thread=self.thread(B))))
        self.response()
        self.assertEqual(self.events[-1]['thread_id'], A)
        self.assertEqual(other_events[-1]['thread_id'], B)

    def test_auxiliary_ephemeral_threads_cannot_replace_the_tui_thread(self):
        self.request(); self.response()
        count = len(self.events)
        self.request(2, ephemeral=True, instructions='native background helper')
        self.tracker.server(dict(id=2, result=dict(thread=self.thread(B, path=None, ephemeral=True))))
        self.assertEqual(len(self.events), count)
        self.assertEqual(self.events[-1]['thread_id'], A)

    def test_newest_identity_request_wins_despite_reordered_responses(self):
        self.request(1)
        self.request(2)
        self.response(2, self.thread(B))
        self.response(1)
        self.assertEqual(self.events[-1]['thread_id'], B)

    def test_session_switch_clears_old_binding_before_request_is_forwarded(self):
        self.request(); self.response()
        self.request(2, 'thread/resume', threadId=B)
        self.assertEqual(self.events[-1]['state'], 'pending')
        self.tracker.server(dict(id=2, error=dict(code=-1, message='not found')))
        self.assertEqual(self.events[-1]['state'], 'invalid')
        self.assertNotIn('thread_id', self.events[-1])

    def test_resume_result_must_equal_requested_id_but_fork_may_create_id(self):
        self.request(1, 'thread/resume', threadId=B); self.response()
        self.assertEqual(self.events[-1]['state'], 'invalid')
        self.request(2, 'thread/fork', threadId=A); self.response(2, self.thread(B))
        self.assertEqual(self.events[-1]['thread_id'], B)

    def test_reject_wrong_project_subagent_path_escape_and_bad_ids(self):
        for changes in [dict(cwd=str(self.root)), dict(source={'subagent': {}}),
                        dict(source='subagent'), dict(parentThreadId=B),
                        dict(path=str(self.root / 'outside.jsonl')), dict(id='../x'),
                        dict(path=str(self.sessions / 'wrong-id.jsonl'))]:
            with self.subTest(changes=changes):
                self.request(); self.response(thread=self.thread(**changes))
                self.assertEqual(self.events[-1]['state'], 'invalid')

    def test_symlinked_transcript_outside_session_root_is_rejected(self):
        link = self.sessions / ('rollout-' + A + '.jsonl')
        link.symlink_to(self.root / ('rollout-' + A + '.jsonl'))
        self.request(); self.response()
        self.assertEqual(self.events[-1]['state'], 'invalid')

    def test_prompt_and_provider_secrets_are_never_published(self):
        secret = 'DO_NOT_PUBLISH_PROVIDER_OR_PROMPT'
        self.request(1, instructions=secret)
        thread = self.thread(); thread['preview'] = secret
        self.response(thread=thread)
        self.assertNotIn(secret, json.dumps(self.events))

    def test_unbounded_pending_requests_fail_closed(self):
        for ident in range(self.module.MAX_PENDING + 1):
            self.request(ident)
        self.response(self.module.MAX_PENDING)
        self.assertEqual(self.events[-1]['state'], 'invalid')

    def test_split_masked_frames_fragments_and_ping_keep_exact_identity(self):
        client = self.module.WebSocketObserver('client', self.tracker.client, self.tracker.invalidate)
        server = self.module.WebSocketObserver('server', self.tracker.server, self.tracker.invalidate)
        request = json.dumps(dict(id=1, method='thread/start', params={})).encode()
        body = (b'GET / HTTP/1.1\r\nUpgrade: websocket\r\n\r\n' +
                frame(request[:12], fin=False, masked=True) +
                frame(b'ping', opcode=9, masked=True) +
                frame(request[12:], opcode=0, masked=True))
        for byte in body:
            client.feed(bytes([byte]))
        reply = dict(id=1, result=dict(thread=self.thread()))
        wire = b'HTTP/1.1 101 Switching Protocols\r\n\r\n' + frame(reply)
        for index in range(0, len(wire), 7):
            server.feed(wire[index:index + 7])
        self.assertEqual(self.events[-1]['thread_id'], A)

    def test_bad_compression_binary_and_oversize_fail_closed(self):
        cases = [b'HTTP/1.1 101 OK\r\nSec-WebSocket-Extensions: permessage-deflate\r\n\r\n',
                 b'HTTP/1.1 101 OK\r\n\r\n' + frame(b'x', opcode=2),
                 b'HTTP/1.1 101 OK\r\n\r\n' + b'\x81\x7f' +
                 struct.pack('!Q', self.module.MAX_MESSAGE + 1)]
        for body in cases:
            with self.subTest(body=body[:60]):
                self.request(); self.response()
                observer = self.module.WebSocketObserver('server', self.tracker.server, self.tracker.invalidate)
                observer.feed(body)
                self.assertEqual(self.events[-1]['state'], 'invalid')

    def test_json_arrays_malformed_and_handshake_overflow_fail_closed(self):
        for body in [frame([]), frame(b'{'), b'X' * (self.module.MAX_HEADER + 1)]:
            with self.subTest(size=len(body)):
                errors = []
                observer = self.module.WebSocketObserver('server', lambda _: None, lambda: errors.append(True))
                observer.feed((b'HTTP/1.1 101 OK\r\n\r\n' if len(body) < self.module.MAX_HEADER else b'') + body)
                self.assertEqual(errors, [True])
                observer.feed(frame({}))
                self.assertEqual(errors, [True], 'a broken connection must remain untrusted')

    def test_extended_lengths_and_large_unrelated_messages_preserve_binding(self):
        self.request(); self.response()
        observer = self.module.WebSocketObserver('server', self.tracker.server, self.tracker.invalidate)
        observer.feed(b'HTTP/1.1 101 Switching Protocols\r\n\r\n')
        for length in (200, 70000):
            wire = frame(dict(id=99, result='s' * length))
            for index in range(0, len(wire), 333):
                observer.feed(wire[index:index + 333])
        self.assertEqual(self.events[-1]['thread_id'], A)

    def test_wrong_mask_and_interleaved_data_frames_fail_closed(self):
        for data in (frame({}, masked=True), frame(b'partial', fin=False) + frame({})):
            errors = []
            observer = self.module.WebSocketObserver('server', lambda _: None, lambda: errors.append(True))
            observer.feed(b'HTTP/1.1 101 Switching Protocols\r\n\r\n' + data)
            self.assertEqual(errors, [True])

    def test_shutdown_interrupts_idle_owned_connections(self):
        path = str(self.root / 'idle-upstream')
        upstream = socket.socket(socket.AF_UNIX)
        upstream.bind(path); upstream.listen(1); upstream.settimeout(5)
        self.addCleanup(upstream.close)
        peer = socket.socket(socket.AF_UNIX)
        self.addCleanup(peer.close)
        with self.module.Relay(path, self.project, self.sessions, self.events.append) as relay:
            peer.connect(relay.path)
            accepted, _ = upstream.accept()
            self.addCleanup(accepted.close)
        self.assertEqual(peer.recv(1), b'')
        self.assertTrue(all(not worker.is_alive() for worker in relay.workers))
        self.assertEqual(self.events[-1]['state'], 'invalid')

    def test_relay_keeps_native_bytes_and_cleans_its_owned_socket(self):
        path = str(self.root / 'upstream')
        upstream = socket.socket(socket.AF_UNIX)
        upstream.bind(path); upstream.listen(1)
        self.addCleanup(upstream.close)
        payload = os.urandom(131072)
        errors = []
        def echo():
            try:
                with upstream.accept()[0] as peer:
                    while True:
                        part = peer.recv(65536)
                        if not part: break
                        peer.sendall(part)
            except OSError as error:
                errors.append(str(error))
        worker = threading.Thread(target=echo, daemon=True); worker.start()
        with self.module.Relay(path, self.project, self.sessions, self.events.append) as relay:
            owned = Path(relay.path)
            self.assertEqual(owned.stat().st_mode & 0o777, 0o600)
            self.assertEqual(owned.parent.stat().st_mode & 0o777, 0o700)
            with socket.socket(socket.AF_UNIX) as peer:
                peer.settimeout(5); peer.connect(relay.path)
                writer = threading.Thread(target=peer.sendall, args=(payload,), daemon=True)
                writer.start()
                received = b''
                while len(received) < len(payload):
                    part = peer.recv(65536)
                    self.assertTrue(part); received += part
                self.assertEqual(received, payload)
                writer.join(timeout=3)
                self.assertFalse(writer.is_alive())
        worker.join(timeout=3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(errors, [])
        self.assertFalse(owned.exists())
        self.assertFalse(owned.parent.exists())
        self.assertEqual(self.events[-1]['state'], 'invalid')


if __name__ == '__main__':
    unittest.main()
