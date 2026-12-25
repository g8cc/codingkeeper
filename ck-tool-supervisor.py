#!/usr/bin/env python3
"""Keep a TUI and its exact session alive across an explicit provider change."""
import argparse
import errno
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import pty
import re
import select
import shutil
import signal
import sqlite3
import stat
import struct
import subprocess
import sys
import tempfile
import termios
import threading
import time
import tty
import uuid


def provider():
    spec = importlib.util.spec_from_file_location('ck_provider', Path(__file__).with_name('ck-provider.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def session_binding():
    path = Path(__file__).with_name('ck-session.py')
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location('ck_session', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def state_path(pane, control=False):
    if not re.fullmatch(r'%[0-9]+', pane):
        raise ValueError('invalid pane')
    directory = Path.cwd() / '.codingkeeper'
    if directory.is_symlink():
        raise ValueError('state directory cannot be a symlink')
    directory.mkdir(mode=0o700, exist_ok=True)
    return directory / (('provider-supervisor-' if control else 'provider-') + pane[1:] + '.json')


def atomic(path, data):
    fd, temporary = tempfile.mkstemp(prefix='.provider-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as output:
            json.dump(data, output, ensure_ascii=False)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_state(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd) as source:
            data = json.loads(source.read(65537))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def identity(tool, pane, owner):
    generation = os.environ.get('CK_PROVIDER_GENERATION', '')
    if tool not in ('codex', 'claude', 'pi', 'opencode') or not owner.isdigit() or int(owner) <= 1:
        raise ValueError('invalid provider recovery owner/tool')
    if not re.fullmatch('[a-f0-9]{32}', generation):
        raise ValueError('invalid provider recovery generation')
    return dict(tool=tool, pane=pane, owner=owner, project=os.path.realpath('.'), generation=generation)


def matches(record, expected):
    return all(record.get(k) == v for k, v in expected.items())


def waiting(tool, pane, owner, source):
    expected = identity(tool, pane, owner)
    control = read_state(state_path(pane, True))
    if not matches(control, expected) or control.get('phase') not in ('waiting_provider', 'restarting') or control.get('source') != source:
        return 1
    heartbeat = control.get('heartbeat', 0)
    pid = control.get('pid')
    if not isinstance(heartbeat, (int, float)) or not 0 <= time.time() - heartbeat <= 15 or not isinstance(pid, int) or pid <= 1:
        return 1
    try:
        os.kill(pid, 0)
    except OSError:
        return 1
    return 0 if pane_ready(expected) else 1


def number(name, fallback, lower, upper, integer=False):
    try:
        value = float(os.environ.get(name, str(fallback)))
        if not lower <= value <= upper:
            raise ValueError
        return int(value) if integer else value
    except (ValueError, OverflowError):
        return fallback


def record_event(tool, pane, owner, source, event, state):
    expected = identity(tool, pane, owner)
    control = read_state(state_path(pane, True))
    if not matches(control, expected):
        return 0  # No supervisor: preserve the existing watcher protocol.
    if state not in ('error', 'clear', 'clean'):
        raise ValueError('invalid provider event')
    module = provider()
    if state == 'error' and not module.error_is_provider(sys.stdin.read(32768)):
        state = 'clear'
    if state == 'error' and control.get('handled_source') == source and control.get('handled_event') == event:
        return 75
    data = dict(expected, source=source, event=event, state=state, observed_at=time.time())
    if tool == 'opencode' and (not control.get('session_id') or source != control['session_id']):
        return 0
    if tool in ('claude', 'pi'):
        session_id = control.get('session_id')
        if not isinstance(session_id, str) or not session_id:
            return 0
        if _native_session_file_id(tool, source, expected['project']) != session_id:
            return 0
    previous = read_state(state_path(pane))
    if matches(previous, expected) and all(previous.get(key) == data[key] for key in ('source', 'event', 'state')):
        data['observed_at'] = previous.get('observed_at', data['observed_at'])
    atomic(state_path(pane), data)
    if state == 'error':
        snapshot = module.snapshot(tool, cwd=expected['project'])
        if control.get('recoverable') and snapshot.get('configured') and snapshot.get('fingerprint') != control.get('disk_fingerprint'):
            # Only the supervisor knows the original CLI's in-memory overrides.
            # Wait for its acknowledgement, never infer eligibility from the
            # default config when the CLI pinned a different provider.
            deadline = time.monotonic() + min(number('CODEXC_PROVIDER_POLL', 2, .05, 60) + .5, 3)
            while time.monotonic() < deadline:
                latest = read_state(state_path(pane, True))
                if not matches(latest, expected):
                    break
                if latest.get('handled_source') == source and latest.get('handled_event') == event:
                    return 75
                time.sleep(.025)
    return 0


def recovery_view(session, expected):
    """Snapshot ownership and cursor on both sides of the capture."""
    pane = expected['pane']
    fmt = ('#{pane_id}\t#{pane_pid}\t#{@codexc_owner}\t#{@codexc_tool}\t#{@codexc_project}'
           '\t#{pane_dead}\t#{cursor_x}\t#{cursor_y}\t#{cursor_flag}')
    def query(*args):
        return subprocess.run(['tmux', *args], capture_output=True, text=True, timeout=2,
                              check=True).stdout.rstrip('\n')
    before = query('display-message', '-p', '-t', pane, fmt)
    fields = before.split('\t')
    if len(fields) != 9 or fields[:-3] != [pane, expected['owner'], expected['owner'], 'codex', expected['project'], '0']:
        return ''
    screen = query('capture-pane', '-p', '-t', pane)
    if before != query('display-message', '-p', '-t', pane, fmt):
        return ''
    return session.recovery_screen(screen, tuple(map(int, fields[-3:])))


def pane_ready(expected):
    try:
        os.kill(int(expected['owner']), 0)
        for option, value in (('@codexc_owner', expected['owner']),
                              ('@codexc_tool', expected['tool']),
                              ('@codexc_project', expected['project'])):
            result = subprocess.run(['tmux', 'show-option', '-p', '-v', '-t', expected['pane'], option],
                                    capture_output=True, text=True, timeout=2)
            if result.returncode or result.stdout.strip() != value:
                return False
        screen = subprocess.run(['tmux', 'capture-pane', '-p', '-t', expected['pane']],
                                capture_output=True, text=True, timeout=2)
        if screen.returncode:
            return False
        text = screen.stdout.lower()
        if expected['tool'] == 'codex':
            session = session_binding()
            if session and session.disconnected_screen(text):
                return False
        if expected['tool'] == 'opencode':
            return 'ctrl+p commands' in text
        return 'to interrupt' not in text
    except (OSError, subprocess.SubprocessError):
        return False


def spawn(command, env):
    child, master = pty.fork()
    if child == 0:
        try:
            os.execvpe(command[0], command, env)
        except OSError:
            os.write(2, b'CodingKeeper: cannot start configured tool\n')
            os._exit(127)
    return child, master


def stop(child, master=None):
    # A native TUI can block in kernel exit while its final terminal writes
    # fill the PTY. Keep reading our own master during bounded termination;
    # the main event loop is paused here and cannot drain it for us.
    def drain(timeout=0):
        if master is None:
            return False
        try:
            if select.select([master], [], [], timeout)[0]:
                return bool(os.read(master, 65536))
        except (OSError, ValueError):
            pass  # A closed/hung-up PTY must not prevent child cleanup.
        return False

    # pty.fork created this session/group. Never signal a PID from state files.
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(child, sig)
        except ProcessLookupError:
            break
        except PermissionError:
            # Darwin can reject a final KILL when only zombie members remain.
            groups = subprocess.run(['ps', '-axo', 'pgid=,stat='], capture_output=True,
                                    text=True, timeout=3, check=True)
            if any(len(parts := row.split()) == 2 and parts[0] == str(child) and not parts[1].startswith('Z')
                   for row in groups.stdout.splitlines()):
                raise
            break
        if sig == signal.SIGTERM:
            # Preserve the existing grace period and final group KILL so
            # descendants cannot survive a leader that exits first.
            grace = time.monotonic() + .15
            while time.monotonic() < grace:
                if not drain(.025):
                    time.sleep(.025)
            try:
                os.waitpid(child, os.WNOHANG)
            except ChildProcessError:
                pass
    # A Darwin process can remain in kernel exit even after KILL. Never
    # leave the supervisor blocked in waitpid: restore the terminal and state
    # while reporting that this exact owned child could not yet be reaped.
    deadline = time.monotonic() + 3
    while True:
        drain()
        try:
            if os.waitpid(child, os.WNOHANG)[0]:
                return
        except ChildProcessError:
            return
        if time.monotonic() >= deadline:
            raise subprocess.TimeoutExpired('owned CLI process group', 3)
        time.sleep(.025)


def resize(master):
    try:
        size = fcntl.ioctl(0, termios.TIOCGWINSZ, struct.pack('HHHH', 24, 80, 0, 0))
        fcntl.ioctl(master, termios.TIOCSWINSZ, size)
    except OSError:
        pass


def emit(message):
    os.write(1, ('\r\n[CodingKeeper] ' + message + '\r\n').encode())


def opencode_session(command):
    """Return a pane-owned OpenCode ID; never infer it from project history."""
    args = list(command[1:])
    explicit = ''
    ambiguous = False
    subcommands = {'acp', 'agent', 'api', 'auth', 'debug', 'export', 'import', 'mcp', 'mini',
                   'models', 'plugin', 'reload', 'run', 'serve', 'service', 'session', 'stats',
                   'uninstall', 'update', 'upgrade'}
    value_options = {'--server', '--prompt', '--log-level', '--completions'}
    index = 0
    while index < len(args):
        arg = args[index]
        if arg in ('--', '--help', '-h', '--version', '-v'):
            return '', False
        if arg in ('--session', '-s'):
            if index + 1 < len(args):
                explicit = args[index + 1]
                index += 1
            else:
                return '', False
        elif arg.startswith('--session=') or arg.startswith('-s='):
            explicit = arg.split('=', 1)[1]
        elif arg in ('--continue', '-c', '--last'):
            ambiguous = True
        elif arg in value_options:
            if index + 1 >= len(args):
                return '', False
            index += 1
        elif arg.startswith('--') and '=' in arg:
            pass
        elif arg.startswith('-'):
            pass
        elif arg in subcommands or Path(arg).is_dir():
            return '', False
        index += 1
    if explicit:
        return explicit, False
    if ambiguous:
        return '', False
    return 'ses_' + uuid.uuid4().hex, True


def _native_session_file_id(tool, source, cwd):
    """Read one exact Claude/Pi JSONL session identity from a bounded header."""
    try:
        path = Path(source)
        project = os.path.realpath(cwd)
        if tool == 'claude':
            root = Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude') / 'projects'
            forms = (project.replace('/', '-').replace('.', '-'),)
        elif tool == 'pi':
            root = Path(os.environ.get('PI_DIR') or os.environ.get('PI_CODING_AGENT_DIR') or Path.home() / '.pi/agent') / 'sessions'
            # Current Pi wraps its encoded cwd in double dashes; retain the
            # older single-trailing-dash layout without accepting siblings.
            forms = ('--' + project.lstrip('/').replace('/', '-').replace(':', '-') + '--',
                     '-' + project.replace('/', '-') + '-')
        else:
            return ''
        root = root.resolve()
        directory = path.parent.resolve()
        if (not path.is_absolute() or not directory.is_relative_to(root) or
                not any(directory == (root / form).resolve() for form in forms)):
            return ''
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, 'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                return ''
            for _ in range(12):
                line = stream.readline(65537)
                if not line or len(line) > 65536:
                    continue
                try:
                    row = json.loads(line)
                except (ValueError, UnicodeError, RecursionError):
                    continue
                if not isinstance(row, dict):
                    continue
                if tool == 'claude':
                    if row.get('isSidechain'):
                        return ''
                    sid, project = row.get('sessionId'), row.get('cwd')
                elif tool == 'pi' and row.get('type') == 'session':
                    sid, project = row.get('id'), row.get('cwd')
                else:
                    continue
                if (isinstance(sid, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,256}', sid)
                        and isinstance(project, str) and os.path.realpath(project) == os.path.realpath(cwd)):
                    return sid
    except (OSError, ValueError, TypeError):
        return ''
    return ''


def native_session(tool, command, cwd):
    """Return (exact session ID, inject --session-id) for Claude/Pi TUI commands."""
    if tool not in ('claude', 'pi') or not command:
        return '', False
    args = list(command[1:])
    explicit = ''
    identity_requested = False
    ambiguous = False
    if tool == 'claude':
        subcommands = {'agents', 'auth', 'config', 'doctor', 'help', 'hooks', 'ide', 'install',
                       'login', 'logout', 'mcp', 'memory', 'migrate', 'permissions', 'plugin',
                       'setup', 'skills', 'update'}
        value_options = {'--session-id', '--resume', '-r', '--model', '--settings', '--agent',
                         '--append-system-prompt', '--system-prompt', '--debug', '--effort'}
        id_options = {'--session-id'}
        resume_options = {'--resume', '-r'}
        continue_options = {'--continue', '-c'}
    else:
        subcommands = {'auth', 'install', 'list', 'remove', 'uninstall', 'update', 'config'}
        value_options = {'--session-id', '--session', '--resume', '-r', '--model', '--provider',
                         '--system-prompt', '--append-system-prompt', '--thinking', '--extension', '-e',
                         '--skill', '--prompt-template', '--theme', '--mcp-config', '--name', '-n'}
        id_options = {'--session-id'}
        resume_options = {'--session', '--resume', '-r'}
        continue_options = {'--continue', '-c'}
    index = 0
    while index < len(args):
        arg = args[index]
        name, separator, inline = arg.partition('=')
        if arg in ('--help', '-h', '--version', '-v'):
            return '', False
        if not arg.startswith('-') and arg in subcommands:
            return '', False
        if arg in ('--print', '-p'):
            return '', False
        if name in id_options:
            identity_requested = True
            if separator:
                explicit = inline
            elif index + 1 < len(args):
                explicit = args[index + 1]
                index += 1
            else:
                return '', False
        elif name in resume_options:
            identity_requested = True
            if separator:
                explicit = inline
            elif index + 1 < len(args) and not args[index + 1].startswith('-'):
                value = args[index + 1]
                if tool == 'pi' and name in ('--session', '--resume') and Path(value).is_file():
                    explicit = _native_session_file_id(tool, value, cwd)
                else:
                    explicit = value
                index += 1
            else:
                ambiguous = True
        elif name in continue_options:
            ambiguous = True
        elif name in value_options and not separator:
            if index + 1 >= len(args):
                return '', False
            index += 1
        index += 1
    if explicit:
        if re.fullmatch(r'[A-Za-z0-9_-]{1,256}', explicit):
            return explicit, False
        return '', False
    if ambiguous or identity_requested:
        return '', False
    return str(uuid.uuid4()), True


def supervise(tool, pane, owner, command):
    expected = identity(tool, pane, owner)
    module = provider()
    binding = None
    attempt = None
    transport = None
    baseline = module.snapshot(tool, cwd=expected['project'], argv=command)
    fingerprint = baseline.get('fingerprint', '')
    seen = {fingerprint} if fingerprint else set()
    path, control_path = state_path(pane), state_path(pane, True)
    # Do not persist argv: it may contain an explicit key or inline env config.
    if tool == 'opencode':
        session_id, inject_session_id = opencode_session(command)
        session_flag = '--session'
    elif tool in ('claude', 'pi'):
        session_id, inject_session_id = native_session(tool, command, expected['project'])
        session_flag = '--session-id'
    else:
        session_id, inject_session_id, session_flag = '', False, ''
    control = dict(expected, fingerprint=fingerprint, recoverable=baseline.get('recoverable', True), pid=os.getpid(),
                   phase='active', heartbeat=time.time(),
                   disk_fingerprint=module.snapshot(tool, cwd=expected['project']).get('fingerprint'))
    if session_id and re.fullmatch(r'[A-Za-z0-9_-]{1,256}', session_id):
        control['session_id'] = session_id
        control['session_pending'] = bool(inject_session_id)
    else:
        session_id = ''
        inject_session_id = False
    atomic(control_path, control)
    started_at = time.time()
    atomic(path, dict(expected, state='clear', event='started', observed_at=started_at))
    launch_command = module.initial_command(tool, command, expected['project'])
    if inject_session_id:
        launch_command = launch_command[:1] + [session_flag, session_id] + launch_command[1:]
    if tool == 'codex' and os.environ.get('CK_NATIVE_BINDING', '1').lower() not in ('0', 'off', 'false', 'no'):
        try:
            session = session_binding()
            generation = os.environ.get('CK_PROVIDER_GENERATION', '')
            if session is not None and generation:
                binding = session.Binding(expected['project'], tool, pane, owner, generation)
                binding.prepare()
                attempt = binding.begin()
                transport = session.CodexTransport(binding, attempt, launch_command,
                                                   dict(os.environ, **module.launch_environment(tool, cwd=expected['project'], argv=launch_command)))
                launch_command = transport.start()
        except (OSError, ValueError, TypeError, subprocess.SubprocessError, RuntimeError):
            if transport is not None:
                transport.close()
            elif binding is not None:
                binding.release(attempt)
            binding = None
            transport = None
            # Fake/offline CLIs without --remote retain the established provider path.
    child, master = spawn(launch_command, dict(os.environ, **module.launch_environment(tool, cwd=expected['project'], argv=launch_command)))
    original_command = list(command)
    terminal = termios.tcgetattr(0) if os.isatty(0) else None
    requested_stop = [0]
    def shutdown(signum, _frame):
        requested_stop[0] = signum
    previous = {sig: signal.signal(sig, shutdown) for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    previous[signal.SIGWINCH] = signal.signal(signal.SIGWINCH, lambda *_: resize(master))
    try:
        if terminal:
            tty.setraw(0)
        resize(master)
        poll = number('CODEXC_PROVIDER_POLL', 2, .05, 60)
        budget = number('CODEXC_PROVIDER_MAX_RESTARTS', 2, 0, 10, integer=True)
        if os.environ.get('CODEXC_PROVIDER_RECOVERY', '1').lower() in ('0', 'off', 'false', 'no'):
            budget = 0
        restarts, next_check, last_input, pending = 0, 0, 0., bytearray()
        input_open, output_open, recovering = True, True, False
        notice = ''
        preparations = {}
        available = True
        next_relay_check = 0.
        while True:
            if requested_stop[0]:
                return 128 + requested_stop[0]
            exited, status = os.waitpid(child, os.WNOHANG)
            if exited:
                # Preserve the final output before returning the CLI's status.
                while output_open:
                    ready, _, _ = select.select([master], [], [], 0)
                    if not ready:
                        break
                    try:
                        output = os.read(master, 65536)
                    except OSError:
                        break
                    if not output:
                        break
                    os.write(1, output)
                return os.waitstatus_to_exitcode(status) if os.WIFEXITED(status) else 128 + os.WTERMSIG(status)
            readers = ([master] if output_open else []) + ([0] if input_open else [])
            ready, _, _ = select.select(readers, [], [], .05)
            if 0 in ready:
                data = os.read(0, 65536)
                if data:
                    last_input = time.time()
                    for value in data:
                        if value in (3, 10, 13, 21):
                            pending.clear()
                        elif value in (8, 127):
                            if pending:
                                pending.pop()
                        elif len(pending) < 65536:
                            pending.append(value)
                    os.write(master, data)
                else:
                    input_open = False
            if master in ready:
                try:
                    data = os.read(master, 65536)
                    if data:
                        os.write(1, data)
                    else:
                        output_open = False
                except OSError as error:
                    if error.errno != errno.EIO:
                        raise
                    output_open = False
            # Local transport recovery also runs during a manual pause and is
            # independent of the (possibly disabled) provider switch policy.
            now = time.monotonic()
            if transport is not None and now >= next_relay_check:
                prior = transport.attempt
                available = transport.maintain()
                if prior != transport.attempt or not available:
                    next_check = 0
                next_relay_check = now + .25
            if time.monotonic() < next_check:
                continue
            next_check = time.monotonic() + (min(2, poll) if transport is not None else poll)
            try:
                os.kill(int(owner), 0)
            except ProcessLookupError:
                return 143
            event = read_state(path)
            control.update(phase='active', heartbeat=time.time(), source='')
            if transport is not None:
                record = binding.current(transport.attempt)
                if record.get('disconnect'):
                    try:
                        anchor = record.get('recovery') or {}
                        # Let native reconnect finish first. A transient loss
                        # must not cancel the driver's in-flight reservation.
                        if available and not pending and not os.path.lexists('.codingkeeper/loop.halt'):
                            screen = recovery_view(session, expected)
                            if screen and not (requested_stop[0] or select.select([0] if input_open else [], [], [], 0)[0]):
                                # Only write to our own child PTY, never to a possibly reused tmux pane.
                                def retry():
                                    # The supervisor owns this child PTY. A readable
                                    # master only means the TUI has output; it is
                                    # not a reason to suppress Ctrl-R. Suppress
                                    # only when a human byte is waiting on stdin.
                                    if not (input_open and select.select([0], [], [], 0)[0]):
                                        os.write(master, b'\x12')
                                if binding.heal(record, screen, retry):
                                    emit('原线程已重连，继续核对当前工单回执。')
                    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
                        pass  # Inconclusive ownership, screen or disk state keeps admission closed.
                if not available or record.get('disconnect') or record.get('state') != 'bound':
                    control['phase'] = 'waiting_transport'
                    atomic(control_path, control)
                    continue
            if matches(event, expected) and event.get('state') == 'error' and baseline.get('configured') and restarts < budget:
                control.update(phase='waiting_provider', source=event.get('source', ''))
            atomic(control_path, control)
            if not matches(event, expected):
                continue
            if event.get('state') == 'clean' and recovering:
                emit('原会话已通过新 provider 完成回合。')
                recovering = False
                restarts = 0
                seen = {control['fingerprint']}
                notice = ''
            if event.get('state') == 'error' and restarts >= budget and budget > 0 and notice != 'limit':
                emit('自动切换已达上限，原会话已保留，请检查当前 provider。')
                notice = 'limit'
            if event.get('state') != 'error' or restarts >= budget:
                continue
            if baseline.get('configured') and not notice:
                emit('上游不可用；更新有效 provider 配置后将自动续接原会话。')
                notice = 'waiting'
            observed = event.get('observed_at', 0)
            if not isinstance(observed, (int, float)) or observed < started_at or observed > time.time() + 1:
                continue
            current = module.snapshot(tool, cwd=expected['project'], argv=original_command)
            updated = current.get('fingerprint')
            if not baseline.get('configured') or not current.get('configured') or not current.get('recoverable', True) or not updated or updated in seen:
                continue
            try:
                resumed = module.resume_command(tool, event.get('source', ''), original_command, expected['project'])
                if transport is not None:
                    transport.rewrite(resumed)  # Validate without replacing the backend yet.
                launch_env = dict(os.environ, **module.launch_environment(tool, cwd=expected['project'], argv=resumed))
            except (OSError, ValueError, TypeError, sqlite3.Error):
                if notice != 'unsupported':
                    emit('当前工具或会话暂无法安全自动续接，原会话已保留。')
                    notice = 'unsupported'
                continue  # Keep the original TUI when continuity is uncertain.
            control.update(handled_source=event.get('source'), handled_event=event.get('event'))
            atomic(control_path, control)
            if pending or observed < last_input or Path('.codingkeeper/loop.halt').exists():
                continue
            # Recheck after validating config and session; UI/user input wins.
            if not pane_ready(expected) or read_state(path) != event or select.select([0] if input_open else [], [], [], 0)[0]:
                continue
            if module.snapshot(tool, cwd=expected['project'], argv=original_command).get('fingerprint') != updated:
                continue
            executable = Path(shutil.which(original_command[0]) or original_command[0])
            try:
                info = executable.stat()
                preparation = (event.get('source'), event.get('event'), updated,
                               str(executable.resolve()), info.st_mtime_ns, info.st_size)
            except OSError:
                continue
            if preparation not in preparations:
                # Local CLI capability/model selection calls are bounded but
                # can outlast one loop poll. Keep the supervised wait fresh.
                heartbeat_stop = threading.Event()
                def heartbeat():
                    while not heartbeat_stop.wait(2):
                        try:
                            atomic(control_path, dict(control, heartbeat=time.time()))
                        except OSError:
                            return
                heartbeat_thread = threading.Thread(target=heartbeat, daemon=True)
                heartbeat_thread.start()
                try:
                    module.prepare_resume(tool, event.get('source', ''), original_command, expected['project'])
                    preparations[preparation] = True
                except (OSError, ValueError, TypeError, sqlite3.Error, subprocess.SubprocessError):
                    preparations[preparation] = False
                finally:
                    heartbeat_stop.set()
                    heartbeat_thread.join(timeout=1)
            if not preparations[preparation]:
                if notice != 'unsupported':
                    emit('原会话尚未确认使用新 provider，已保留当前会话。')
                    notice = 'unsupported'
                continue
            if not pane_ready(expected) or read_state(path) != event or select.select([0] if input_open else [], [], [], 0)[0]:
                continue
            if (requested_stop[0] or Path('.codingkeeper/loop.halt').exists()
                    or module.snapshot(tool, cwd=expected['project'], argv=original_command).get('fingerprint') != updated):
                continue
            if transport is not None and (binding.current(transport.attempt) != record or
                                          binding.source() != event.get('source')):
                continue
            emit('检测到 provider 配置已更新，正在恢复原会话…')
            control['phase'] = 'restarting'
            atomic(control_path, control)
            stop(child, master)
            if transport is not None:
                # All user/pane/config guards above must pass before replacing
                # the native backend. Reuse the exact resume ID with fresh config.
                resumed = transport.restart(resumed, launch_env)
            os.close(master)
            restarts += 1
            seen.add(updated)
            control['fingerprint'] = updated
            control['disk_fingerprint'] = module.snapshot(tool, cwd=expected['project']).get('fingerprint')
            atomic(control_path, control)
            atomic(path, dict(expected, state='clear', event='restart', observed_at=time.time()))
            child, master = spawn(resumed, launch_env)
            output_open = True
            resize(master)
            recovering = True
    finally:
        try:
            try:
                if transport is not None:
                    transport.close()
                elif binding is not None:
                    binding.release(attempt)
            finally:
                stop(child, master)
        finally:
            try:
                os.close(master)
            finally:
                try:
                    if terminal:
                        termios.tcsetattr(0, termios.TCSADRAIN, terminal)
                finally:
                    for sig, handler in previous.items():
                        signal.signal(sig, handler)
                    for state in (path, control_path):
                        if matches(read_state(state), expected):
                            state.unlink(missing_ok=True)


def main():
    if sys.argv[1:2] == ['waiting']:
        if len(sys.argv) != 6:
            raise ValueError('waiting requires tool pane owner source')
        return waiting(*sys.argv[2:])
    if sys.argv[1:2] == ['record']:
        if len(sys.argv) != 8:
            raise ValueError('record requires tool pane owner source event state')
        return record_event(*sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tool')
    parser.add_argument('pane')
    parser.add_argument('owner')
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    if not command:
        raise ValueError('tool command required')
    return supervise(args.tool, args.pane, args.owner, command)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError, TypeError, sqlite3.Error, subprocess.SubprocessError):
        print('CodingKeeper: provider recovery could not be initialized; session state preserved', file=sys.stderr)
        sys.exit(1)
