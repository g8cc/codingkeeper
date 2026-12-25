#!/usr/bin/env python3
"""ZCode wire IDs and a durable retry session, separate from useful context."""
import json
import os
import datetime as dt
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time
try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover - Python 3.8 fallback
    ZoneInfo = None

LIMIT = 16 * 1024 * 1024
ID = re.compile(r'sess_[A-Za-z0-9_-]{1,200}')
NOTICE = (r'额度已领到（[0-9]+(?:,[0-9]{3})* token），'
          r'[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2} 起生效，'
          r'还有约 [0-9]+ 分钟。\s*'
          r'这是套餐的生效规则，不是报错；到点直接用即可，不用重试。')
NOTICE_TIME = re.compile(r'额度已领到（[0-9]+(?:,[0-9]{3})* token），'
                         r'(?P<month>[0-9]{2})-(?P<day>[0-9]{2}) '
                         r'(?P<hour>[0-9]{2}):(?P<minute>[0-9]{2}) 起生效，')


def notice_reset_epoch(text):
    match = NOTICE_TIME.match(text.strip())
    if not match:
        return None
    try:
        if ZoneInfo is None:
            return None
        zone = ZoneInfo(os.environ.get('CODEXC_ACTIVE_TZ', 'Asia/Shanghai'))
        now = dt.datetime.now(zone)
        candidate = dt.datetime(now.year,
                                int(match.group('month')), int(match.group('day')),
                                int(match.group('hour')), int(match.group('minute')),
                                tzinfo=zone)
        if candidate <= now:
            candidate = candidate.replace(year=now.year + 1)
        if candidate <= now or candidate - now > dt.timedelta(days=7):
            return None
        return int(candidate.timestamp())
    except (KeyError, ValueError, TypeError, OverflowError):
        return None


def valid(sid):
    return isinstance(sid, str) and ID.fullmatch(sid) is not None


