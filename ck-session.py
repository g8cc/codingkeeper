#!/usr/bin/env python3
"""Durable TUI identities tied to pane, generation, attempt and live processes.

A managed pending/invalid/missing binding is deliberately empty. Consumers must
not replace it with a newest or unique project-directory guess.
"""
import argparse
from contextlib import contextmanager
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import re
import select
import signal
import socket
import time
import stat
import subprocess
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parent


def load_module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


birth = load_module('ck_session_process', 'ck-review-process.py').identity


def alive(pid, started):
    try:
        return bool(started) and birth(pid) == started
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def read(path):
    try:
        if path.parent.is_symlink():
            return {}
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as source:
            if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                return {}
            raw = source.read(65537)
        if len(raw) > 65536:
            return {}
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}


def atomic(path, data):
    fd, temporary = tempfile.mkstemp(prefix='.session-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as output:
            json.dump(data, output, ensure_ascii=False)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def disconnected_screen(text):
    """Only live footer/error rows count. Transcript mentions above the composer do not."""
    rows = [line.strip() for line in text.rstrip().splitlines()[-3:] if line.strip()]
    return any(re.match(r'^(?:(?:⌃|ctrl\+|\^)r\s+reconnect\b|'
                        r'(?:■\s*)?automatic reconnect (?:failed|timed out)\b|'
                        r'(?:[■›»]\s*)?this conversation is (?:read-only or )?unavailable\b)',
                        line, re.I) for line in rows[-2:])


def park_transport():
    load_module('ck_transport_leaf', 'ck-leaf.py').transport_park()


def recovery_screen(text, cursor):
    """Require the live empty composer and a known footer, never scrollback."""
    lines = text.rstrip().splitlines()
    x, y, visible = cursor
    if (visible != 1 or x != 2 or not 0 <= y < len(lines) - 2 or
            lines[y].rstrip() not in ('› Ask Codex to do anything', '» Ask Codex to do anything') or
            lines[y + 1].strip() or len(lines) - y > 6 or
            any('to interrupt' in line or line.lstrip().startswith(('›', '»')) for line in lines[y + 2:])):
        return ''
    footer = lines[-1].strip()
    if re.fullmatch(r'(?:⌃|ctrl\+|\^)r\s+reconnect\s+·\s+(?:⌃|ctrl\+|\^)c\s+quit', footer, re.I):
        return 'reconnect'
    if '? for shortcuts' in footer and not disconnected_screen(text):
        return 'ready'
    return ''


def check_input(pane, owner, generation, text):
    """0 permits input, 1 waits for managed recovery, 2 latches an unmanaged loss."""
    path = Path('.codingkeeper') / ('session-' + pane.lstrip('%') + '.json')
    if not os.path.lexists(path):
        return 2 if disconnected_screen(text) else 0
    data = read(path)
    if not data or not owner or not re.fullmatch(r'%[0-9]+', pane):
        return 1
    binding = Binding('.', 'codex', pane, owner, generation or data.get('generation', ''))
    record = binding.current()
    if disconnected_screen(text) or record.get('state') != 'bound' or record.get('disconnect'):
        return 1
    return 0 if binding.source(for_feed=True) else 1


def mark_loss(record):
    # Never move the anchor or reset retry limits on a second EOF. A normal
    # /new is only pending and must not be mistaken for a transport loss.
    if not record.get('disconnect'):
        record['disconnect'] = uuid.uuid4().hex
    # Backfill an anchor for records written by the previous release. Transport
    # loss stays a waiting state, not a permanent halt, so a later reconnect can
    # still be acknowledged without asking the user to reburn the task.
    anchor = record.get('recovery')
    if (not isinstance(anchor, dict) or not anchor.get('source') or
            not anchor.get('thread_id')):
        record['recovery'] = dict(thread_id=record.get('thread_id'), source=record.get('source'),
                                  since=time.time(), retries=0)


class Binding:
    def __init__(self, project, tool, pane, owner, generation):
        if (tool != 'codex' or not re.fullmatch(r'%[0-9]+', pane) or
                not str(owner).isdecimal() or int(owner) <= 1 or
                not re.fullmatch('[a-f0-9]{32}', generation)):
            raise ValueError('invalid managed session identity')
        self.project = os.path.realpath(project)
        self.directory = Path(self.project) / '.codingkeeper'
        self.path = self.directory / ('session-' + pane[1:] + '.json')
        self.base = dict(schema=1, project=self.project, tool=tool, pane=pane,
                         owner=int(owner), owner_birth=birth(int(owner)), generation=generation)

    @contextmanager
    def locked(self):
        if self.directory.is_symlink():
            raise ValueError('session state directory cannot be a symlink')
        self.directory.mkdir(mode=0o700, exist_ok=True)
        fd = os.open(self.path.with_suffix('.lock'), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'a') as lock:
            if not stat.S_ISREG(os.fstat(lock.fileno()).st_mode):
                raise ValueError('session lock is not a regular file')
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def matches(self, record):
        return all(record.get(key) == value for key, value in self.base.items())

    def current(self, attempt=None):
        record = read(self.path)
        if (not self.matches(record) or not alive(record.get('owner'), record.get('owner_birth')) or
                (attempt is not None and record.get('attempt') != attempt)):
            return {}
        return record

    def relay_current(self, attempt):
        # A probe error cannot authorize a read/write (see current/source),
        # but it isn't evidence that an established connection should die.
        record = read(self.path)
        if (not self.matches(record) or record.get('attempt') != attempt or
                record.get('observer') != os.getpid()):
            return False
        try:
            return all(birth(record[key]) == record[key + '_birth']
                       for key in ('owner', 'supervisor', 'observer'))
        except (ProcessLookupError, ValueError, KeyError):
            return False
        except (OSError, subprocess.SubprocessError):
            return True

    def prepare(self):
        with self.locked():
            if not alive(self.base['owner'], self.base['owner_birth']):
                raise ProcessLookupError('pane owner is no longer alive')
            previous = read(self.path)
            if (previous and self.matches(previous) and previous.get('state') == 'bound' and
                    previous.get('generation') == self.base['generation'] and
                    alive(previous.get('owner'), previous.get('owner_birth'))):
                raise ValueError('pane generation is already actively bound')
            if (previous and re.fullmatch(r'[a-f0-9]{32}', str(previous.get('generation', ''))) and
                    previous.get('generation') != self.base['generation'] and
                    alive(previous.get('owner'), previous.get('owner_birth'))):
                raise ValueError('another live pane generation owns this binding slot')
            atomic(self.path, dict(self.base, state='pending', attempt=''))

    def begin(self, previous=None):
        with self.locked():
            record = self.current(previous)
            if not record or (previous is not None and
                              (record.get('supervisor') != os.getpid() or
                               record.get('supervisor_birth') != birth(os.getpid()))):
                raise ValueError('session generation is no longer current')
            attempt = uuid.uuid4().hex
            pending = dict(self.base, state='pending', attempt=attempt,
                           supervisor=os.getpid(), supervisor_birth=birth(os.getpid()))
            # A dead observer may never publish invalid. Its replacement must
            # block admission before it can publish a fresh thread binding.
            if previous is not None or record.get('disconnect'):
                mark_loss(record)
                pending.update(disconnect=record['disconnect'], recovery=record.get('recovery', {}))
            if record.get('recovered'):
                pending['recovered'] = record['recovered']
            atomic(self.path, pending)
            return attempt

    def claim(self, attempt):
        with self.locked():
            record = self.current(attempt)
            if (not record or not alive(record.get('supervisor'), record.get('supervisor_birth')) or
                    record['supervisor'] not in (os.getpid(), os.getppid())):
                return False
            if record.get('observer') and not (record['observer'] == os.getpid() and
                                               record.get('observer_birth') == birth(os.getpid())):
                return False
            record.update(observer=os.getpid(), observer_birth=birth(os.getpid()))
            atomic(self.path, record)
            return True

    def publish(self, attempt, event):
        with self.locked():
            record = self.current(attempt)
            if (not record or not alive(record.get('supervisor'), record.get('supervisor_birth')) or
                    record.get('observer') != os.getpid() or record.get('observer_birth') != birth(os.getpid())):
                return False
            state = event.get('state')
            if state not in ('pending', 'bound', 'invalid'):
                state = 'invalid'
            if state == 'invalid' or event.get('reconnect') is True:
                mark_loss(record)
            for key in ('source', 'thread_id', 'new_thread'):
                record.pop(key, None)
            record['state'] = state
            if state == 'bound':
                sid, source = event.get('thread_id'), event.get('source')
                try:
                    valid = (isinstance(sid, str) and str(uuid.UUID(sid)) == sid and
                             isinstance(source, str) and len(source) <= 4096 and Path(source).is_absolute() and
                             event.get('project') == self.project)
                except ValueError:
                    valid = False
                if valid:
                    record.update(thread_id=sid, source=source, new_thread=event.get('new_thread') is True)
                else:
                    record['state'] = 'invalid'
            if record['state'] == 'invalid':
                mark_loss(record)
            atomic(self.path, record)
            return True

    def heal(self, seen, screen, retry):
        """Only the owning supervisor can retry its PTY or reopen admission."""
        if not seen.get('disconnect') or self.project != os.path.realpath('.'):
            return False
        with self.locked():
            record = self.current(seen['attempt'])
            if (record != seen or record.get('supervisor') != os.getpid() or
                    record.get('supervisor_birth') != birth(os.getpid()) or
                    not alive(record.get('observer'), record.get('observer_birth')) or
                    os.path.lexists(self.directory / 'loop.halt')):
                return False
            anchor = record.get('recovery') or {}
            if (not anchor.get('source') or not anchor.get('thread_id') or
                    load_module('ck_recovery_interaction', 'ck-interaction.py').active()):
                return False
            if screen == 'ready' and record.get('state') == 'bound':
                if (anchor['thread_id'] != record.get('thread_id') or
                        anchor['source'] != self.source()):
                    return False
                record['recovered'] = record.pop('disconnect')
                record.pop('recovery')
                atomic(self.path, record)
                return True
            if screen == 'reconnect' and record['state'] in ('invalid', 'pending'):
                count = anchor['retries']
                now = time.time()
                if 0 <= count < 3 and now - anchor.get('last', anchor['since']) >= (3, 10, 30)[count]:
                    # Reserve before writing. Even a failed write must not loop.
                    anchor.update(retries=count + 1, last=now)
                    atomic(self.path, record)
                    if not os.path.lexists(self.directory / 'loop.halt'):
                        retry()
            return False

    def park_disconnect(self, attempt):
        """Acknowledge only this live attempt, after its pause is durable."""
        if os.path.realpath('.') != self.project:
            raise ValueError('transport pause requires the bound project')
        with self.locked():
            record = self.current(attempt)
            if not record.get('disconnect'):
                return False
            park_transport()
            record.pop('disconnect')
            record.pop('recovery', None)
            atomic(self.path, record)
            return True

    def source(self, *, for_feed=False):
        record = self.current()
        if (record.get('state') != 'bound' or
                (for_feed and (record.get('disconnect') or os.path.lexists(self.directory / 'loop.halt'))) or
                not alive(record.get('supervisor'), record.get('supervisor_birth')) or
                not alive(record.get('observer'), record.get('observer_birth'))):
            return ''
        source, sid = record.get('source'), record.get('thread_id')
        if not isinstance(source, str) or not isinstance(sid, str):
            return ''
        home = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')
        # A thread/start response identifies a new main thread before Codex
        # creates its transcript. Only admission may use that absent path;
        # watchers and completion consumers still require on-disk metadata.
        if for_feed and record.get('new_thread') is True and not os.path.lexists(source):
            path = Path(source)
            try:
                if (path.is_absolute() and path.name.endswith('-' + sid + '.jsonl') and
                        path.resolve().is_relative_to((home / 'sessions').resolve())):
                    return source
            except (OSError, ValueError, RuntimeError):
                pass
            return ''
        watcher = load_module('ck_binding_metadata', 'ck-watcher.py')
        meta = watcher.codex_metadata(source, home / 'sessions')
        if (not meta or meta.get('id') != sid or os.path.realpath(meta['cwd']) != self.project or
                meta.get('parentThreadId')):
            return ''
        return source

    def rotation_source(self, previous, attempt):
        """Only a new thread/start on this live relay can receive the handoff."""
        with self.locked():
            record = self.current(attempt or None)
            source = self.source(for_feed=bool(attempt)) if record else ''
            if not source or not previous:
                return ''
            if not attempt:
                return record['attempt'] if source == previous else ''
            if (source == previous or record.get('new_thread') is not True or
                    previous.endswith('-' + record['thread_id'] + '.jsonl') or os.path.lexists(source)):
                return ''
            return source

    def close(self, attempt):
        with self.locked():
            record = self.current(attempt)
            if not record or record.get('supervisor') != os.getpid() or record.get('supervisor_birth') != birth(os.getpid()):
                return False
            for key in ('source', 'thread_id', 'new_thread', 'observer', 'observer_birth'):
                record.pop(key, None)
            record['state'] = 'invalid'
            atomic(self.path, record)
            return True

    def release(self, attempt=None):
        with self.locked():
            record = self.current(attempt)
            if not record or (attempt is None and record.get('attempt', '') != ''):
                return False
            self.path.unlink(missing_ok=True)
            return True


def relay_command(command, relay_path, project):
    """Select the relay and preserve native arguments except incompatible resume flags."""
    values = {'-c', '--config', '-m', '--model', '-C', '--cd', '-p', '--profile', '-s', '--sandbox',
              '-a', '--ask-for-approval', '--enable', '--disable', '--add-dir', '--image', '-i',
              '--remote-auth-token-env', '--local-provider'}
    permission_values = {'-s', '--sandbox', '-a', '--ask-for-approval'}
    permission_modes = {'--dangerously-bypass-approvals-and-sandbox', '--approve-for-me',
                        '--full-auto', '--yolo'}
    kept, permission_positions = [], set()
    remote, direct, has_cd, operation = None, False, False, None
    index = 1
    while index < len(command):
        arg = command[index]
        if arg == '--':
            kept.extend(command[index:])
            break
        if arg in values:
            if index + 1 >= len(command):
                raise ValueError('incomplete native option')
            has_cd = has_cd or arg in ('-C', '--cd')
            if arg in permission_values:
                permission_positions.update((len(kept), len(kept) + 1))
            kept.extend(command[index:index + 2]); index += 2; continue
        if arg == '--no-daemon':
            direct = True
        elif arg == '--remote' or arg.startswith('--remote='):
            if remote is not None:
                raise ValueError('multiple native endpoints')
            if arg == '--remote':
                index += 1
                if index >= len(command):
                    raise ValueError('missing native endpoint')
                remote = command[index]
            else:
                remote = arg.split('=', 1)[1]
        else:
            has_cd = has_cd or arg.startswith('--cd=') or (arg.startswith('-C') and len(arg) > 2)
            if (arg.split('=', 1)[0] in permission_values or arg in permission_modes or
                    (len(arg) > 2 and arg[:2] in ('-s', '-a') and not arg.startswith('--'))):
                permission_positions.add(len(kept))
            if operation is None and not arg.startswith('-'):
                operation = arg
            kept.append(arg)
        index += 1
    if operation == 'resume':
        # The remote thread owns its existing permissions. Codex rejects CLI
        # permission overrides on resume, including options inherited from the
        # original new-thread invocation during provider recovery. Keep new
        # thread policies and anything after the prompt separator unchanged.
        kept = [arg for index, arg in enumerate(kept) if index not in permission_positions]
    if remote is not None:
        if not remote.startswith('unix://'):
            raise ValueError('native endpoint cannot be observed locally')
        remote = remote[7:] or None
        if remote is not None and not Path(remote).is_absolute():
            raise ValueError('native Unix endpoint is not absolute')
    options = ['--remote', 'unix://' + str(relay_path)]
    if not has_cd:
        options += ['--cd', project]
    return command[:1] + options + kept, remote, direct


class CodexTransport:
    """Own a separate relay process; the supervisor never forks with relay threads."""
    def __init__(self, binding, attempt, command, environment):
        self.binding, self.attempt = binding, attempt
        self.command, self.environment = list(command), environment
        self.process = None
        self.path = self.listener = self.directory = None
        self.server = self.upstream = None
        self.retries = []

    def _backend(self):
        executable = self.command[0]
        _, remote, direct = relay_command(self.command, '/unused', self.binding.project)
        options = dict(cwd=self.binding.project, env=self.environment, stdin=subprocess.DEVNULL)
        if remote:
            upstream = remote
        else:
            upstream = str(Path(self.directory.name) / 'backend')
            self.server = subprocess.Popen([executable, 'app-server', '--listen', 'unix://' + upstream],
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                           start_new_session=True, **options)
            deadline = time.monotonic() + 10
            while not Path(upstream).exists() and time.monotonic() < deadline:
                if self.server.poll() is not None:
                    break
                time.sleep(.025)
        if not isinstance(upstream, str) or not Path(upstream).is_absolute():
            raise ValueError('native Unix endpoint unavailable')
        # Pin the selected target once. Never remove or reconfigure an external server.
        upstream = str(Path(upstream).resolve(strict=True))
        if not stat.S_ISSOCK(os.stat(upstream, follow_symlinks=False).st_mode):
            raise ValueError('native Unix endpoint unavailable')
        return upstream

    def _observe(self):
        base = self.binding.base
        fd = self.listener.fileno()
        args = [sys.executable, str(ROOT / 'ck-session.py'), 'relay', base['tool'], base['pane'],
                str(base['owner']), base['generation'], base['project'], self.attempt,
                self.upstream, str(fd)]
        self.process = subprocess.Popen(args, cwd=self.binding.project, env=self.environment,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, pass_fds=(fd,),
                                        stderr=subprocess.DEVNULL, start_new_session=True)
        if (not select.select([self.process.stdout], [], [], 5)[0] or
                os.read(self.process.stdout.fileno(), 1) != b'1' or self.process.poll() is not None):
            raise ValueError('native relay did not become ready')

    def start(self):
        try:
            help_result = subprocess.run([self.command[0], '--help'], env=self.environment,
                                         stdin=subprocess.DEVNULL, capture_output=True,
                                         text=True, timeout=5)
            if help_result.returncode or '--remote' not in help_result.stdout:
                raise ValueError('native CLI does not support an observable transport')
            # Retain the listening descriptor across observer deaths. An early
            # native reconnect queues here even before the supervisor polls.
            self.directory = tempfile.TemporaryDirectory(prefix='ck-rpc-', dir='/tmp')
            self.upstream = self._backend()
            self.path = str(Path(self.directory.name) / 's')
            self.listener = socket.socket(socket.AF_UNIX)
            self.listener.bind(self.path)
            os.chmod(self.path, 0o600)
            self.listener.listen(4)
            self.retries.clear()
            self._observe()
            return self.rewrite(self.command)
        except BaseException:
            self.close()
            raise

    def maintain(self):
        """Reap and replace a dead observer only. Never launch a second TUI or send input."""
        if self.listener is None or (self.server is not None and self.server.poll() is not None):
            return False
        if self.process is not None and self.process.poll() is None:
            return True
        now = time.monotonic()
        self.retries = [t for t in self.retries if now - t < 60]
        if len(self.retries) >= 3 or (self.retries and now - self.retries[-1] < 1):
            return False
        self.retries.append(now)
        try:
            self._stop_observer()
            self.attempt = self.binding.begin(previous=self.attempt)
            self._observe()
            return True
        except (OSError, ValueError, subprocess.SubprocessError):
            self._stop_observer()
            return False

    def rewrite(self, command):
        if not self.path:
            raise ValueError('native relay is not ready')
        return relay_command(list(command), self.path, self.binding.project)[0]

    def restart(self, command, environment):
        # A running app-server caches provider settings. Resume through a fresh
        # private server rather than reconnecting to that server or restarting a
        # shared daemon. Command validation happens before stopping this relay.
        command = list(command)
        _rewritten, remote, direct = relay_command(command, '/unused', self.binding.project)
        if remote:
            raise ValueError('external native servers cannot be reconfigured here')
        if not direct:
            command = command[:1] + ['--no-daemon'] + command[1:]
        self.close()
        self.command, self.environment = command, dict(environment)
        self.attempt = self.binding.begin()
        return self.start()

    def close(self):
        self.path = None
        state_error = None
        try:
            if self.process is None:
                # Capability probing failed before this helper owned a transport;
                # release only this attempt so the established legacy observer can run.
                self.binding.release(self.attempt)
            else:
                self.binding.close(self.attempt)  # Invalidate before normal stop.
        except BaseException as error:
            state_error = error
        try:
            self._stop_observer()
        finally:
            if self.listener is not None:
                self.listener.close()
                self.listener = None
            try:
                if self.server is not None:
                    stop_owned_server(self.server)
                    self.server = None
            finally:
                if self.directory is not None:
                    self.directory.cleanup()
                    self.directory = None
        if state_error is not None:
            raise state_error

    def _stop_observer(self):
        process_error = None
        if self.process is not None:
            process = self.process
            try:
                if process.stdin:
                    process.stdin.close()
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=3)
            except BaseException as error:
                process_error = error
                try:
                    process.kill(); process.wait(timeout=3)
                except BaseException:
                    pass
            finally:
                if process.stdout:
                    process.stdout.close()
                self.process = None
        if process_error is not None:
            raise process_error


