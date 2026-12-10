#!/usr/bin/env python3
"""Optional real Codex TUI smoke; never signs in or submits a model task.

Private HOME/XDG/tmux state and a credential-free environment isolate this run.
Use --exercise-input to paste an unsubmitted multiline draft, detach and
reattach. Complete screens, terminal bytes and report.json remain in Artifacts.
The offline native-startup audit uses only fake executables to test this tool.
"""
import argparse
from datetime import datetime, timezone
import fcntl
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import math
import os
from pathlib import Path
import pty
import select
import shlex
import shutil
import signal
import struct
import subprocess
import tempfile
import termios
import threading
from urllib.parse import urlsplit
import time

ROOT = Path(__file__).resolve().parents[1]
QUERIES = {
    b'\x1b[6n': b'\x1b[1;1R', b'\x1b[c': b'\x1b[?1;2c',
    b'\x1b[>c': b'\x1b[>0;0;0c', b'\x1b[?u': b'\x1b[?0u',
    b'\x1b]11;?': b'\x1b]11;rgb:0000/0000/0000\x1b\\',
    b'\x1b]10;?': b'\x1b]10;rgb:ffff/ffff/ffff\x1b\\',
}
DRAFT = 'CK_NATIVE_DRAFT_A\nCK_NATIVE_DRAFT_B'


class SmokeError(RuntimeError):
    pass


class TerminalClosed(SmokeError):
    pass


class Interrupted(Exception):
    def __init__(self, signum):
        self.exit_code = 128 + signum
        super().__init__('interrupted by signal ' + str(signum))


def now():
    return datetime.now(timezone.utc).isoformat()


