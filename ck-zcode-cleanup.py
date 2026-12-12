#!/usr/bin/env python3
"""Reclaim only explicitly disposable ZCode IDs; persist failures for safe retry.

No title/age inference, no worker-history sweep. A pending request survives either
DB failing or a crash after commit. Attached DB writes acquire both locks before
any DELETE; the durable request also reconciles interrupted multi-DB commits.
"""
import argparse
from contextlib import closing, contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time

ID = re.compile(r'sess_[A-Za-z0-9_-]{1,200}')
LIMIT = 16 * 1024 * 1024
KINDS = ('probe', 'review')


def pending_dir():
    return Path.home() / '.codingkeeper/zcode-cleanup'


def read_regular(path, limit):
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError('cleanup input is not a regular file')
        raw = source.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('cleanup input exceeds size limit')
    return raw


def output_id(raw):
    if len(raw) > LIMIT:
        raise ValueError('cleanup output exceeds 16 MiB')
    try:
        records = [json.loads(raw)]
    except (ValueError, UnicodeError):
        records = []
        for line in raw.splitlines():
            try:
                records.append(json.loads(line))
            except (ValueError, UnicodeError):
                continue
    ids = set()
    for record in records:
        if (not isinstance(record, dict) or record.get('type') not in (None, 'turn.started', 'result')
                or 'sessionId' not in record):
            continue
        sid = record['sessionId']
        if not isinstance(sid, str) or not ID.fullmatch(sid):
            raise ValueError('invalid disposable session ID')
        ids.add(sid)
    if len(ids) > 1:
        raise ValueError('conflicting disposable session IDs; refusing to guess')
    return next(iter(ids), '')


def request_key(request):
    value = [request['session_db'], request['tasks_db'], request['id']]
    return hashlib.sha256(json.dumps(value).encode()).hexdigest()


def save_request(request):
    directory = pending_dir()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = directory / (request_key(request) + '.json')
    fd, scratch = tempfile.mkstemp(prefix='.pending-', dir=directory)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(request, stream, ensure_ascii=False)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(scratch, target)
    finally:
        if os.path.exists(scratch):
            os.unlink(scratch)
    return target


