#!/usr/bin/env python3
"""Launch one detached watcher per pane without inherited command-substitution pipes."""
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time


def resolved_path(path):
    """An unreadable or cyclic candidate must not abort the whole selection."""
    try:
        return Path(path).resolve(strict=True)
    except (OSError, ValueError, RuntimeError):  # pathlib raises RuntimeError on loops before 3.13.
        return None


def codex_metadata(path, sessions=None):
    """Bounded, regular-file-only main-session metadata shared with daily."""
    path = Path(path)
    if path.suffix != '.jsonl':
        return None
    if sessions is not None:
        candidate, root = resolved_path(path), resolved_path(sessions)
        if candidate is None or root is None or not candidate.is_relative_to(root):
            return None
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, 'rb') as source:
            if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                return None
            for _ in range(5):
                line = source.readline(65537)
                if not line or len(line) > 65536:
                    break
                try:
                    record = json.loads(line)
                except (ValueError, UnicodeError, RecursionError):
                    continue
                if not isinstance(record, dict) or record.get('type') not in (None, 'session_meta'):
                    continue
                meta = record.get('payload')
                if not isinstance(meta, dict):
                    continue
                origin = meta.get('source')
                if meta.get('parentThreadId') or (isinstance(origin, dict) and 'subagent' in origin):
                    return None
                if isinstance(origin, str) and origin.lower().startswith('subagent'):
                    return None
                cwd = meta.get('cwd')
                if isinstance(cwd, str) and Path(cwd).is_absolute() and b'\0' not in os.fsencode(cwd):
                    return meta
    except (OSError, ValueError):
        pass
    return None


def codex_candidates(sessions):
    return (Path(current) / name
            for current, _dirs, files in os.walk(sessions, onerror=lambda _error: None)
            for name in files if name.endswith('.jsonl'))


def main_codex_rollout(sessions, project, candidates=None, max_age=None):
    """A project is not a pane identity: multiple main threads fail closed."""
    project = os.path.realpath(project)
    matches = {}
    for path in codex_candidates(sessions) if candidates is None else candidates:
        path = Path(path)
        meta = codex_metadata(path, sessions)
        if meta is None or os.path.realpath(meta['cwd']) != project:
            continue
        try:
            matches[str(path)] = path.stat().st_mtime
        except OSError:
            continue
    # An age window is not pane identity: reject all project ambiguity before
    # filtering age, otherwise a quiet live A can be mistaken for history and
    # a recently updated sibling B silently becomes A's watcher source.
    if len(matches) != 1:
        return ''
    path, stamp = next(iter(matches.items()))
    return path if max_age is None or time.time() - stamp <= max_age else ''


def latest_main_codex_rollout(sessions):
    """daily may select a main thread, never the latest child or an ambiguous cwd."""
    ranked = []
    counts = {}
    for path in codex_candidates(sessions):
        meta = codex_metadata(path, sessions)
        if meta is None:
            continue
        try:
            project = os.path.realpath(meta['cwd'])
            ranked.append((path.stat().st_mtime_ns, str(path), project))
            counts[project] = counts.get(project, 0) + 1
        except OSError:
            continue
    if not ranked:
        return ''
    _stamp, path, project = max(ranked)
    return path if counts[project] == 1 else ''