def stop_owned_server(process):
    # Only the exact Popen group created here, never a shared native daemon.
    try:
        os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=3)
        # An exited leader may leave descendants in its explicitly owned group.
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    except ProcessLookupError:
        process.wait(timeout=3)


def serve_relay(arguments):
    tool, pane, owner, generation, project, attempt, upstream, descriptor = arguments
    binding = Binding(project, tool, pane, owner, generation)
    if not binding.claim(attempt):
        raise ValueError('native relay attempt is obsolete')
    stopped = [False]
    def shutdown(_signum, _frame):
        stopped[0] = True
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, shutdown)
    try:
        rpc = load_module('ck_session_rpc', 'ck-codex-rpc.py')
        home = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')
        listener = socket.socket(fileno=int(descriptor))
        with rpc.Relay(upstream, project, home / 'sessions',
                       lambda event: binding.publish(attempt, event), listener=listener) as relay:
            os.write(sys.stdout.fileno(), b'1')
            while not stopped[0] and relay.acceptor.is_alive() and binding.relay_current(attempt):
                if select.select([sys.stdin], [], [], .25)[0] and not os.read(sys.stdin.fileno(), 1):
                    break
    finally:
        binding.publish(attempt, dict(state='invalid'))


def main():
    if sys.argv[1:2] == ['check-input']:
        try:
            return check_input(*sys.argv[2:], sys.stdin.read())
        except (OSError, ValueError, TypeError, subprocess.SubprocessError):
            return 1
    if sys.argv[1:2] == ['relay']:
        serve_relay(sys.argv[2:])
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('prepare', 'select', 'select-feed', 'release', 'rotation'))
    parser.add_argument('tool')
    parser.add_argument('pane')
    parser.add_argument('owner')
    parser.add_argument('generation')
    parser.add_argument('project')
    parser.add_argument('--previous', default='')
    parser.add_argument('--attempt', default='')
    args = parser.parse_args()
    if args.operation in ('select', 'select-feed') and not args.generation:
        return 3  # Explicit unmanaged/legacy path; not an empty managed result.
    try:
        binding = Binding(args.project, args.tool, args.pane, args.owner, args.generation)
        if args.operation == 'prepare':
            binding.prepare()
        elif args.operation == 'rotation':
            value = binding.rotation_source(args.previous, args.attempt)
            if not value:
                return 1
            sys.stdout.write(value)
        elif args.operation == 'release':
            binding.release()
        else:
            sys.stdout.write(binding.source(for_feed=args.operation == 'select-feed'))
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        if args.operation not in ('select', 'select-feed'):
            print('CodingKeeper: session binding could not be prepared', file=sys.stderr)
            return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