@contextmanager
def cleanup_lock():
    directory = pending_dir()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(directory / 'cleanup.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError('cleanup lock is not a regular file')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def protected_ids(request):
    # Protection discovery must not reuse watchdog eligibility: auto-init,
    # excluded/temp projects and projects with spaces still own live sessions.
    projects = {Path.cwd(), Path(request['project'])}
    registry = Path.home() / '.codingkeeper/projects'
    try:
        text = read_regular(registry, 4 * 1024 * 1024).decode('utf-8')
    except FileNotFoundError:
        text = ''
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith('#'):
            projects.add(Path(line))
    protected = set()
    for project in projects:
        for name in ('zcode-session-id', 'zcode-session-id.retry'):
            try:
                sid = read_regular(project / '.codingkeeper' / name, 256).decode('utf-8').strip()
            except FileNotFoundError:
                continue
            if not ID.fullmatch(sid):
                raise ValueError('cannot verify a live ZCode pointer; cleanup deferred')
            protected.add(sid)
    return protected


def validate_request(request, path):
    if (not isinstance(request, dict) or type(request.get('schema_version')) is not int or request['schema_version'] != 1
            or request.get('kind') not in KINDS
            or not isinstance(request.get('id'), str) or not ID.fullmatch(request['id'])):
        raise ValueError('invalid pending cleanup request')
    for key in ('project', 'session_db', 'tasks_db'):
        if not isinstance(request.get(key), str) or not Path(request[key]).is_absolute():
            raise ValueError('invalid cleanup path')
    if path.name != request_key(request) + '.json':
        raise ValueError('cleanup request identity does not match filename')


def process_birth(pid):
    try:
        result = subprocess.run(
            ['ps', '-p', str(pid), '-o', 'lstart='], capture_output=True, text=True,
            timeout=3, env=dict(os.environ, LC_ALL='C', TZ='UTC'))
        return ' '.join(result.stdout.split()) if result.returncode == 0 else ''
    except (OSError, subprocess.SubprocessError):
        return ''


def owner_alive(owner):
    if owner is None:
        return False
    if (not isinstance(owner, dict) or type(owner.get('pid')) is not int
            or not 1 < owner['pid'] <= 2147483647 or not isinstance(owner.get('birth'), str)):
        raise ValueError('invalid disposable process owner')
    try:
        os.kill(owner['pid'], 0)
    except ProcessLookupError:
        return False
    except PermissionError as error:
        raise ValueError('cannot verify disposable process owner') from error
    birth = process_birth(owner['pid'])
    if not birth or not owner['birth']:
        raise ValueError('cannot verify disposable process generation')
    if birth != owner['birth']:
        return False  # PID reuse is not the original disposable CLI.
    result = subprocess.run(
        ['ps', '-p', str(owner['pid']), '-o', 'stat='], capture_output=True, text=True,
        timeout=3, env=dict(os.environ, LC_ALL='C', TZ='UTC'))
    if result.returncode == 0 and result.stdout.strip().startswith('Z'):
        return False
    return True


def register_disposable(sid, kind, owner_pid=None):
    if kind not in KINDS or not isinstance(sid, str) or not ID.fullmatch(sid):
        raise ValueError('invalid disposable ownership')
    request = dict(schema_version=1, id=sid, kind=kind, created_at=time.time(),
                   project=str(Path.cwd().resolve()),
                   session_db=str(Path(os.environ.get('ZCODE_SESSION_DB') or
                                       Path.home() / '.zcode/cli/db/db.sqlite').resolve()),
                   tasks_db=str(Path(os.environ.get('ZCODE_TASKS_DB') or
                                     Path.home() / '.zcode/v2/tasks-index.sqlite').resolve()))
    if owner_pid is not None:
        request['owner'] = dict(pid=owner_pid, birth=process_birth(owner_pid))
    return request, save_request(request)


def delete_optional_rows(conn, schema, table, column, sid):
    # Native history, projections and creation mappings may lack a session/task FK.
    # Older ZCode schemas may omit them, but malformed existing tables must
    # roll back the entire attached-DB transaction and retain the request.
    entry = conn.execute('SELECT type FROM ' + schema + '.sqlite_master WHERE name=?',
                         (table,)).fetchone()
    if entry is None:
        return
    if entry != ('table',):
        raise ValueError('unexpected cleanup table type: ' + table)
    conn.execute('DELETE FROM ' + schema + '.' + table + ' WHERE ' + column + '=?', (sid,))


def purge(request, path):
    validate_request(request, path)
    if owner_alive(request.get('owner')):
        raise ValueError('disposable CLI still running; cleanup deferred')
    if request['id'] in protected_ids(request):
        raise ValueError('session is active/retry; cleanup deferred')
    # URI mode=rw is essential: a missing database is not an empty database
    # that the keeper is permitted to create. Require both before any deletion.
    session_db = Path(request['session_db'])
    tasks_db = Path(request['tasks_db'])
    with closing(sqlite3.connect(session_db.as_uri() + '?mode=rw', uri=True, timeout=0.25)) as conn:
        with conn:
            conn.execute('PRAGMA foreign_keys=ON')
            if conn.execute('PRAGMA foreign_keys').fetchone() != (1,):
                raise ValueError('foreign-key enforcement unavailable')
            conn.execute('ATTACH DATABASE ? AS sidebar', (tasks_db.as_uri() + '?mode=rw',))
            # Obtain both write reservations up front. Any schema/lock error rolls
            # back both, rather than deleting the CLI row then swallowing failure.
            conn.execute('BEGIN IMMEDIATE')
            for schema, table, column in (
                    ('main', 'input_history', 'session_id'),
                    ('main', 'session_runtime_presence', 'session_id'),
                    ('sidebar', 'task_group_members', 'task_id'),
                    ('sidebar', 'task_group_admissions', 'task_id'),
                    ('sidebar', 'session_creation_commands', 'session_id')):
                delete_optional_rows(conn, schema, table, column, request['id'])
            conn.execute('DELETE FROM session WHERE id=?', (request['id'],))
            conn.execute('DELETE FROM sidebar.tasks WHERE task_id=?', (request['id'],))
    path.unlink(missing_ok=True)


def warn(error):
    print('zcode cleanup deferred: ' + str(error), file=sys.stderr)


def cleanup_output(raw, kind='review'):
    try:
        if kind not in KINDS:
            raise ValueError('invalid disposable cleanup kind')
        sid = output_id(raw)
        if not sid:
            return True  # No trustworthy ID, never guess from title or prose.
        request, path = register_disposable(sid, kind)
        with cleanup_lock():
            purge(request, path)
        return True
    except (OSError, ValueError, sqlite3.Error, UnicodeError, RecursionError, subprocess.SubprocessError) as error:
        warn(error)
        return False


def sweep():
    directory = pending_dir()
    if not directory.exists():
        return True
    success = True
    try:
        with cleanup_lock():
            for path in sorted(directory.glob('*.json')):
                try:
                    request = json.loads(read_regular(path, 16384))
                    purge(request, path)
                except (OSError, ValueError, sqlite3.Error, UnicodeError, RecursionError, subprocess.SubprocessError) as error:
                    warn(error)
                    success = False
    except (OSError, ValueError) as error:
        warn(error)
        success = False
    return success


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    request = commands.add_parser('request')
    request.add_argument('kind', choices=KINDS)
    request.add_argument('output', type=Path)
    commands.add_parser('sweep')
    args = parser.parse_args()
    if args.command == 'sweep':
        return 0 if sweep() else 1
    try:
        raw = read_regular(args.output, LIMIT)
    except (OSError, ValueError) as error:
        warn(error)
        return 1
    return 0 if cleanup_output(raw, args.kind) else 1


if __name__ == '__main__':
    raise SystemExit(main())