def pane_open_files(owner):
    """Only the supplied pane process tree, never a global lsof scan."""
    if not isinstance(owner, str) or not owner.isdecimal() or int(owner) <= 1:
        return []
    try:
        snapshot = subprocess.run(['ps', '-axo', 'pid=,ppid='], capture_output=True,
                                  text=True, timeout=3)
        if snapshot.returncode:
            return []
        children = {}
        for line in snapshot.stdout.splitlines():
            fields = line.split()
            if len(fields) == 2 and all(value.isdecimal() for value in fields):
                children.setdefault(fields[1], []).append(fields[0])
        pids, frontier = {owner}, {owner}
        for _ in range(8):
            frontier = {child for parent in frontier for child in children.get(parent, ())} - pids
            pids.update(frontier)
            if not frontier or len(pids) > 1024:
                break
        opened = subprocess.run(['lsof', '-Fn', '-p', ','.join(sorted(pids))],
                                capture_output=True, text=True, timeout=3)
        if len(opened.stdout) > 4 * 1024 * 1024:
            return []
        return [line[1:] for line in opened.stdout.splitlines() if line.startswith('n/')]
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def unique_project_rollout(directory, project, owner=None):
    """Open-file proof wins; a directory-only ambiguity must never use mtime."""
    directory, project = resolved_path(directory), os.path.realpath(project)
    if directory is None:
        return ''

    def owned(path):
        path = Path(path)
        try:
            if path.suffix != '.jsonl' or resolved_path(path.parent) != directory:
                return False
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
            with os.fdopen(fd, 'rb') as source:
                if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                    return False
                for _ in range(5):
                    line = source.readline(65537)
                    if not line or len(line) > 65536:
                        break
                    try:
                        record = json.loads(line)
                    except (ValueError, UnicodeError, RecursionError):
                        continue
                    if not isinstance(record, dict):
                        continue
                    if record.get('isSidechain'):
                        return False
                    cwd = record.get('cwd')
                    if isinstance(cwd, str) and os.path.realpath(cwd) != project:
                        return False
                return True
        except (OSError, ValueError):
            return False

    opened = {str(Path(path)) for path in pane_open_files(owner) if owned(path)}
    if opened:
        return next(iter(opened)) if len(opened) == 1 else ''
    # A known pane owner with no open-file evidence is not equivalent to an
    # unscoped daily lookup. Its only project file may be an older session.
    # Do not bind that history to this live pane merely because it is unique.
    if owner is not None:
        return ''
    matches = {str(path) for path in directory.glob('*.jsonl') if owned(path)}
    return next(iter(matches)) if len(matches) == 1 else ''


def managed_file_record(tool, project, pane, owner, generation):
    """Read only the identity owned by this live supervisor generation."""
    if (tool not in ('claude', 'pi') or not re.fullmatch(r'%[0-9]+', str(pane)) or
            not str(owner).isdecimal() or int(owner) <= 1 or
            not re.fullmatch(r'[a-f0-9]{32}', str(generation))):
        return {}
    project = os.path.realpath(project)
    state_dir = Path(project) / '.codingkeeper'
    if state_dir.is_symlink():
        return {}
    state = state_dir / ('provider-supervisor-' + str(pane)[1:] + '.json')
    try:
        fd = os.open(state, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode) or os.fstat(stream.fileno()).st_size > 65536:
                return {}
            record = json.loads(stream.read(65537))
        expected = {'tool': tool, 'pane': pane, 'owner': str(owner),
                    'project': project, 'generation': generation}
        if not isinstance(record, dict) or any(record.get(key) != value for key, value in expected.items()):
            return {}
        pid = record.get('pid')
        if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 1:
            return {}
        os.kill(pid, 0)
        session_id = record.get('session_id')
        if not isinstance(session_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,256}', session_id):
            return {}
    except (OSError, ValueError, TypeError, json.JSONDecodeError, RecursionError):
        return {}

    return record


def managed_file_rollout(tool, directory, project, pane, owner, generation):
    """Resolve only the session explicitly owned by a live supervisor generation."""
    record = managed_file_record(tool, project, pane, owner, generation)
    if not record:
        return ''
    project = os.path.realpath(project)
    directory = resolved_path(directory)
    if directory is None:
        return ''
    session_id = record['session_id']

    matches = set()
    for path in directory.glob('*.jsonl'):
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
            with os.fdopen(fd, 'rb') as source:
                info = os.fstat(source.fileno())
                if not stat.S_ISREG(info.st_mode) or resolved_path(path.parent) != directory:
                    continue
                matched_id = False
                matched_project = False
                sidechain = False
                for _ in range(12):
                    line = source.readline(65537)
                    if not line or len(line) > 65536:
                        break
                    try:
                        row = json.loads(line)
                    except (ValueError, UnicodeError, RecursionError):
                        continue
                    if not isinstance(row, dict):
                        continue
                    if tool == 'claude':
                        sidechain = sidechain or row.get('isSidechain') is True
                        matched_id = matched_id or row.get('sessionId') == session_id
                        cwd = row.get('cwd')
                        matched_project = matched_project or (isinstance(cwd, str) and os.path.realpath(cwd) == project)
                    elif row.get('type') == 'session':
                        matched_id = row.get('id') == session_id
                        cwd = row.get('cwd')
                        matched_project = isinstance(cwd, str) and os.path.realpath(cwd) == project
                        break
                if matched_id and matched_project and not sidechain:
                    matches.add(str(path))
        except (OSError, ValueError, TypeError):
            continue
    return next(iter(matches)) if len(matches) == 1 else ''


