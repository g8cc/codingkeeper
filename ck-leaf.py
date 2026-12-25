#!/usr/bin/env python3
"""Local leaf snapshots and recoverable acceptance. Never invokes a model."""
import base64
import datetime
import difflib
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import uuid

STATE = Path('.codingkeeper')
FUEL_CATALOG_LIMIT = 512
TRANSPORT_HALT = 'transport lost; work preserved'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True).encode()


def sync_dir(path):
    fd = os.open(str(path), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic(path, data, mode=0o600):
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix='.leaf-', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
        sync_dir(path.parent)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def read_json(path):
    fd = os.open(str(path), os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > 32 * 1024 * 1024:
            raise ValueError('leaf metadata must be a regular file no larger than 32 MiB')
        data = source.read(32 * 1024 * 1024 + 1)
    if len(data) > 32 * 1024 * 1024:
        raise ValueError('leaf metadata exceeds 32 MiB')
    return json.loads(data)


def halt_guidance(reason):
    """Explain the next safe action without changing operator state."""
    return {
        'review requires interactive client': '服务商拒绝非交互审查 (403)，请配置支持的审查入口后复验',
        'automatic runner park': '自动挂起，请核对最近的任务日志、回执和验收结果后再恢复',
        'worker recheck mismatch': '原回合、工单或候选已变化，请核对证据后重新验收',
        'review process interrupted': '审查进程连续中断，已保留候选，请检查系统负载与审查日志',
        'review changed candidate': '先核对审查期间的改动与候选差异，再决定是否恢复',
        'session turn limit': '会话轮次已满，先核对未完成工单和当前会话，再用新会话续接',
        'idle change missing evidence; work preserved': '已保留改动，请核对工作区和本轮证据',
        TRANSPORT_HALT: '本地连接中断，已暂停。核对原会话、草稿和回执后再恢复',
        'operator pause': '人工暂停，确认可继续后再恢复',
        'paused by operator': '人工暂停，确认可继续后再恢复',
    }.get(reason, reason)


def queue_items(data):
    if len(data) > 4 * 1024 * 1024 or b'\0' in data:
        raise ValueError('queue exceeds 4 MiB or contains NUL')
    section = ''
    lines = data.decode('utf-8').splitlines(keepends=True)
    consumed = -1
    ready = False
    fence = None
    entries = []
    for i, line in enumerate(lines):
        if i <= consumed:
            continue
        text = line.strip()
        match = re.match(r'^(`{3,}|~{3,})', text)
        if match:
            marker = match[1]
            if fence is None:
                fence = marker
            elif marker[0] == fence[0] and len(marker) >= len(fence) and not text[len(marker):].strip():
                fence = None
            continue
        if fence is not None:
            continue
        heading = re.match(r'^##\s+(.+?)\s*#*\s*$', line)
        if heading:
            section = heading[1].strip().lower()
            ready = ready or section == 'ready'
        elif text.startswith('- [ ]') or text.startswith('- [x]') or text.startswith('- [X]'):
            task = text[5:].strip()
            if task:
                indent = len(line) - len(line.lstrip())
                continuation = []
                for j in range(i + 1, len(lines)):
                    following = lines[j]
                    stripped = following.strip()
                    depth = len(following) - len(following.lstrip())
                    if not stripped:
                        continuation.append('')
                        continue
                    if depth <= indent:
                        break
                    continuation.append(following.rstrip('\r\n'))
                    consumed = j
                # Remove only the queue's common indentation. Code indentation
                # and internal blank lines are part of the task contract.
                while continuation and not continuation[-1]:
                    continuation.pop()
                margin = min([indent + 2] + [len(item) - len(item.lstrip())
                                             for item in continuation if item.strip()])
                body = '\n'.join(item[margin:] if item else '' for item in continuation)
                contract = task + ('\n' + body if continuation else '')
                entries.append((i, contract, text.startswith('- [ ]'), section))
            elif section == 'ready' and text.startswith('- [ ]'):
                raise ValueError('empty ready checkbox on line ' + str(i + 1))
        elif section == 'ready' and re.match(r'^-\s*\[', text):
            raise ValueError('malformed ready checkbox on line ' + str(i + 1))
    if not ready:
        raise ValueError('queue has no ## ready section')
    if fence is not None:
        raise ValueError('queue has an unclosed code fence')
    return entries


def queue_entries(data):
    return [(i, task) for i, task, pending, section in queue_items(data) if pending and section == 'ready']


def queue_stats(data):
    items = queue_items(data)
    return {'ready': sum(pending and section == 'ready' for _, _, pending, section in items),
            'done': sum(not pending for _, _, pending, _ in items)}


def read_queue(path):
    fd = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > 4 * 1024 * 1024:
            raise ValueError('queue must be a regular file no larger than 4 MiB')
        data = source.read(4 * 1024 * 1024 + 1)
    queue_entries(data)  # Validate the entire queue before dispatching even its first leaf.
    return data


def done_queue(data, task):
    lines = data.decode('utf-8').splitlines(keepends=True)
    for i, found in queue_entries(data):
        if found == task:
            lines[i] = lines[i].replace('- [ ]', '- [x]', 1)
            return ''.join(lines).encode('utf-8')
    raise ValueError('accepted task line not found in queue.md')


def git(*args, optional=False):
    run = subprocess.run(['git', *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if run.returncode and not optional:
        raise ValueError('git snapshot failed: ' + run.stderr.decode('utf-8', 'replace').strip())
    return run.stdout if not run.returncode else None


def save_evidence_blob(blobs, sha, data):
    target = blobs / sha
    if os.path.lexists(target):
        if not stat.S_ISREG(target.lstat().st_mode) or target.stat().st_size != len(data):
            raise ValueError('invalid existing evidence blob')
        return
    shared = STATE / 'evidence' / '.blobs' / sha
    if not os.path.lexists(shared):
        atomic(shared, data)
    elif not stat.S_ISREG(shared.lstat().st_mode) or shared.stat().st_size != len(data):
        raise ValueError('invalid shared evidence blob')
    try:
        os.link(shared, target, follow_symlinks=False)
    except OSError as error:
        # Deduplication is optional. Use the bytes hashed from the source, not a
        # second read of a mutable file. Preserve IO/collision errors and halts.
        if error.errno not in {errno.EPERM, errno.EXDEV, errno.EMLINK, errno.ENOTSUP, errno.EOPNOTSUPP}:
            raise
        if os.path.lexists(target):
            raise
        atomic(target, data)


def snapshot(directory, save=False):
    # Non-Git legacy runners have no source inventory. This limitation is explicit
    # in their evidence; strict leaf entrypoints require a Git working tree.
    git_root = git('rev-parse', '--show-toplevel', optional=True)
    if git_root is None:
        return {'git': False, 'head': None, 'index_sha256': None, 'files': {}}
    root = Path(os.fsdecode(git_root).strip()).resolve()
    if root != Path.cwd().resolve():
        raise ValueError('run leaf tasks from the Git repository root')
    head = git('rev-parse', '--verify', 'HEAD', optional=True)
    index = git('ls-files', '--stage', '-z')
    names = git('ls-files', '-z', '--cached', '--others', '--exclude-standard').split(b'\0')
    names.extend(os.fsencode(str(p)) for p in (STATE / 'gate.sh', STATE / 'review-leaf.sh') if p.exists() or p.is_symlink())
    if len(set(names)) > 50000:
        raise ValueError('snapshot exceeds the 50000-path budget')
    total = 0
    files = {}
    blobs = directory / 'blobs'
    if save:
        shared = STATE / 'evidence' / '.blobs'
        if any(p.is_symlink() for p in (STATE, shared.parent, shared, directory, blobs)):
            raise ValueError('evidence storage must not be a symlink')
        blobs.mkdir(exist_ok=True)
        shared.mkdir(exist_ok=True)
    for raw in sorted(set(names)):
        if not raw:
            continue
        name = os.fsdecode(raw)
        if name.startswith(('.codingkeeper/', '.codexc/')) and name not in ('.codingkeeper/gate.sh', '.codingkeeper/review-leaf.sh'):
            continue
        path = Path(name)
        try:
            info = path.lstat()
        except FileNotFoundError:
            files[name] = {'kind': 'missing'}
            continue
        save_blob = True
        if stat.S_ISLNK(info.st_mode):
            data = os.fsencode(os.readlink(path))
            kind = 'symlink'
        elif stat.S_ISREG(info.st_mode):
            # 16 MiB/file 与 128 MiB/source 预算只约束证据 blob 存储: 超限文件
            # 流式哈希照记 (完整性不变), 内容不拷贝 — vendored 大数据文件
            # (tessdata 类) 不应剥夺炉子的验收资格 (2026-11-12 实证: 19.2 MiB
            # 的 chi_sim.traineddata.gz 让该炉永远过不了严格验收)。
            if info.st_size > 16 * 1024 * 1024 or total + info.st_size > 128 * 1024 * 1024:
                save_blob = False
            else:
                total += info.st_size
            fd = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, 'rb') as stream:
                actual = os.fstat(stream.fileno())
                if not stat.S_ISREG(actual.st_mode) or (actual.st_dev, actual.st_ino) != (info.st_dev, info.st_ino):
                    raise ValueError('source changed during snapshot: ' + name)
                if save_blob:
                    data = stream.read(16 * 1024 * 1024 + 1)
                else:
                    hasher = hashlib.sha256()
                    for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b''):
                        hasher.update(chunk)
                    data = None
                after = os.fstat(stream.fileno())
            if (len(data) if data is not None else info.st_size) != info.st_size or (after.st_size, after.st_mtime_ns, after.st_ctime_ns) != (info.st_size, info.st_mtime_ns, info.st_ctime_ns):
                raise ValueError('source changed during snapshot: ' + name)
            kind = 'file'
        elif stat.S_ISDIR(info.st_mode):
            # Gitlinks need their checkout identity as well as the parent index.
            checkout = subprocess.run(['git', '-C', name, 'rev-parse', '--show-toplevel'], capture_output=True)
            if checkout.returncode or Path(os.fsdecode(checkout.stdout).strip()).resolve() != path.resolve():
                raise ValueError('uninitialized or unverifiable submodule: ' + name)
            child = subprocess.run(['git', '-C', name, 'rev-parse', 'HEAD'], capture_output=True)
            dirty = subprocess.run(['git', '-C', name, 'status', '--porcelain',
                                    '--untracked-files=all', '--ignore-submodules=none'], capture_output=True)
            if child.returncode or dirty.returncode or dirty.stdout:
                raise ValueError('unverifiable or dirty submodule: ' + name)
            data = child.stdout
            kind = 'gitlink'
        else:
            raise ValueError('unsupported source file: ' + name)
        if kind == 'file' and data is None:
            # 超限大文件: 流式哈希结果, 内容不进证据 (blob: False)
            files[name] = {'kind': kind, 'mode': stat.S_IMODE(info.st_mode),
                           'sha256': hasher.hexdigest(), 'size': info.st_size, 'blob': False}
            continue
        sha = digest(data)
        files[name] = {'kind': kind, 'mode': stat.S_IMODE(info.st_mode), 'sha256': sha, 'size': len(data)}
        if save:
            save_evidence_blob(blobs, sha, data)
    if head != git('rev-parse', '--verify', 'HEAD', optional=True) or index != git('ls-files', '--stage', '-z'):
        raise ValueError('Git HEAD/index changed during snapshot')
    return {'git': True, 'head': os.fsdecode(head).strip() if head else None, 'index_sha256': digest(index), 'files': files}


def manifest(directory, which):
    return read_json(directory / (which + '.json'))


def source_files(value):
    # Blob availability is storage metadata; it must not change source identity.
    return {name: {key: item for key, item in entry.items() if key != 'blob'}
            for name, entry in value['files'].items()}


def source_identity(value):
    return {**value, 'files': source_files(value)}


def fingerprint(value):
    return digest(encode(source_identity(value)))


def read_fuel_cursor():
    path = STATE / 'burn-cursor.json'
    if not path.exists() and not path.is_symlink():
        return None
    if path.lstat().st_size > 60 * 1024:
        raise ValueError('burn cursor exceeds 60 KiB')
    value = read_json(path)
    position = value.get('next') if isinstance(value, dict) else None
    if type(position) is not int or not 0 <= position <= 2**63:
        raise ValueError('invalid burn cursor; inspect burn-cursor.json')
    for key in ('catalog', 'checked_catalog'):
        if key in value and (not isinstance(value[key], str) or not re.fullmatch(r'[0-9a-f]{64}', value[key])):
            raise ValueError('invalid burn cursor catalog signature')
    pending = value.get('pending')
    if pending is not None:
        if (not isinstance(pending, dict) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', str(pending.get('id', '')))
                or not isinstance(pending.get('token'), str) or not re.fullmatch(r'[0-9a-f]{32}', pending['token'])
                or type(pending.get('next')) is not int or not 0 <= pending['next'] <= FUEL_CATALOG_LIMIT):
            raise ValueError('invalid pending fuel; inspect burn-cursor.json')
    completed = value.get('completed')
    if completed is not None and (not isinstance(completed, str) or not re.fullmatch(r'[0-9a-f]{32}', completed)):
        raise ValueError('invalid completed fuel token')
    return value


def active_fuel():
    active = STATE / 'active-leaf.json'
    if not os.path.lexists(active):
        return None
    info = read_json(active)
    if not isinstance(info, dict) or not re.fullmatch('[a-f0-9]{32}', str(info.get('id', ''))):
        raise ValueError('invalid active leaf')
    if info.get('task_b64') != '':
        return None
    directory = STATE / 'evidence' / info['id']
    if (directory.is_symlink() or directory.parent.is_symlink() or read_json(directory / 'leaf.json') != info
            or info.get('project') != str(Path.cwd().resolve())):
        raise ValueError('cannot verify active fuel identity')
    return info


def check_fuel_change():
    active = active_fuel()
    if active:
        directory = STATE / 'evidence' / active['id']
        if ((directory / 'candidate.json').exists() or (directory / 'session-rollover.json').exists()
                or source_files(snapshot(directory)) != source_files(manifest(directory, 'baseline'))):
            raise ValueError('fuel changed with unaccepted work; inspect active-leaf.json and evidence before resuming')


def settle_fuel(fuel, *, verify_only=False, allow_completed=True):
    """Validate a reservation and, under acceptance.lock, advance it exactly once."""
    token = fuel['token']
    if not token:  # non-rotating text has no catalog cursor
        return
    cursor = read_fuel_cursor() or {}
    if allow_completed and cursor.get('completed') == token:
        return
    pending = cursor.get('pending')
    if not pending or pending['token'] != token or pending['id'] != fuel.get('id', pending['id']):
        raise ValueError('fuel completion does not match the pending direction')
    if not verify_only:
        cursor.update(next=pending['next'], completed=token)
        del cursor['pending']
        atomic(STATE / 'burn-cursor.json', encode(cursor))


def finish_noop(directory):
    info = active_fuel()
    if (not info or not info.get('fuel') or directory != (STATE / 'evidence' / info['id']).resolve()
            or (STATE / 'acceptance.pending.json').exists() or (directory / 'accepted.json').exists()):
        raise ValueError('cannot settle another fuel turn')
    marker = directory / 'noop.json'
    summary = {'id': info['id'], 'fuel': info['fuel']}
    if marker.exists():
        if read_json(marker) != summary:
            raise ValueError('inconsistent no-change record')
    else:
        if (STATE / 'loop.halt').exists():
            raise ValueError('manual halt prevents fuel settlement')
        settle_fuel(info['fuel'], verify_only=True, allow_completed=False)
        if source_files(snapshot(directory)) != source_files(manifest(directory, 'baseline')):
            raise ValueError('source changed before idle settlement')
        atomic(marker, encode(summary))
    settle_fuel(info['fuel'])
    (STATE / 'active-leaf.json').unlink()
    sync_dir(STATE)
    prune_after_close()


def begin(task_b64, direction='', token='', goal=''):
    active = STATE / 'active-leaf.json'
    fuel = None
    if not task_b64 and direction:
        if not goal or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', direction) or (not token and direction != 'custom'):
            raise ValueError('invalid idle goal')
        fuel = {'id': direction, 'token': token, 'goal_sha256': digest(goal.encode())}
        settle_fuel(fuel, verify_only=True, allow_completed=False)
    if active.exists():
        old = read_json(active)
        directory = STATE / 'evidence' / old['id']
        if old['task_b64'] == task_b64 and (directory / 'baseline.json').is_file():
            if task_b64:
                print(directory.resolve())
                return
            if fuel and active_fuel().get('fuel') == fuel:
                if (directory / 'goal.txt').read_bytes() != goal.encode() or (directory / 'noop.json').exists():
                    raise ValueError('inconsistent idle goal or unclosed turn')
                print(directory.resolve())
                return
        # Ready work has priority only once the previous idle work is safe to leave.
        if old.get('task_b64') == '':
            check_fuel_change()
    ident = uuid.uuid4().hex
    directory = STATE / 'evidence' / ident
    directory.mkdir(parents=True, mode=0o700)
    baseline = snapshot(directory, save=True)
    if os.environ.get('CODEXC_REQUIRE_GATE') == '1' and not baseline['git']:
        raise ValueError('strict leaf acceptance requires a Git repository for source evidence')
    atomic(directory / 'baseline.json', encode(baseline))
    info = {'id': ident, 'task_b64': task_b64, 'project': str(Path.cwd().resolve())}
    if fuel:
        info['fuel'] = fuel
        atomic(directory / 'goal.txt', goal.encode())
    atomic(directory / 'leaf.json', encode(info))
    atomic(active, encode(info))
    print(directory.resolve())


def candidate(directory):
    current = snapshot(directory, save=True)
    atomic(directory / 'candidate.json', encode(current))
    baseline = manifest(directory, 'baseline')
    before_files, after_files = source_files(baseline), source_files(current)
    changed = [name for name in sorted(set(before_files) | set(after_files))
               if before_files.get(name) != after_files.get(name)]
    lines = ['Baseline HEAD: ' + str(baseline['head']), 'Candidate HEAD: ' + str(current['head']),
             'Baseline fingerprint: ' + fingerprint(baseline), 'Candidate fingerprint: ' + fingerprint(current),
             'Changed paths: ' + json.dumps(changed, ensure_ascii=True), '']
    rendered = 0
    for name in changed:
        old = baseline['files'].get(name, {})
        new = current['files'].get(name, {})
        if (not old.get('blob', True) or not new.get('blob', True)
                or old.get('size', 0) + new.get('size', 0) > 256 * 1024 or rendered > 1024 * 1024):
            lines.append('Diff omitted for bounded rendering: ' + name + '; inspect manifest hashes and available blobs or source files.\n')
            continue
        before = (directory / 'blobs' / old['sha256']).read_bytes() if old.get('sha256') else b''
        after = (directory / 'blobs' / new['sha256']).read_bytes() if new.get('sha256') else b''
        if before.count(b'\n') + after.count(b'\n') > 4000:
            lines.append('Diff omitted for bounded rendering: ' + name + '; inspect manifest hashes and available blobs or source files.\n')
            continue
        try:
            a, b = before.decode('utf-8'), after.decode('utf-8')
            if '\x00' in a or '\x00' in b:
                raise UnicodeError()
            difference = list(difflib.unified_diff(a.splitlines(True), b.splitlines(True),
                                                  fromfile='baseline/' + name, tofile='candidate/' + name))
            rendered += sum(map(len, difference))
            lines.extend(difference)
        except UnicodeError:
            lines.append('Binary or symlink change: ' + name + '\n')
    atomic(directory / 'changes.diff', '\n'.join(lines).encode('utf-8'))


def receipt_present(journal, line):
    try:
        fd = os.open(str(journal), os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, 'rb') as source:
            if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                raise ValueError('acceptance journal must be a regular file')
            return any(item == line.encode('utf-8') for item in source)
    except FileNotFoundError:
        return False


def prune_evidence_locked():
    raw = os.environ.get('CODEXC_EVIDENCE_KEEP', '50')
    if not re.fullmatch(r'[0-9]{1,5}', raw) or int(raw) > 10000:
        raise ValueError('retention CODEXC_EVIDENCE_KEEP must be 0..10000')
    keep = int(raw)
    if keep == 0:
        return
    protected = set()
    for name in ('active-leaf.json', 'acceptance.pending.json'):
        path = STATE / name
        if path.exists() or path.is_symlink():
            info = read_json(path)
            ident = info.get('id') if isinstance(info, dict) else None
            if not isinstance(ident, str) or not re.fullmatch(r'[0-9a-f]{32}', ident):
                raise ValueError('retention cannot verify ' + name)
            protected.add(ident)
    evidence = STATE / 'evidence'
    if evidence.is_symlink():
        raise ValueError('retention evidence directory must not be a symlink')
    if not evidence.exists():
        return
    accepted, noops = [], []
    for directory in evidence.iterdir():
        if (not re.fullmatch(r'[0-9a-f]{32}', directory.name)
                or directory.is_symlink() or not directory.is_dir()):
            continue
        receipt = directory / 'accepted.json'
        history = accepted
        if not os.path.lexists(receipt):
            receipt = directory / 'noop.json'
            history = noops
        if not receipt.exists() or receipt.is_symlink() or not receipt.is_file():
            continue  # unaccepted work remains available for recovery/review
        info = read_json(receipt)
        if not isinstance(info, dict) or info.get('id') != directory.name:
            raise ValueError('retention cannot verify receipt: ' + str(receipt))
        history.append((receipt.stat().st_mtime_ns, directory.name, directory))
    # Validate all metadata before deleting anything. Protected old transactions
    # are additional to the most recent keep receipts.
    for history in (accepted, noops):
        history.sort(reverse=True)
        protected.update(item[1] for item in history[:keep])
    for _, ident, directory in accepted + noops:
        if ident not in protected:
            shutil.rmtree(directory)
    shared = evidence / '.blobs'
    if shared.is_symlink():
        raise ValueError('retention shared blob directory must not be a symlink')
    if shared.is_dir():
        for path in shared.iterdir():
            if not re.fullmatch(r'[0-9a-f]{64}', path.name):
                continue
            info = path.lstat()
            # Each retained manifest owns hard links; GC only unreferenced
            # regular blobs while snapshot writers hold this same lock.
            if stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                path.unlink()
        sync_dir(shared)
    sync_dir(evidence)


def _pending_bytes(value, name):
    if not isinstance(value, str) or len(value) > 8 * 1024 * 1024:
        raise ValueError('pending ' + name + ' must be a bounded base64 string')
    try:
        data = base64.b64decode(value, validate=True)
    except (ValueError, TypeError, base64.binascii.Error) as error:
        raise ValueError('pending ' + name + ' is not valid base64') from error
    return data


def validate_pending(tx):
    """Validate recovery metadata before it can mutate queue/journal/evidence.

    Pending state is still written in the project workspace, so this is an
    integrity/ambiguity check rather than an OS security boundary.  In
    particular, only the evidence directory belonging to the recorded leaf is
    accepted; arbitrary receipt paths and queue transitions are rejected.
    """
    if not isinstance(tx, dict):
        raise ValueError('pending acceptance must be an object')
    ident = tx.get('id')
    if not isinstance(ident, str) or not re.fullmatch(r'[0-9a-f]{32}', ident):
        raise ValueError('pending acceptance has an invalid leaf id')
    directory = tx.get('directory')
    if not isinstance(directory, str) or '\0' in directory:
        raise ValueError('pending acceptance has an invalid evidence path')
    evidence = STATE / 'evidence'
    if evidence.is_symlink() or not evidence.is_dir():
        raise ValueError('pending acceptance evidence root is unavailable')
    expected = evidence.resolve() / ident
    supplied = Path(directory)
    # Check the evidence leaf itself before resolve(): resolve() erases a
    # symlink at that final path and could otherwise bless a directory moved
    # outside the evidence root. The root is independently required to be a
    # real directory above.
    if (supplied.is_symlink() or os.path.abspath(str(supplied)) != str(expected)
            or not expected.is_dir()):
        raise ValueError('pending acceptance evidence path is outside its leaf directory')
    actual = expected
    info = read_json(actual / 'leaf.json')
    if not isinstance(info, dict) or info.get('id') != ident:
        raise ValueError('pending acceptance leaf metadata does not match its id')
    baseline = read_json(actual / 'baseline.json')
    candidate = read_json(actual / 'candidate.json')
    for name, manifest_value in (('baseline', baseline), ('candidate', candidate)):
        if not isinstance(manifest_value, dict) or not isinstance(manifest_value.get('files'), dict):
            raise ValueError('pending acceptance has an invalid ' + name + ' manifest')
        recorded = tx.get(name)
        if not isinstance(recorded, str) or not re.fullmatch(r'[0-9a-f]{64}', recorded):
            raise ValueError('pending acceptance has an invalid ' + name + ' fingerprint')
        if fingerprint(manifest_value) != recorded:
            raise ValueError('pending acceptance ' + name + ' manifest changed')
    line = tx.get('line')
    if (not isinstance(line, str) or len(line) > 64 * 1024 or '\0' in line
            or not line.endswith('\n') or '\n' in line[:-1]):
        raise ValueError('pending acceptance has an invalid journal line')
    marker = '| receipt=' + ident + ' | evidence=' + str(actual) + '\n'
    if marker not in line:
        raise ValueError('pending acceptance journal line is not bound to its evidence')
    before = _pending_bytes(tx.get('before'), 'before')
    after = _pending_bytes(tx.get('after'), 'after')
    queue_items(before); queue_items(after)
    task_b64 = tx.get('task_b64', info.get('task_b64'))
    if not isinstance(task_b64, str) or len(task_b64) > 256 * 1024:
        raise ValueError('pending acceptance has an invalid task binding')
    try:
        task = base64.b64decode(task_b64, validate=True).decode('utf-8') if task_b64 else ''
    except (ValueError, TypeError, base64.binascii.Error, UnicodeError) as error:
        raise ValueError('pending acceptance task binding is not valid UTF-8 base64') from error
    if info.get('fuel') != tx.get('fuel') or (task_b64 and 'fuel' in tx):
        raise ValueError('pending acceptance fuel binding changed')
    if 'fuel' in tx:
        settle_fuel(tx['fuel'], verify_only=True)
    leaf_task = info.get('task_b64')
    if leaf_task != task_b64:
        raise ValueError('pending acceptance task does not match its leaf metadata')
    if task_b64:
        if done_queue(before, task) != after:
            raise ValueError('pending acceptance queue transition does not complete its bound task')
    elif before != after:
        raise ValueError('idle acceptance must not change the queue')
    mode = tx.get('mode')
    if not isinstance(mode, int) or mode < 0 or mode > 0o777:
        raise ValueError('pending acceptance has an invalid queue mode')
    return before, after


def recover_locked():
    pending = STATE / 'acceptance.pending.json'
    if not pending.exists():
        info = active_fuel()
        if info:
            directory = (STATE / 'evidence' / info['id']).resolve()
            if (directory / 'noop.json').exists():
                finish_noop(directory)
        return
    tx = read_json(pending)
    before, after = validate_pending(tx)
    queue = STATE / 'queue.md'
    journal = STATE / 'journal'
    current = read_queue(queue)
    if current not in (before, after):
        raise ValueError('pending acceptance conflicts with queue edits; inspect acceptance.pending.json')
    # Commit queue, then journal. Pending is durable before either write. If the
    # second write fails, restore the task; after a crash this same protocol replays.
    try:
        recorded = receipt_present(journal, tx['line'])
        if current != after:
            atomic(queue, after, tx['mode'])
        if not recorded:
            fd = os.open(str(journal), os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
            try:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    raise ValueError('acceptance journal must be a regular file')
                data = tx['line'].encode('utf-8')
                size = os.fstat(fd).st_size
                if size and os.pread(fd, 1, size - 1) != b'\n':
                    data = b'\n' + data
                offset = 0
                while offset < len(data):
                    written = os.write(fd, data[offset:])
                    if written <= 0:
                        raise OSError('journal append made no progress')
                    offset += written
                os.fsync(fd)
            finally:
                os.close(fd)
        atomic(Path(tx['directory']) / 'accepted.json', encode(tx))
        if 'fuel' in tx:
            settle_fuel(tx['fuel'])
    except (OSError, ValueError):
        # A confirmed journal receipt is replayable. Do not undo it and produce
        # an accepted receipt with an unchecked queue. Otherwise restore ready.
        try:
            recorded = receipt_present(journal, tx['line'])
        except (OSError, ValueError):
            recorded = False
        if not recorded and read_queue(queue) == after:
            atomic(queue, before, tx['mode'])
        raise
    active = STATE / 'active-leaf.json'
    if active.exists() and read_json(active).get('id') == tx['id']:
        active.unlink()
    pending.unlink()
    sync_dir(STATE)
    prune_after_close()


def prune_after_close():
    try:
        prune_evidence_locked()
    except (OSError, ValueError) as error:
        # Acceptance is already durable. A storage cleanup failure cannot revoke
        # its queue/journal receipt or make a successful task run twice.
        print('leaf evidence retention deferred: ' + str(error), file=sys.stderr)


def locked(action):
    STATE.mkdir(exist_ok=True)
    fd = os.open(str(STATE / 'acceptance.lock'), os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'a+') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        action()


def transport_park():
    """Latch once under the acceptance lock. A prior pause always wins."""
    if STATE.is_symlink():
        raise ValueError('state directory cannot be a symlink')

    def park():
        if not create_halt_if_missing(TRANSPORT_HALT.encode()):
            return
        path = STATE / 'status.json'
        try:
            prior = read_json(path)
        except (OSError, ValueError, RecursionError):
            prior = None
        status = prior if isinstance(prior, dict) else {}
        status.update(project=str(Path.cwd()), tool='codex', active=False, parked=True,
                      phase='waiting_transport', next_run_at=0, ts=int(time.time()))
        status.setdefault('task', halt_guidance(TRANSPORT_HALT))
        atomic(path, encode(status))

    locked(park)


def transport_parked():
    try:
        return read_halt() == TRANSPORT_HALT.encode()
    except (OSError, ValueError):
        return False


def halt_signature():
    try:
        info = os.lstat(STATE / 'loop.halt')
    except FileNotFoundError:
        return 'missing'
    if not stat.S_ISREG(info.st_mode):
        raise ValueError('loop.halt must be a regular file')
    return '{}:{}:{}:{}:{}'.format(info.st_dev, info.st_ino, info.st_mtime_ns,
                                   info.st_ctime_ns, info.st_size)


def read_halt():
    path = STATE / 'loop.halt'
    info = os.lstat(path)
    if not stat.S_ISREG(info.st_mode):
        raise ValueError('loop.halt must be a regular file')
    fd = os.open(str(path), os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as source:
        opened = os.fstat(source.fileno())
        if (not stat.S_ISREG(opened.st_mode)
                or (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino)):
            raise ValueError('loop.halt changed while reading')
        return source.read()


def create_halt_if_missing(data):
    fd, temporary = tempfile.mkstemp(prefix='.halt-', dir=STATE)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        created = False
        try:
            os.link(temporary, STATE / 'loop.halt')
            sync_dir(STATE)
            created = True
        except FileExistsError:
            pass  # an existing operator/runner pause is authoritative
    finally:
        os.unlink(temporary)
    return created


def accept(directory, task_b64, detail):
    if (STATE / 'loop.halt').exists():
        raise ValueError('manual halt prevents new acceptance')
    if source_identity(snapshot(directory)) != source_identity(manifest(directory, 'candidate')):
        raise ValueError('candidate changed after gate/review; refusing acceptance')
    info = read_json(directory / 'leaf.json')
    queue = STATE / 'queue.md'
    before = read_queue(queue)
    task = base64.b64decode(task_b64).decode('utf-8') if task_b64 else '(idle 持续改进)'
    after = done_queue(before, task) if task_b64 else before
    line = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S') + ' | ' + ' / '.join(task.splitlines()) + ' | ' + detail
    line += ' | receipt=' + info['id'] + ' | evidence=' + str(directory) + '\n'
    tx = {'id': info['id'], 'directory': str(directory.resolve()), 'before': base64.b64encode(before).decode(),
          'after': base64.b64encode(after).decode(), 'mode': stat.S_IMODE(queue.stat().st_mode), 'line': line,
          'task_b64': task_b64,
          'baseline': fingerprint(manifest(directory, 'baseline')), 'candidate': fingerprint(manifest(directory, 'candidate'))}
    def commit():
        recover_locked()
        if (STATE / 'loop.halt').exists():
            raise ValueError('manual halt prevents new acceptance')
        if 'fuel' in info:
            if active_fuel() != info or task_b64:
                raise ValueError('active fuel changed before acceptance')
            tx['fuel'] = info['fuel']
            settle_fuel(tx['fuel'], verify_only=True, allow_completed=False)
        # No unresolved old transaction may be overwritten.
        if read_queue(queue) != before:
            raise ValueError('queue changed during acceptance; retry from current queue')
        if source_identity(snapshot(directory)) != source_identity(manifest(directory, 'candidate')):
            raise ValueError('candidate changed while waiting for acceptance lock')
        atomic(STATE / 'acceptance.pending.json', encode(tx))
        recover_locked()
    locked(commit)


def reserve_rollover(directory, tool, expected):
    """Bound automatic conversation changes to one attempt per active work item."""
    info = read_json(STATE / 'active-leaf.json')
    ident = info['id']
    if (not re.fullmatch('[a-f0-9]{32}', ident) or info.get('project') != str(Path.cwd().resolve())
            or directory.is_symlink() or (STATE / 'evidence').is_symlink()
            or directory.resolve() != (STATE / 'evidence').resolve() / ident
            or read_json(directory / 'leaf.json') != info or (STATE / 'loop.halt').exists()
            or (STATE / 'acceptance.pending.json').exists() or (directory / 'accepted.json').exists()):
        raise ValueError('cannot bind session handoff to current work')
    marker = directory / 'session-rollover.json'
    if os.path.lexists(marker):
        raise ValueError('session handoff already attempted for this work item')
    if info.get('task_b64'):
        first = next(iter(queue_entries(read_queue(STATE / 'queue.md'))), None)
        if not first or base64.b64encode(first[1].encode()).decode() != info['task_b64']:
            raise ValueError('queued task changed before session handoff')
    elif info.get('fuel'):
        settle_fuel(info['fuel'], verify_only=True, allow_completed=False)
    if tool == 'codex':
        atomic(marker, encode({'tool': tool}))
        return
    if tool not in ('zcode', 'dsh') or not re.fullmatch('[a-f0-9]{64}', expected):
        raise ValueError('unsupported session handoff')
    path = STATE / (tool + '-session-id')
    configured = os.environ.get(tool.upper() + '_SESSION_FILE', str(path))
    if os.path.abspath(configured) != str(path.absolute()) or STATE.is_symlink():
        raise ValueError('custom session path requires manual handoff')
    retry = Path(str(path) + '.retry')
    if tool == 'zcode' and os.path.lexists(retry):
        if os.path.lexists(path):
            raise ValueError('ambiguous ZCode retry identity')
        path = retry
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('session identity must be a regular file')
        raw = stream.read(8195)
    if len(raw) > 8194 or digest(raw.rstrip(b'\r\n')) != expected:
        raise ValueError('session changed before handoff')
    # Keep the original pointer in the private leaf. The app's own history,
    # databases and sidebar are untouched. A crash cannot consume a second try.
    archive = directory / 'previous-session-id'
    if os.path.lexists(archive):
        raise ValueError('session archive already exists')
    atomic(marker, encode({'tool': tool, 'previous': expected}))
    os.replace(path, archive)
    sync_dir(directory)
    sync_dir(STATE)


def main():
    command = sys.argv[1]
    if command == 'next':
        data = read_queue(Path(sys.argv[2]))
        for i, task in queue_entries(data):
            print(str(i + 1) + '\t' + base64.b64encode(task.encode()).decode())
            break
    elif command == 'count':
        print(queue_stats(read_queue(Path(sys.argv[2])))['ready'])
    elif command == 'mark':
        path = Path(sys.argv[2]); data = read_queue(path)
        try:
            after = done_queue(data, base64.b64decode(sys.argv[3]).decode('utf-8'))
        except ValueError:
            print('not-found'); return
        atomic(path, after, stat.S_IMODE(path.stat().st_mode)); print('marked')
    elif command == 'halt-transport':
        transport_park()
    elif command == 'halt':
        reason = sys.argv[2]
        locked(lambda: create_halt_if_missing(reason.encode('utf-8')))
    elif command == 'halt-read-b64':
        print(base64.b64encode(read_halt()).decode('ascii'))
    elif command == 'halt-create-b64':
        payload = base64.b64decode(sys.argv[2].encode('ascii'), validate=True)
        locked(lambda: create_halt_if_missing(payload))
    elif command == 'halt-park':
        result = []
        def create_park_halt():
            created = create_halt_if_missing(sys.argv[2].encode('utf-8'))
            result.append(('created:' if created else 'existing:') + halt_signature())
        locked(create_park_halt)
        print(result[0])
    elif command == 'pause':
        reason = sys.argv[2] if len(sys.argv) > 2 else 'operator pause'
        def create_manual_halt():
            path = STATE / 'loop.halt'
            mode = 0o600
            try:
                info = os.lstat(path)
                if not stat.S_ISREG(info.st_mode):
                    raise ValueError('loop.halt must be a regular file')
                mode = stat.S_IMODE(info.st_mode)
            except FileNotFoundError:
                pass
            atomic(path, reason.encode('utf-8'), mode)
        locked(create_manual_halt)
    elif command == 'resume':
        def remove_halt():
            path = STATE / 'loop.halt'
            try:
                info = os.lstat(path)
            except FileNotFoundError:
                return
            if not stat.S_ISREG(info.st_mode):
                raise ValueError('loop.halt must be a regular file')
            path.unlink()
            sync_dir(STATE)
        locked(remove_halt)
    elif command == 'halt-signature':
        print(halt_signature())
    elif command == 'resume-if-match':
        expected = sys.argv[2]
        result = []
        def remove_matching_halt():
            current = halt_signature()
            if current == 'missing':
                result.append('missing')
            elif current != expected:
                result.append('changed')
            else:
                (STATE / 'loop.halt').unlink()
                sync_dir(STATE)
                result.append('removed')
        locked(remove_matching_halt)
        print(result[0])
        if result[0] == 'changed':
            sys.exit(3)
    elif command == 'spawn-if-unhalted':
        log_path = Path(sys.argv[2])
        result = []
        def spawn_unhalted():
            if (STATE / 'loop.halt').exists():
                result.append(False)
                return
            with open(log_path, 'ab') as output:
                subprocess.Popen(['nohup', 'zcodec', 'run'], stdin=subprocess.DEVNULL,
                                 stdout=output, stderr=subprocess.STDOUT,
                                 close_fds=True, start_new_session=True)
            result.append(True)
        locked(spawn_unhalted)
        if not result[0]:
            print('halted')
            sys.exit(1)
        print('spawned')
    elif command == 'begin':
        goal = sys.stdin.read() if len(sys.argv) == 5 else ''
        locked(lambda: begin(*sys.argv[2:], goal=goal))
    elif command == 'recover':
        locked(recover_locked)
    elif command == 'prune':
        locked(prune_evidence_locked)
    else:
        directory = Path(sys.argv[2])
        if command == 'noop':
            locked(lambda: finish_noop(directory))
        elif command == 'rollover':
            locked(lambda: reserve_rollover(directory, sys.argv[3], sys.argv[4]))
        elif command == 'candidate':
            locked(lambda: candidate(directory))
        elif command == 'verify':
            if source_identity(snapshot(directory)) != source_identity(manifest(directory, 'candidate')):
                raise ValueError('source changed during gate/review')
        elif command == 'changed':
            print('1' if source_files(snapshot(directory)) != source_files(manifest(directory, 'baseline')) else '0')
        elif command == 'accept':
            accept(directory, sys.argv[3], sys.argv[4])
        else:
            raise ValueError('unknown leaf command')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, UnicodeError) as error:
        print('leaf evidence: ' + str(error), file=sys.stderr)
        sys.exit(2)
