#!/usr/bin/env python3
"""Observe exact Codex TUI RPC identity while relaying native bytes unchanged.

This module does not start/stop a daemon, choose a conversation, or retain RPC
bodies. Its caller owns transport selection and durable pane-generation state.
Only responses correlated with this connection's own identity requests can bind.
"""
import json
import os
from pathlib import Path
import socket
import struct
import tempfile
import threading
import uuid

MAX_HEADER = 65536
MAX_MESSAGE = 8 * 1024 * 1024
MAX_PENDING = 128


def thread_id(value):
    if not isinstance(value, str):
        return False
    try:
        return str(uuid.UUID(value)) == value
    except ValueError:
        return False


def rpc_id(value):
    if type(value) not in (str, int) or (isinstance(value, str) and len(value) > 512):
        return None
    return type(value), value


class SessionTracker:
    def __init__(self, project, sessions, on_change):
        self.project = os.path.realpath(project)
        self.sessions = Path(sessions).resolve()
        self.on_change = on_change
        self.pending = {}
        self.serial = 0
        self.broken = False
        self.lock = threading.RLock()

    def publish(self, state, **values):
        self.on_change(dict(state=state, **values))

    def invalidate(self):
        with self.lock:
            if not self.broken:
                self.broken = True
                self.pending.clear()
                self.publish('invalid')

    def client(self, message):
        with self.lock:
            if self.broken or not isinstance(message, dict):
                return
            method = message.get('method')
            if method not in ('thread/start', 'thread/resume', 'thread/fork'):
                return
            params = message.get('params', {})
            if method == 'thread/start' and isinstance(params, dict) and params.get('ephemeral') is True:
                return  # Native structured helpers share the TUI connection.
            self.serial += 1
            self.publish('pending')  # Persist before forwarding a session switch.
            ident = rpc_id(message.get('id'))
            params = message.get('params', {})
            if ident is None or not isinstance(params, dict) or ident in self.pending:
                self.invalidate()
                return
            desired = params.get('threadId') if method != 'thread/start' else None
            if method != 'thread/start' and not thread_id(desired):
                self.publish('invalid')
                return
            if len(self.pending) >= MAX_PENDING:
                self.invalidate()
                return
            # Do not retain prompts, config overrides, or the original message.
            self.pending[ident] = self.serial, method, desired

    def validated_thread(self, value):
        if not isinstance(value, dict) or not thread_id(value.get('id')):
            return None
        sid, cwd, source = value['id'], value.get('cwd'), value.get('source')
        if (not isinstance(cwd, str) or not Path(cwd).is_absolute() or
                os.path.realpath(cwd) != self.project or value.get('parentThreadId') or value.get('ephemeral') is True or
                not isinstance(source, str) or source.lower().startswith('subagent')):
            return None
        path = value.get('path')
        if not isinstance(path, str) or not Path(path).is_absolute():
            return None
        path = Path(path)
        if not path.name.endswith('-' + sid + '.jsonl'):
            return None
        try:
            path.resolve().relative_to(self.sessions)
        except (ValueError, OSError, RuntimeError):
            return None
        # Native thread/start can precede materialization. The consumer must
        # independently validate transcript metadata when the file appears.
        return dict(thread_id=sid, source=str(path), project=self.project)

    def server(self, message):
        with self.lock:
            if self.broken or not isinstance(message, dict) or 'method' in message:
                return
            request = self.pending.pop(rpc_id(message.get('id')), None)
            if request is None or request[0] != self.serial:
                return  # Ignore broadcasts, unrelated RPCs, and late old replies.
            serial, method, desired = request
            result = message.get('result')
            selected = self.validated_thread(result.get('thread')) if isinstance(result, dict) and 'error' not in message else None
            if selected is None or (method == 'thread/resume' and selected['thread_id'] != desired):
                self.publish('invalid')
                return
            self.publish('bound', new_thread=(method == 'thread/start'), **selected)