def saved(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    except FileNotFoundError:
        return ''
    with os.fdopen(fd, 'rb') as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError('stored ZCode sessionId is not a regular file')
        raw = source.read(257)
    if len(raw) > 256:
        raise ValueError('stored ZCode sessionId exceeds 256 bytes')
    sid = raw.decode('utf-8').strip()
    if not valid(sid):
        raise ValueError('invalid stored ZCode sessionId in ' + str(path))
    return sid


def session_db():
    override = os.environ.get('ZCODE_SESSION_DB')
    if override:
        return Path(override)
    return Path.home() / '.zcode/cli/db/db.sqlite'


def row_exists(sid):
    import sqlite3
    db = session_db()
    if not db.is_file():
        return True  # db 缺失/不可读时宁可保守, 不清链
    try:
        with sqlite3.connect(db, timeout=5) as conn:
            return conn.execute('SELECT 1 FROM session WHERE id=?', (sid,)).fetchone() is not None
    except sqlite3.Error:
        return True


def verify_directory(sid):
    """A resumed CLI keeps its persisted cwd, even when --cwd is supplied."""
    import sqlite3
    db = session_db().resolve()
    try:
        with sqlite3.connect(db.as_uri() + '?mode=ro', uri=True, timeout=5) as conn:
            row = conn.execute('SELECT directory, path FROM session WHERE id=?', (sid,)).fetchone()
    except sqlite3.Error as error:
        raise ValueError('cannot verify stored ZCode session directory; '
                         'session preserved, restore the session database before resuming') from error
    # A deleted row cannot route to another project's live conversation. Let
    # the CLI report the missing session and the existing heal path clear it.
    if row is None:
        return
    for directory in (row[0], row[1] if row[1] is not None else row[0]):
        if not isinstance(directory, str) or not Path(directory).is_absolute():
            raise ValueError('invalid stored ZCode session directory; session preserved')
        if Path(directory).resolve() != Path.cwd().resolve():
            raise ValueError('stored ZCode session directory ' + repr(directory)
                             + ' differs from current project ' + repr(str(Path.cwd()))
                             + '; session preserved, migrate the session before resuming')


def heal(path, sid):
    # resume 目标行已被清理 (废弃链清扫) 时旧链不可续: 删 sid 文件,
    # 让下一轮以全新会话起步, 不在死链上无限失败
    if not valid(sid) or row_exists(sid):
        return 0
    for stale in (path, Path(str(path) + '.retry')):
        try:
            stale.unlink()
        except FileNotFoundError:
            pass
    print('zcode session chain gone; cleared for a fresh start')
    return 0


def write_session(path, sid):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.zcode-session-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as output:
            output.write(sid + '\n')
            output.flush()
            os.fsync(output.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def records(raw):
    text = raw.decode('utf-8')
    try:
        return [json.loads(text)]
    except (ValueError, RecursionError):
        result = []
        for line in text.splitlines():
            try:
                result.append(json.loads(line))
            except (ValueError, RecursionError):
                continue
        return result


def read_output(path):
    with path.open('rb') as source:
        raw = source.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError('response exceeds 16 MiB')
    return raw


def metadata(record):
    # Tool/subagent event IDs are not the worker conversation. The installed
    # CLI emits turn.started before requesting the model, and a final result.
    return (isinstance(record, dict) and 'sessionId' in record
            and (record.get('type') in ('turn.started', 'result')
                 or 'type' not in record))



def cli_environment(cjs, base=None):
    env = dict(os.environ if base is None else base)
    key = 'ZCODE_BUILTIN_PROVIDER_CONFIG_FILE'
    # The bootstrap reads CONFIG_FILE; BUNDLED_CONFIG_FILE is its output.
    # Keep an explicit input authoritative, with the earlier bundled override
    # accepted as a compatibility seed when the actual input is absent.
    bundled_key = 'ZCODE_BUILTIN_PROVIDER_BUNDLED_CONFIG_FILE'
    if key not in env and env.get(bundled_key, '').strip():
        env[key] = env[bundled_key]
    if key not in env:
        directory = Path(cjs).resolve().parent
        # CLI development builds use glm/provider; packaged apps keep the
        # signed built-in config beside glm under Resources/config/provider.
        candidates = (directory / 'provider/zcode-builtin.json',
                      directory.parent / 'config/provider/zcode-builtin.json')
        for path in candidates:
            if path.is_file():
                env[key] = str(path)
                break
    # Do not supply a personal path: with only the bundled seed, the SDK
    # prepares its normal endpoint-specific active cache and personal default.
    # Explicit provider paths, endpoint and credentials stay inherited.
    return env


def capture(path, out, err, resumed, command, disposable=None):
    pending = Path(str(path) + '.retry')
    root = resumed
    cleanup = None
    if disposable is not None:
        import runpy
        cleanup = runpy.run_path(str(Path(__file__).resolve().with_name('ck-zcode-cleanup.py')))
        if disposable not in cleanup['KINDS']:
            raise ValueError('invalid disposable capture kind')

    def remember(record):
        nonlocal root
        if not metadata(record) or not valid(record['sessionId']):
            return
        sid = record['sessionId']
        if root and root != sid:
            return
        if not root:
            # Save before the model finishes: timeout/SIGKILL must not cause
            # the next attempt to allocate another conversation.
            if cleanup is None:
                write_session(pending, sid)
            else:
                cleanup['register_disposable'](sid, disposable, process.pid)
            root = sid

    with out.open('wb') as stdout, err.open('wb') as stderr:
        env = cli_environment(command[1]) if len(command) > 1 and Path(command[0]).name == 'node' else None
        process = subprocess.Popen(command, stdout=stdout, stderr=stderr, env=env)
        try:
            offset, buffer = 0, b''
            with out.open('rb') as source:
                while True:
                    chunk = source.read(64 * 1024)
                    offset += len(chunk)
                    if offset > LIMIT or err.stat().st_size > LIMIT:
                        raise ValueError('response exceeds 16 MiB')
                    buffer += chunk
                    while b'\n' in buffer:
                        line, buffer = buffer.split(b'\n', 1)
                        try:
                            remember(json.loads(line))
                        except (ValueError, RecursionError):
                            continue
                    if process.poll() is not None and not chunk:
                        break
                    if not chunk:
                        time.sleep(0.05)
            rc = process.wait()
        except BaseException:
            if process.poll() is None:
                process.kill()
            process.wait()
            raise
    # Pretty JSON and an unterminated last event are also accepted.
    for record in records(read_output(out)):
        remember(record)
    return rc if rc >= 0 else 128 - rc


def response_identity(output, resumed):
    root, sid = resumed, None
    for record in output:
        if metadata(record):
            candidate = record['sessionId']
            if not valid(candidate):
                raise ValueError('invalid sessionId')
            if root and candidate != root:
                raise ValueError('ZCode changed the resumed sessionId')
            root = sid = candidate
    return sid


def session_limit(output, diagnostic=''):
    import runpy
    limited = runpy.run_path(str(Path(__file__).resolve().with_name('ck-provider.py')))['error_is_session_limit']
    return limited(diagnostic) or any(
        limited(row.get('error') or row) for row in output
        if isinstance(row, dict) and (row.get('type') == 'error' or row.get('error')))


def finish(path, out, resumed):
    output = records(read_output(out))
    response, final = None, None
    for record in output:
        if not isinstance(record, dict):
            continue
        if record.get('type') in (None, 'result') and 'response' in record:
            response, final = record['response'], record
    # The gateway can attach a different ID to its package notice. Report
    # the deferral without adopting that ID or treating it as a task result.
    if isinstance(response, str) and re.fullmatch(NOTICE, response.strip()):
        reset = notice_reset_epoch(response)
        print('zcode turn deferred: package quota is not active yet')
        if reset:
            print(f'CK_QUOTA_UNTIL: {reset}')
        print('CK_ERROR_CLASS: quota')
        return 75
    sid = response_identity(output, resumed)
    if any(isinstance(row, dict) and (row.get('type') == 'error' or row.get('error')) for row in output):
        if session_limit(output):
            print('CK_ERROR_CLASS: session_limit')
            return 75
    if not isinstance(response, str) or not response.strip():
        raise ValueError('missing final response')
    if sid:
        write_session(path, sid)
        Path(str(path) + '.retry').unlink(missing_ok=True)
    if final and isinstance(final.get('usage'), dict):
        # Forward only accounting metadata; never propagate other native fields
        # or credentials into the runner output. The final task result stays last.
        native = final['usage']
        usage = {'source': 'provider' if native.get('source') == 'provider' else 'unknown'}
        for key in ('inputTokens', 'outputTokens', 'modelRequestCount'):
            if key in native:
                value = native[key]
                # Malformed values invalidate accounting without printing their
                # contents into the runner log; the useful response still ends it.
                usage[key] = value if type(value) is int or value is None else -1
        print(json.dumps({'type': 'result', 'sessionId': sid, 'usage': usage}))
    sys.stdout.write(response)
    return 0


def main():
    action, session, *args = sys.argv[1:]
    if action == 'exec':
        if not args:
            raise ValueError('exec requires a CLI command')
        os.execvpe(args[0], args, cli_environment(session))
    if action == 'capture-disposable':
        out, err, *command = args
        return capture(Path(out + '.session'), Path(out), Path(err), '', command, session)
    path = Path(session)
    if action == 'select':
        sid = saved(path) or saved(Path(session + '.retry'))
        if sid:
            verify_directory(sid)
        print(sid, end='')
        return 0
    if action == 'capture':
        out, err, resumed, *command = args
        return capture(path, Path(out), Path(err), resumed, command)
    if action == 'check-limit':
        resumed, diagnostic = args
        output = records(read_output(path))
        response_identity(output, resumed)
        return 0 if session_limit(output, diagnostic) else 1
    if action == 'heal':
        return heal(path, args[0])
    if action == 'finish':
        out, resumed = args
        return finish(path, Path(out), resumed)
    raise ValueError('unknown session operation')


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RecursionError) as exc:
        print('codexc-zcode-worker: ' + str(exc), file=sys.stderr)
        raise SystemExit(1)