def select_managed_file_rollout(argv):
    import argparse
    parser = argparse.ArgumentParser(description='Select a Claude/Pi session bound to one live pane generation')
    parser.add_argument('tool', choices=('claude', 'pi'))
    parser.add_argument('directory')
    parser.add_argument('project')
    parser.add_argument('pane')
    parser.add_argument('owner')
    parser.add_argument('generation')
    args = parser.parse_args(argv)
    sys.stdout.write(managed_file_rollout(args.tool, args.directory, args.project,
                                          args.pane, args.owner, args.generation))


def select_project_rollout(argv):
    import argparse
    parser = argparse.ArgumentParser(description='Select a unique project rollout, not the newest sibling')
    parser.add_argument('directory')
    parser.add_argument('project')
    parser.add_argument('--pane-pid')
    args = parser.parse_args(argv)
    sys.stdout.write(unique_project_rollout(args.directory, args.project, args.pane_pid))


def select_codex_rollout(argv):
    import argparse
    parser = argparse.ArgumentParser(description='Select a main Codex thread, never a subagent')
    parser.add_argument('sessions')
    parser.add_argument('project')
    parser.add_argument('--candidates', type=Path)
    parser.add_argument('--max-age', type=int)
    parser.add_argument('--pane-pid')
    args = parser.parse_args(argv)
    candidates = args.candidates.read_text().splitlines() if args.candidates else None
    if candidates is None and args.pane_pid is not None:
        # An empty list is proof of nothing. Only None permits a directory scan.
        candidates = pane_open_files(args.pane_pid)
    sys.stdout.write(main_codex_rollout(args.sessions, args.project, candidates, args.max_age))

def write_atomic(path, text):
    fd, name = tempfile.mkstemp(prefix='.watcher-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as out:
            out.write(text)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)

def launch(script, pane, owner, logfile):
    if not pane.startswith('%') or not pane[1:].isdigit() or not owner.isdigit() or int(owner) <= 1:
        raise ValueError('invalid watcher pane or owner')
    directory = Path('.codingkeeper')
    directory.mkdir(mode=0o700, exist_ok=True)
    state = directory / ('watcher-' + pane[1:] + '.json')
    fd = os.open(str(state) + '.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        deadline = time.monotonic() + 5
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise TimeoutError('watcher launch is busy')
                time.sleep(.05)
        try:
            old = json.loads(state.read_text())
            pid = old.get('pid') if isinstance(old, dict) else None
            if isinstance(pid, int) and pid > 1 and old.get('owner') == owner:
                command = subprocess.run(['ps', '-p', str(pid), '-o', 'command='], capture_output=True, text=True, timeout=3)
                expected = script + ' __watcher_run ' + pane + ' ' + owner
                if command.returncode == 0 and command.stdout.strip().endswith(expected):
                    return pid
        except (OSError, ValueError, TypeError, subprocess.TimeoutExpired):
            pass
        # Never signal a PID read from project files. An obsolete watcher exits
        # when its owner/pane dies; metadata cannot be used to kill other tasks.
        with open(logfile, 'ab', buffering=0) as log:
            child = subprocess.Popen([script, '__watcher_run', pane, owner], stdin=subprocess.DEVNULL,
                                     stdout=log, stderr=subprocess.STDOUT, close_fds=True, start_new_session=True)
        try:
            write_atomic(state, json.dumps({'pid':child.pid, 'owner':owner}))
            write_atomic(directory/'watcher.pid', str(child.pid)+'\n')
        except OSError:
            child.terminate()
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            raise
        return child.pid
    finally:
        os.close(fd)

if __name__ == '__main__':
    try:
        if sys.argv[1:2] == ['--project-rollout']:
            select_project_rollout(sys.argv[2:])
        elif sys.argv[1:2] == ['--managed-file-rollout']:
            select_managed_file_rollout(sys.argv[2:])
        elif sys.argv[1:2] == ['--codex-rollout']:
            select_codex_rollout(sys.argv[2:])
        else:
            print(launch(*sys.argv[1:]))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f'codexc: cannot launch watcher: {error}', file=sys.stderr)
        sys.exit(1)