def atomic(path, text):
    fd, name = tempfile.mkstemp(prefix='.' + path.name + '-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            stream.write(text)
        os.replace(name, path)
    finally:
        if os.path.lexists(name):
            os.unlink(name)


def write_report(path, report):
    atomic(path, json.dumps(report, ensure_ascii=False, indent=2) + '\n')


def clean_environment(artifacts):
    # An allowlist also excludes future provider credential names, inherited
    # tmux sockets, recovery hooks and environment-driven auto-submit options.
    allowed = {'PATH', 'LANG', 'TERM', 'COLORTERM', 'SHELL', 'USER', 'LOGNAME'}
    env = {key: value for key, value in os.environ.items()
           if key in allowed or key.startswith('LC_')}
    home = artifacts / 'home'
    env.update(HOME=str(home), CODEX_HOME=str(home),
               PATH=str(artifacts / 'bin') + ':' + env.get('PATH', os.defpath),
               TMPDIR=str(artifacts / 'tmp'), TERM='xterm-256color',
               CODEXC_AUTO_YES='0', CODEXC_NOTIFY='0', CODEXC_LOOP_NOTIFY='0',
               CODEXC_PROVIDER_RECOVERY='0')
    for name in ('CONFIG', 'DATA', 'STATE', 'CACHE'):
        directory = home / ('xdg-' + name.lower())
        directory.mkdir()
        env['XDG_' + name + '_HOME'] = str(directory)
    return env


def command(args, env, *, data=None, check=True, timeout=5):
    options = {'input': data} if data is not None else {'stdin': subprocess.DEVNULL}
    result = subprocess.run(args, env=env, text=True, capture_output=True,
                            timeout=timeout, **options)
    if check and result.returncode:
        # Args contain no prompt/credential; do not echo arbitrary child output.
        raise SmokeError(Path(args[0]).name + ' ' + args[1] +
                         ' exited with status ' + str(result.returncode))
    return result


def no_server(result):
    text = result.stderr.lower()
    return result.returncode != 0 and ('no server running' in text or
            ('error connecting' in text and any(reason in text for reason in
                ('no such file or directory', 'connection refused'))))


def usable_ui(screen):
    text = screen.lower()
    if 'ask codex' in text:
        return 'input'
    if any(label in text for label in ('sign in', 'sign-in', 'welcome to codex', 'trust this')):
        return 'authentication_or_trust'
    return ''


class LocalFixture:
    """A loopback-only provider fixture. Every non-read request is refused."""
    def __init__(self):
        self.requests = []
        requests = self.requests
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def reply(self, status, value):
                data = json.dumps(value).encode()
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def do_GET(self):
                requests.append({'method': 'GET', 'path': urlsplit(self.path).path})
                self.reply(200, {'object': 'list', 'data': [
                    {'id': 'ck-native-smoke', 'object': 'model', 'owned_by': 'local-fixture'}]})

            def blocked(self):
                # Do not read or retain request bodies, headers or prompts.
                requests.append({'method': self.command, 'path': urlsplit(self.path).path})
                self.reply(503, {'error': {'message': 'Model requests are disabled in native smoke'}})

            do_POST = do_PUT = do_PATCH = do_DELETE = blocked
        self.server = HTTPServer(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={'poll_interval': .05}, daemon=True)
        self.thread.start()

    def configure(self, artifacts):
        port = self.server.server_address[1]
        config = ('model = "ck-native-smoke"\nmodel_provider = "native_smoke"\n'
                  '[model_providers.native_smoke]\nname = "Native smoke local fixture"\n'
                  'base_url = "http://127.0.0.1:' + str(port) + '/v1"\n'
                  'wire_api = "responses"\nrequires_openai_auth = false\n'
                  '[projects.' + json.dumps(str(artifacts / 'project')) + ']\n'
                  'trust_level = "trusted"\n')
        atomic(artifacts / 'home/config.toml', config)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        if self.thread.is_alive():
            raise SmokeError('local provider fixture did not stop')

    def summary(self):
        return {'enabled': True, 'requests': list(self.requests),
                'blocked_model_requests': sum(row['method'] != 'GET' for row in self.requests)}


class Terminal:
    def __init__(self, wrapper, mode, env):
        self.raw = bytearray()
        self.pending = b''
        self.screen = ''
        self.master, slave = pty.openpty()
        try:
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', 35, 110, 0, 0))
            self.child = subprocess.Popen([str(wrapper), 'attach', '-t', '=' + mode],
                                         env=env, stdin=slave, stdout=slave, stderr=slave,
                                         start_new_session=True)
        except BaseException:
            os.close(self.master)
            raise
        finally:
            os.close(slave)

    def pump(self, timeout):
        if self.child.poll() is not None:
            raise TerminalClosed('attached tmux client exited with status ' + str(self.child.returncode))
        if not select.select([self.master], [], [], timeout)[0]:
            return
        try:
            chunk = os.read(self.master, 65536)
        except OSError as error:
            raise TerminalClosed('attached terminal closed before verification') from error
        if not chunk:
            raise TerminalClosed('attached terminal reached EOF before verification')
        self.raw.extend(chunk)
        if len(self.raw) > 16 * 1024 * 1024:
            raise SmokeError('terminal output exceeded 16 MiB safety bound')
        self.pending += chunk
        # Preserve incomplete query prefixes between reads. Chunk boundaries
        # are not terminal-protocol boundaries; never emit an input/Enter key.
        while True:
            found = [(offset, query) for query in QUERIES
                     if (offset := self.pending.find(query)) >= 0]
            if not found:
                self.pending = self.pending[-(max(map(len, QUERIES)) - 1):]
                break
            offset, query = min(found)
            os.write(self.master, QUERIES[query])
            self.pending = self.pending[offset + len(query):]

    def wait_screen(self, wrapper, mode, env, timeout, predicate):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.pump(min(.08, max(0, deadline - time.monotonic())))
            result = command([str(wrapper), 'capture-pane', '-p', '-t', '=' + mode + ':0.0'], env)
            self.screen = result.stdout
            if self.child.poll() is not None:
                raise SmokeError('attached tmux client exited before screen verification')
            if self.raw and predicate(self.screen):
                return self.screen
        raise SmokeError('timed out waiting for the requested terminal state')

    def wait_detached(self, timeout=3):
        # tmux may have detached server-side while its client is still flushing
        # output to this PTY. Waiting without reading can deadlock that flush.
        deadline = time.monotonic() + timeout
        while self.child.poll() is None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise SmokeError('detached tmux client did not exit before the deadline')
            try:
                self.pump(min(.08, remaining))
            except TerminalClosed:
                self.child.wait(timeout=max(.01, deadline - time.monotonic()))
                break
        if self.child.returncode:
            raise SmokeError('detached tmux client exited with status ' + str(self.child.returncode))

    def close(self):
        os.close(self.master)
        if self.child.poll() is None:
            try:
                self.child.wait(timeout=.5)
            except subprocess.TimeoutExpired:
                # This is the process group just created above, not a PID read
                # from a status file, and never the real user's tmux server.
                os.killpg(self.child.pid, signal.SIGTERM)
                try:
                    self.child.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    os.killpg(self.child.pid, signal.SIGKILL)
                    self.child.wait(timeout=2)


def run_mode(mode, argv, wrapper, env, artifacts, timeout, exercise, result):
    terminal = None
    terminal_suffix = ''
    result.update(status='failed', steps={}, cleanup_errors=[])
    try:
        command([str(wrapper), '-f', '/dev/null', 'new-session', '-d', '-s', mode,
                 '-x', '110', '-y', '35', '-c', str(artifacts / 'project'), shlex.join(argv)], env)
        terminal = Terminal(wrapper, mode, env)
        screen = terminal.wait_screen(wrapper, mode, env, timeout, usable_ui)
        atomic(artifacts / (mode + '.txt'), screen)
        ui = usable_ui(screen)
        result['steps']['startup'] = {'status': 'pass', 'ui': ui}
        if exercise:
            if ui != 'input':
                raise SmokeError('authentication/trust gate visible; draft checks require an input editor')
            # Supply explicit paste delimiters, independently of tmux's cached
            # bracketed-paste mode. -r preserves LF instead of converting it to
            # a Return/submit byte. No Enter key is ever dispatched.
            paste = '\x1b[200~' + DRAFT + '\x1b[201~'
            command([str(wrapper), 'load-buffer', '-b', 'ck-native-draft', '-'], env, data=paste)
            command([str(wrapper), 'paste-buffer', '-r', '-b', 'ck-native-draft', '-t', '=' + mode + ':0.0'], env)
            command([str(wrapper), 'delete-buffer', '-b', 'ck-native-draft'], env)
            def contains_draft(text):
                if usable_ui(text) == 'authentication_or_trust':
                    raise SmokeError('authentication/trust gate appeared; input verification incomplete')
                return all(line in text for line in DRAFT.splitlines())
            draft = terminal.wait_screen(wrapper, mode, env, timeout, contains_draft)
            atomic(artifacts / (mode + '.draft.txt'), draft)
            result['steps']['draft'] = {'status': 'pass', 'multiline': True, 'submitted': False}
            command([str(wrapper), 'detach-client', '-s', '=' + mode], env)
            terminal.wait_detached()
            result['steps']['detach'] = {'status': 'pass', 'client_exit_code': terminal.child.returncode}
            (artifacts / (mode + '.raw')).write_bytes(terminal.raw)
            terminal.close()
            terminal = None
            terminal_suffix = '.reattached'
            terminal = Terminal(wrapper, mode, env)
            restored = terminal.wait_screen(wrapper, mode, env, timeout, contains_draft)
            atomic(artifacts / (mode + '.reattached.txt'), restored)
            result['steps']['reattach'] = {'status': 'pass', 'draft_preserved': True}
        result['status'] = 'pass'
    except (SmokeError, OSError, ValueError, subprocess.SubprocessError) as error:
        result['error'] = str(error)
    finally:
        try:
            # Always attempt session cleanup, including partially failed starts.
            stopped = command([str(wrapper), 'kill-session', '-t', '=' + mode], env, check=False)
            if stopped.returncode and not (no_server(stopped) or any(
                    message in stopped.stderr.lower() for message in ('no session', "can't find session"))):
                result['cleanup_errors'].append('private session cleanup exited ' + str(stopped.returncode))
        except (OSError, subprocess.SubprocessError) as error:
            result['cleanup_errors'].append('private session cleanup: ' + str(error))
        if terminal:
            try:
                (artifacts / (mode + terminal_suffix + '.raw')).write_bytes(terminal.raw)
                if not (artifacts / (mode + terminal_suffix + '.txt')).exists():
                    atomic(artifacts / (mode + terminal_suffix + '.txt'), terminal.screen)
            finally:
                terminal.close()
        if result['cleanup_errors']:
            result['status'] = 'failed'


def timeout_value(value):
    number = float(value)
    if not math.isfinite(number) or not .1 <= number <= 180:
        raise argparse.ArgumentTypeError('timeout must be finite and between 0.1 and 180 seconds')
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--timeout', type=timeout_value, default=25, help='timeout per UI check (seconds)')
    parser.add_argument('--mode', choices=('direct', 'wrapped', 'daemon'), action='append')
    parser.add_argument('--exercise-input', action='store_true', help='paste an unsubmitted draft and detach/reattach')
    parser.add_argument('--local-fixture', action='store_true',
                        help='use a private loopback provider that refuses all model requests')
    args = parser.parse_args()
    tools = {name: shutil.which(name) for name in ('tmux', 'codex')}
    missing = [name for name, path in tools.items() if path is None]
    if missing:
        parser.error('required executable not found: ' + ', '.join(missing))
    artifacts = Path(tempfile.mkdtemp(prefix='ck-native-tty-', dir='/private/tmp'))
    for directory in ('bin', 'home', 'project', 'tmp'):
        (artifacts / directory).mkdir()
    wrapper = artifacts / 'bin/tmux'
    atomic(wrapper, '#!/bin/bash\nexec ' + shlex.quote(tools['tmux']) + ' -S ' +
           shlex.quote(str(artifacts / 'socket')) + ' "$@"\n')
    wrapper.chmod(0o755)
    env = clean_environment(artifacts)
    modes = list(dict.fromkeys(args.mode or ('direct', 'wrapped', 'daemon')))
    commands = {'direct': [tools['codex'], '--no-daemon'],
                'wrapped': [str(ROOT / 'codexc'), '--no-daemon'], 'daemon': [str(ROOT / 'codexc')]}
    report = {'schema_version': 1, 'status': 'running', 'started_at': now(),
              'artifacts': str(artifacts), 'exercise_input': args.exercise_input,
              'tools': tools, 'versions': {}, 'results': [], 'cleanup_complete': False, 'cleanup_errors': []}
    report_path = artifacts / 'report.json'
    print('Artifacts:', artifacts, flush=True)
    write_report(report_path, report)
    daemon_attempted = False
    fixture = None
    report['local_fixture'] = {'enabled': False}
    interrupted = 0
    previous = {}
    def handle_signal(signum, _frame):
        raise Interrupted(signum)
    for sig in (signal.SIGINT, signal.SIGTERM):
        previous[sig] = signal.signal(sig, handle_signal)
    try:
        if args.local_fixture:
            fixture = LocalFixture()
            fixture.configure(artifacts)
            report['local_fixture'] = fixture.summary()
        for tool, version in (('codex', '--version'), ('tmux', '-V')):
            report['versions'][tool] = command([tools[tool], version], env).stdout.strip()
        for mode in modes:
            result = {'mode': mode}
            report['results'].append(result)
            daemon_attempted = daemon_attempted or mode == 'daemon'
            run_mode(mode, commands[mode], wrapper, env, artifacts, args.timeout, args.exercise_input, result)
            print(mode, result['status'].upper(), result.get('error', ''), flush=True)
            write_report(report_path, report)
    except Interrupted as error:
        interrupted = error.exit_code
        report['error'] = str(error)
    except (OSError, ValueError, subprocess.SubprocessError, SmokeError) as error:
        report['error'] = str(error)
    finally:
        # Repeated cancellation must not interrupt the bounded final cleanup.
        def cleanup_signal(signum, _frame):
            nonlocal interrupted
            interrupted = interrupted or 128 + signum
            report.setdefault('error', 'interrupted during cleanup by signal ' + str(signum))
        for sig in previous:
            signal.signal(sig, cleanup_signal)
        # A failing cleanup is part of the outcome, not a swallowed exception.
        cleanup_commands = []
        if daemon_attempted:
            cleanup_commands.append(('private Codex daemon', [tools['codex'], 'app-server', 'daemon', 'stop']))
        cleanup_commands.append(('private tmux server', [str(wrapper), 'kill-server']))
        for label, argv in cleanup_commands:
            try:
                stopped = command(argv, env, check=False, timeout=10)
                gone = label == 'private tmux server' and no_server(stopped)
                if stopped.returncode and not gone:
                    report['cleanup_errors'].append(label + ' cleanup exited ' + str(stopped.returncode))
            except (OSError, subprocess.SubprocessError) as error:
                report['cleanup_errors'].append(label + ' cleanup: ' + str(error))
        try:
            remaining = command([str(wrapper), 'list-sessions'], env, check=False)
            if remaining.returncode == 0:
                report['cleanup_errors'].append('private tmux server still responds after cleanup')
            elif not no_server(remaining):
                report['cleanup_errors'].append('private tmux verification exited ' + str(remaining.returncode))
        except (OSError, subprocess.SubprocessError) as error:
            report['cleanup_errors'].append('private tmux verification: ' + str(error))
        if fixture:
            try:
                fixture.close()
            except (OSError, SmokeError) as error:
                report['cleanup_errors'].append('local fixture cleanup: ' + str(error))
            report['local_fixture'] = fixture.summary()
            if report['local_fixture']['blocked_model_requests']:
                report['error'] = 'model request attempted against the local fixture; refused'
        for result in report['results']:
            report['cleanup_errors'].extend(result.get('cleanup_errors', []))
        report['cleanup_complete'] = not report['cleanup_errors']
        passed = (not report.get('error') and len(report['results']) == len(modes)
                  and all(result.get('status') == 'pass' for result in report['results'])
                  and report['cleanup_complete'])
        report['status'] = 'cancelled' if interrupted else 'passed' if passed else 'failed'
        report['finished_at'] = now()
        report['exit_code'] = interrupted or (0 if passed else 1)
        write_report(report_path, report)
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        print('Report:', report_path, flush=True)
    return report['exit_code']


if __name__ == '__main__':
    raise SystemExit(main())