class WebSocketObserver:
    """Bounded RFC 6455 observer; unsupported input invalidates identity only."""
    def __init__(self, direction, on_message, on_error):
        if direction not in ('client', 'server'):
            raise ValueError('invalid websocket direction')
        self.client = direction == 'client'
        self.on_message, self.on_error = on_message, on_error
        self.buffer = bytearray()
        self.fragments = None
        self.headers = True
        self.disabled = False

    def fail(self):
        if not self.disabled:
            self.disabled = True
            self.buffer.clear()
            self.fragments = None
            self.on_error()

    def feed(self, data):
        if self.disabled:
            return
        for offset in range(0, len(data), 65536):
            self.buffer.extend(data[offset:offset + 65536])
            self.parse()
            if self.disabled:
                return

    def parse(self):
        if self.headers:
            end = self.buffer.find(b'\r\n\r\n')
            if end < 0:
                if len(self.buffer) > MAX_HEADER:
                    self.fail()
                return
            header = bytes(self.buffer[:end])
            if end > MAX_HEADER or not header.startswith(b'GET ' if self.client else b'HTTP/1.1 101 '):
                self.fail(); return
            if not self.client and any(line.lower().startswith(b'sec-websocket-extensions:')
                                       for line in header.split(b'\r\n')[1:]):
                self.fail(); return
            del self.buffer[:end + 4]
            self.headers = False
        while len(self.buffer) >= 2:
            first, second = self.buffer[:2]
            fin, opcode, masked, size = bool(first & 0x80), first & 15, bool(second & 0x80), second & 127
            if first & 0x70 or masked != self.client:
                self.fail(); return
            cursor = 2
            extra = 2 if size == 126 else 8 if size == 127 else 0
            if len(self.buffer) < cursor + extra:
                return
            if extra:
                size = struct.unpack('!H' if extra == 2 else '!Q', self.buffer[cursor:cursor + extra])[0]
                cursor += extra
            if size > MAX_MESSAGE or (opcode >= 8 and (not fin or size > 125)):
                self.fail(); return
            key = bytes(self.buffer[cursor:cursor + 4]) if masked else b''
            cursor += 4 if masked else 0
            if len(self.buffer) < cursor + size:
                return
            body = bytes(self.buffer[cursor:cursor + size])
            del self.buffer[:cursor + size]
            if masked:
                body = bytes(value ^ key[index % 4] for index, value in enumerate(body))
            if opcode in (9, 10):
                continue
            if opcode == 1 and self.fragments is None:
                self.fragments = bytearray()
            elif opcode != 0 or self.fragments is None:
                self.fail(); return
            if len(self.fragments) + len(body) > MAX_MESSAGE:
                self.fail(); return
            self.fragments.extend(body)
            if not fin:
                continue
            payload, self.fragments = self.fragments, None
            try:
                message = json.loads(payload)
            except (ValueError, UnicodeError, RecursionError):
                self.fail(); return
            if not isinstance(message, dict):
                self.fail(); return
            self.on_message(message)


def close_socket(value):
    try:
        value.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    value.close()


class Relay:
    """Private Unix byte relay. Each connection owns its RPC correlation state."""
    def __init__(self, upstream, project, sessions, on_change, *, listener=None):
        self.upstream = str(upstream)
        self.project, self.sessions, self.on_change = project, sessions, on_change
        self.stop = threading.Event()
        self.lock = threading.RLock()
        self.connections = {}
        self.workers = []
        self.epoch = 0
        self.errors = []
        self.temporary = None
        self.listener = listener

    def __enter__(self):
        try:
            if self.listener is None:
                self.temporary = tempfile.TemporaryDirectory(prefix='ck-rpc-', dir='/tmp')
                self.path = str(Path(self.temporary.name) / 's')
                self.listener = socket.socket(socket.AF_UNIX)
                self.listener.bind(self.path)
                os.chmod(self.path, 0o600)
                self.listener.listen(4)
            else:
                self.path = self.listener.getsockname()
            self.listener.settimeout(.2)
            self.acceptor = threading.Thread(target=self.accept, daemon=True)
            self.acceptor.start()
            return self
        except BaseException:
            if self.listener is not None:
                self.listener.close()
            if self.temporary is not None:
                self.temporary.cleanup()
            raise

    def accept(self):
        while not self.stop.is_set():
            try:
                client, _ = self.listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            backend = socket.socket(socket.AF_UNIX)
            try:
                backend.settimeout(5)
                backend.connect(self.upstream)
                backend.settimeout(None)
                with self.lock:
                    self.epoch += 1
                    epoch = self.epoch
                    for pair in self.connections.values():
                        for peer in pair:
                            close_socket(peer)
                    self.connections = {epoch: (client, backend)}
                    self.on_change(dict(state='pending', reconnect=epoch > 1))
                def changed(record, own_epoch=epoch):
                    with self.lock:
                        if own_epoch == self.epoch:
                            self.on_change(record)
                tracker = SessionTracker(self.project, self.sessions, changed)
                self.workers = [worker for worker in self.workers if worker.is_alive()]
                for direction, source, target in (('client', client, backend), ('server', backend, client)):
                    observer = WebSocketObserver(direction, getattr(tracker, direction), tracker.invalidate)
                    worker = threading.Thread(target=self.pipe,
                                              args=(source, target, observer, tracker, epoch), daemon=True)
                    self.workers.append(worker)
                    worker.start()
            except (OSError, ValueError, RuntimeError) as error:
                self.errors.append(type(error).__name__)
                close_socket(client); close_socket(backend)

    def pipe(self, source, target, observer, tracker, epoch):
        try:
            while not self.stop.is_set():
                part = source.recv(65536)
                if not part:
                    break
                observer.feed(part)
                target.sendall(part)  # Never rewrite native frames or log their bodies.
        except (OSError, ValueError, RuntimeError) as error:
            if not self.stop.is_set():
                self.errors.append(type(error).__name__)
        finally:
            try:
                tracker.invalidate()
            finally:
                close_socket(source); close_socket(target)
                with self.lock:
                    self.connections.pop(epoch, None)

    def __exit__(self, *_args):
        self.stop.set()
        self.listener.close()
        with self.lock:
            for pair in self.connections.values():
                for peer in pair:
                    close_socket(peer)
        self.acceptor.join(timeout=6)
        for worker in self.workers:
            worker.join(timeout=3)
        if self.temporary is not None:
            self.temporary.cleanup()
        if self.acceptor.is_alive() or any(worker.is_alive() for worker in self.workers):
            raise RuntimeError('native RPC relay did not stop')
