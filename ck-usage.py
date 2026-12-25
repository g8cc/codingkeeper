#!/usr/bin/env python3
"""Project-scoped usage ledger and hard request/token budget.

The ledger is deliberately provider-neutral. Adapters may emit one of the
bounded ``CK_USAGE_*`` lines or a JSON ``usage`` object; missing provider
accounting is recorded as *unknown*, never as zero. Prompts, command lines and
credentials are not persisted.
"""
import argparse
from decimal import Decimal, DecimalException, ROUND_HALF_UP
from contextlib import closing, contextmanager
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import runpy
import stat
import sqlite3
import subprocess
import tempfile
import time
import uuid

_process_identity = runpy.run_path(str(Path(__file__).resolve().with_name('ck-review-process.py')))['identity']

SCHEMA = 1
MAX_FILE = 32 * 1024 * 1024
MAX_OUTPUT = 16 * 1024 * 1024
PHASES = {'worker', 'repair', 'review'}
TOOLS = {'codex', 'claude', 'pi', 'opencode', 'zcode', 'dsh', 'headless'}
TOKEN = re.compile(r'^[a-f0-9]{32}$')
LEAF = re.compile(r'^[^\x00\r\n]{1,512}$')
KEYS = ('input_tokens', 'output_tokens', 'cost_micros', 'request_count')
MARKERS = {key: 'CK_USAGE_' + key.upper() for key in KEYS}


class UsageError(ValueError):
    pass


class BudgetExceeded(UsageError):
    pass


def project_path(project=None):
    path = Path(project or os.getcwd()).resolve()
    if not path.is_absolute() or not path.is_dir():
        raise UsageError('usage project is not a directory')
    state = path / '.codingkeeper'
    if state.is_symlink():
        raise UsageError('usage state directory cannot be a symlink')
    state.mkdir(mode=0o700, exist_ok=True)
    if not stat.S_ISDIR(state.stat().st_mode):
        raise UsageError('usage state path is not a directory')
    return path


def state_paths(project):
    project = project_path(project)
    state = project / '.codingkeeper'
    return project, state / 'usage.jsonl', state / 'usage.lock', state / 'usage-budget.json', state / 'usage-attempts'


def atomic_write(path, data, mode=0o600):
    path = Path(path)
    path.parent.mkdir(mode=0o700, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.usage-', dir=str(path.parent))
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_regular(path, limit=MAX_FILE):
    path = Path(path)
    if path.is_symlink():
        raise UsageError('usage file cannot be a symlink')
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return b''
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise UsageError('usage file is not regular')
        raw = os.read(fd, limit + 1)
    finally:
        os.close(fd)
    if len(raw) > limit:
        raise UsageError('usage file is too large')
    return raw


def birth(pid):
    try:
        return _process_identity(pid)
    except (OSError, ValueError, subprocess.SubprocessError):
        return ''


def alive(pid, started):
    return bool(started) and birth(pid) == started


@contextmanager
def locked(lock_path):
    lock_path = Path(lock_path)
    lock_path.parent.mkdir(mode=0o700, exist_ok=True)
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise UsageError('usage lock is not regular')
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def load_rows(ledger):
    raw = read_regular(ledger)
    rows = []
    for line in raw.splitlines():
        if not line:
            continue
        try:
            row = json.loads(line)
        except (ValueError, UnicodeError) as error:
            raise UsageError('usage ledger contains invalid JSON') from error
        if not isinstance(row, dict) or row.get('schema') != SCHEMA:
            raise UsageError('usage ledger contains an invalid record')
        rows.append(row)
    return rows


def save_rows(ledger, rows):
    text = ''.join(json.dumps(row, ensure_ascii=False, sort_keys=True) + '\n' for row in rows)
    if len(text.encode()) > MAX_FILE:
        raise UsageError('usage ledger exceeds size limit')
    atomic_write(ledger, text)


def budget(project):
    _, _, _, path, _ = state_paths(project)
    raw = read_regular(path, 64 * 1024)
    if not raw:
        return {}
    try:
        value = json.loads(raw)
    except (ValueError, UnicodeError) as error:
        raise UsageError('usage budget is not valid JSON') from error
    if not isinstance(value, dict):
        raise UsageError('usage budget must be an object')
    result = {}
    for key in ('max_requests', 'max_input_tokens', 'max_output_tokens', 'max_cost_micros',
                'max_unknown_cost_requests', 'max_concurrent'):
        if key not in value or value[key] is None:
            continue
        if type(value[key]) is not int or value[key] < 0:
            raise UsageError('usage budget value must be a non-negative integer: ' + key)
        result[key] = value[key]
    return result


def totals(rows):
    result = {'requests': 0, 'input_tokens': 0, 'output_tokens': 0,
              'cost_micros': 0, 'unknown_cost_requests': 0,
              'unknown_token_requests': 0, 'failed_requests': 0}
    for row in rows:
        requests = int(row.get('request_count', 1))
        result['requests'] += requests
        if row.get('status') != 'success':
            result['failed_requests'] += requests
        if row.get('input_tokens') is None or row.get('output_tokens') is None:
            result['unknown_token_requests'] += requests
        else:
            result['input_tokens'] += row['input_tokens']
            result['output_tokens'] += row['output_tokens']
        if row.get('cost_status') == 'known' and row.get('cost_micros') is not None:
            result['cost_micros'] += row['cost_micros']
        else:
            result['unknown_cost_requests'] += requests
    return result


def check_budget(budget_value, current, active):
    checks = {
        'max_requests': current['requests'] + active,
        'max_input_tokens': current['input_tokens'],
        'max_output_tokens': current['output_tokens'],
        'max_cost_micros': current['cost_micros'],
        'max_concurrent': active,
        # Until an in-flight provider call reports its receipt, conservatively
        # reserve an unknown-cost slot for it. Otherwise concurrent requests
        # could all pass a one-unknown-call budget before any one finishes.
        'max_unknown_cost_requests': current['unknown_cost_requests'] + active,
    }
    for key, actual in checks.items():
        limit = budget_value.get(key)
        if limit is not None and actual >= limit:
            raise BudgetExceeded('%s budget exhausted (%s/%s)' % (key, actual, limit))


def attempt_files(directory):
    directory.mkdir(mode=0o700, exist_ok=True)
    files = []
    for path in directory.iterdir():
        if path.name.startswith('.') or not TOKEN.fullmatch(path.name):
            continue
        if path.is_symlink() or not path.is_file():
            raise UsageError('usage attempt is not a regular file')
        files.append(path)
    return files


def owner_identity(owner_pid=None):
    owner_pid = os.getpid() if owner_pid is None else owner_pid
    if type(owner_pid) is not int or owner_pid <= 1:
        raise UsageError('invalid usage attempt owner')
    started = birth(owner_pid)
    if not started:
        raise UsageError('usage attempt owner is not alive')
    return owner_pid, started


def recover_dead_attempts(rows, attempts):
    """Turn abandoned reservations into durable unknown usage rows.

    A pending attempt is a request reservation, not permission to erase a
    request after its owner dies.  Recover it before checking a new budget so
    a crash cannot create an uncharged request or silently free a request
    slot.  If the ledger already contains the token, only the stale pending
    file is removed; this is the crash window after the ledger append and
    before the unlink.
    """
    changed = False
    live = []
    recovered = []
    known = {row.get('token') for row in rows}
    for path in attempt_files(attempts):
        try:
            value = json.loads(read_regular(path, 64 * 1024))
        except (ValueError, UnicodeError) as error:
            raise UsageError('usage attempt is invalid') from error
        if not isinstance(value, dict) or value.get('schema') != SCHEMA:
            raise UsageError('usage attempt is invalid')
        token = value.get('token')
        if token not in known:
            if alive(value.get('owner'), value.get('owner_birth')):
                live.append(path)
                continue
            started = value.get('started_at')
            if not isinstance(started, (int, float)) or isinstance(started, bool):
                raise UsageError('usage attempt has invalid start time')
            row = dict(value)
            row.update({
                'finished_at': time.time(),
                'duration_ms': max(0, int((time.time() - started) * 1000)),
                'status': 'interrupted',
                'exit_code': 125,
                'input_tokens': None,
                'output_tokens': None,
                'cost_micros': None,
                'request_count': 1,
                'cost_status': 'unknown',
                'usage_status': 'interrupted',
            })
            rows.append(row)
            known.add(token)
            recovered.append(path)
            changed = True
            # Keep a newly recovered reservation until its ledger append has
            # been durably written by the caller.  If that write fails, the
            # pending file remains the retry anchor rather than disappearing
            # before its charge is durable.
            continue
        path.unlink(missing_ok=True)
        changed = True
    return changed, live, recovered


def begin(project, phase, tool, leaf_id, task='', owner_pid=None, native=None):
    project, ledger, lock, _, attempts = state_paths(project)
    if phase not in PHASES or tool not in TOOLS:
        raise UsageError('invalid usage phase or tool')
    if not isinstance(leaf_id, str) or not LEAF.fullmatch(leaf_id):
        raise UsageError('invalid usage leaf id')
    if not isinstance(task, str) or len(task.encode()) > 1024 * 1024:
        raise UsageError('invalid usage task')
    owner_pid, owner_started = owner_identity(owner_pid)
    token = uuid.uuid4().hex
    record = {'schema': SCHEMA, 'token': token, 'project': str(project),
              'phase': phase, 'tool': tool, 'leaf_id': leaf_id,
              'task_sha256': hashlib.sha256(task.encode()).hexdigest(),
              'owner': owner_pid, 'owner_birth': owner_started,
              'started_at': time.time()}
    if native is not None:
        if not isinstance(native, dict) or native.get('tool') != tool:
            raise UsageError('native usage tool does not match request')
        record['native'] = native
    with locked(lock):
        rows = load_rows(ledger)
        changed, live, recovered = recover_dead_attempts(rows, attempts)
        if changed:
            # Persist crash recovery before evaluating the new reservation;
            # even a denied new request must not lose the recovered charge.
            save_rows(ledger, rows)
            for path in recovered:
                path.unlink(missing_ok=True)
        if isinstance(native, dict) and (native.get('pending_creation') or native.get('initial_baseline')):
            # A new thread has exactly one admission before its transcript exists.
            # Keep that claim across failed delivery, settlement and crash recovery.
            previous = rows + [json.loads(read_regular(path, 64 * 1024)) for path in live]
            if any(isinstance(row.get('native'), dict) and row['native'].get('tool') == tool and
                   ((native.get('session_id') and row['native'].get('session_id') == native['session_id']) or
                    (native.get('source') and row['native'].get('source') == native['source']))
                   for row in previous):
                raise UsageError('new native transcript has already been reserved')
        check_budget(budget(project), totals(rows), len(live))
        atomic_write(attempts / token, json.dumps(record, sort_keys=True) + '\n')
    return str(attempts / token)


def nonnegative(value, key):
    if type(value) is not int or value < 0:
        raise ValueError('usage value must be a non-negative integer: ' + key)
    return value


def cost_micros(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        raise ValueError('invalid provider cost')
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount < 0:
            raise ValueError('invalid provider cost')
        return int((amount * Decimal(1_000_000)).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
    except (DecimalException, ValueError):
        raise ValueError('invalid provider cost') from None


def provider_usage_event(record):
    """Return one final provider response usage record, if this is one.

    CLI JSON streams have different envelopes. Only final accounting records
    are accepted: Codex completed turns, Claude's single JSON result, Pi's
    finalized message_end, and OpenCode's completed step-finish part. Partial
    deltas and text payloads are intentionally ignored.
    """
    kind = record.get('type')
    if kind == 'message_end':
        message = record.get('message')
        if isinstance(message, dict) and isinstance(message.get('usage'), dict):
            return 'pi', message['usage'], 1
        return None
    if kind == 'message.part.updated':
        properties = record.get('properties')
        part = properties.get('part') if isinstance(properties, dict) else None
        if isinstance(part, dict) and part.get('type') == 'step-finish':
            tokens = part.get('tokens')
            if not isinstance(tokens, dict):
                tokens = {}
            usage = {'input': tokens.get('input'), 'output': tokens.get('output'),
                     'cost_dollars': part.get('cost')}
            return 'opencode', usage, 1
        return None
    if kind == 'turn.completed' and isinstance(record.get('usage'), dict):
        return 'codex', record['usage'], 1
    if kind == 'result' and isinstance(record.get('usage'), dict):
        if (isinstance(record.get('sessionId'), str) and record['sessionId'].startswith('sess_')
                and any(key in record['usage'] for key in
                        ('source', 'inputTokens', 'outputTokens', 'modelRequestCount'))):
            native = record['usage']
            # Current ZCode exposes camelCase aggregate provider receipts.
            # Estimated totals and absent fields stay unknown; this is not USD.
            usage = ({'input_tokens': native.get('inputTokens'),
                      'output_tokens': native.get('outputTokens')}
                     if native.get('source') == 'provider' else {})
            return 'generic', usage, native.get('modelRequestCount', 1)
        usage = dict(record['usage'])
        if 'total_cost_usd' in record:
            usage['cost_dollars'] = record['total_cost_usd']
        return 'claude', usage, 1
    if isinstance(record.get('usage'), dict):
        # Generic adapter contract retained for third-party wrappers.
        usage = record['usage']
        count = usage.get('request_count', usage.get('requests', 1))
        return 'generic', usage, count
    return None


def parse_usage(path):
    raw = read_regular(path, MAX_OUTPUT)
    totals = {key: 0 for key in KEYS}
    seen = {key: False for key in KEYS}
    complete = {key: True for key in ('input_tokens', 'output_tokens', 'cost_micros')}
    recognized = 0
    marker_values = {key: None for key in KEYS}
    seen_events = {}

    def integer(value, key):
        return nonnegative(value, key)

    def put_marker(key, value):
        value = integer(value, key)
        if marker_values[key] is not None and marker_values[key] != value:
            raise ValueError('conflicting usage values: ' + key)
        marker_values[key] = value

    def first(usage, names):
        present = [usage[name] for name in names if name in usage and usage[name] is not None]
        if len(present) > 1 and present[0] != present[1]:
            raise ValueError('conflicting usage aliases')
        return present[0] if present else None

    def add_event(source, usage, requests):
        nonlocal recognized
        recognized += 1
        if not isinstance(usage, dict):
            raise ValueError('provider usage is not an object')
        input_names = ('input_tokens', 'prompt_tokens') if source in ('generic', 'codex', 'claude') else ('input',)
        output_names = ('output_tokens', 'completion_tokens') if source in ('generic', 'codex', 'claude') else ('output',)
        input_value = first(usage, input_names)
        output_value = first(usage, output_names)
        if input_value is None:
            complete['input_tokens'] = False
        else:
            totals['input_tokens'] += integer(input_value, 'input_tokens')
            seen['input_tokens'] = True
        if output_value is None:
            complete['output_tokens'] = False
        else:
            totals['output_tokens'] += integer(output_value, 'output_tokens')
            seen['output_tokens'] = True

        cost_value = None
        cost_is_micros = False
        if source == 'pi':
            cost = usage.get('cost')
            if isinstance(cost, dict):
                cost_value = cost.get('total')
        elif source == 'opencode':
            cost_value = usage.get('cost_dollars')
        elif source == 'claude':
            cost_value = usage.get('cost_dollars')
            if cost_value is None:
                cost_value = usage.get('cost_micros')
                if cost_value is not None:
                    cost_value = integer(cost_value, 'cost_micros')
                    cost_is_micros = True
        else:
            cost_value = usage.get('cost_micros')
            cost_is_micros = cost_value is not None
        if cost_value is None:
            complete['cost_micros'] = False
        else:
            cost_value = (integer(cost_value, 'cost_micros') if
                          cost_is_micros or source in ('generic', 'codex') and 'cost_micros' in usage else
                          cost_micros(cost_value))
            totals['cost_micros'] += cost_value
            seen['cost_micros'] = True

        request_value = requests
        if request_value is None:
            request_value = 1
        totals['request_count'] += integer(request_value, 'request_count')
        seen['request_count'] = True

    for line in raw.decode('utf-8', 'replace').splitlines():
        for key, marker in MARKERS.items():
            prefix = marker + ':'
            if line.startswith(prefix):
                text = line[len(prefix):].strip()
                if not re.fullmatch(r'[0-9]+', text):
                    raise ValueError('invalid usage value: ' + key)
                put_marker(key, int(text))
                break
        try:
            record = json.loads(line)
        except (ValueError, UnicodeError):
            continue
        except RecursionError as error:
            raise ValueError('provider usage exceeds JSON nesting limit') from error
        if not isinstance(record, dict):
            continue
        event = provider_usage_event(record)
        if event is None:
            continue
        source, usage, requests = event
        if source in ('pi', 'opencode'):
            pi_message = record.get('message') if source == 'pi' else None
            oc_part = ((record.get('properties') or {}).get('part')
                       if source == 'opencode' and isinstance(record.get('properties'), dict)
                       else None)
            if not isinstance(pi_message, dict):
                pi_message = {}
            if not isinstance(oc_part, dict):
                oc_part = {}
            identity = (source,
                        record.get('sessionID') or record.get('session_id')
                        or pi_message.get('sessionID') or oc_part.get('sessionID'),
                        pi_message.get('id') if source == 'pi' else oc_part.get('id'))
            if identity[2] is not None:
                if any(isinstance(value, (dict, list)) for value in identity[1:]):
                    raise ValueError('invalid provider event identity')
                if identity in seen_events:
                    previous = seen_events[identity]
                    if previous != (usage, requests):
                        raise ValueError('conflicting provider usage event')
                    continue
                seen_events[identity] = (usage, requests)
        add_event(source, usage, requests)

    result = {}
    for key in ('input_tokens', 'output_tokens', 'cost_micros'):
        marker_value = marker_values[key]
        if marker_value is not None:
            # CK_USAGE markers are an explicit adapter-supplied total, not a
            # per-response delta. They take precedence over streamed details.
            result[key] = marker_value
        elif recognized and complete[key] and seen[key]:
            result[key] = totals[key]
        else:
            result[key] = None
    if marker_values['request_count'] is not None:
        result['request_count'] = marker_values['request_count']
    elif seen['request_count']:
        result['request_count'] = totals['request_count']
    else:
        result['request_count'] = 1
    if result['request_count'] < 1:
        raise ValueError('request_count must be positive')
    return result


def finish(token_path, output, status, exit_code, owner_pid=None):
    token_path = Path(token_path)
    if not TOKEN.fullmatch(token_path.name):
        raise UsageError('invalid usage attempt path')
    # A successful first finish removes the pending file. A retry of the same
    # finish is still safe and returns the already durable row.
    if not token_path.exists():
        attempts = token_path.parent
        if attempts.name != 'usage-attempts' or attempts.parent.name != '.codingkeeper':
            raise UsageError('invalid usage attempt path')
        project = attempts.parent.parent
        _, ledger, lock, _, expected_attempts = state_paths(project)
        if expected_attempts.resolve() != attempts.resolve():
            raise UsageError('usage attempt path does not match project')
        with locked(lock):
            rows = load_rows(ledger)
            for row in rows:
                if row.get('token') == token_path.name:
                    return row
        raise UsageError('usage attempt does not exist')
    if token_path.is_symlink() or not token_path.is_file():
        raise UsageError('invalid usage attempt path')
    try:
        record = json.loads(read_regular(token_path, 64 * 1024))
    except (ValueError, UnicodeError) as error:
        raise UsageError('usage attempt is invalid') from error
    project, ledger, lock, _, attempts = state_paths(record.get('project'))
    if token_path.parent.resolve() != attempts.resolve() or record.get('token') != token_path.name:
        raise UsageError('usage attempt path does not match project')
    owner_pid, owner_started = owner_identity(owner_pid)
    if record.get('owner') != owner_pid or record.get('owner_birth') != owner_started:
        raise UsageError('usage attempt owner mismatch')
    if status not in ('success', 'failed', 'timeout', 'cancelled', 'interrupted'):
        raise UsageError('invalid usage status')
    try:
        code = int(exit_code)
    except (TypeError, ValueError) as error:
        raise UsageError('invalid usage exit code') from error
    usage_status = 'reported'
    try:
        usage = parse_usage(output)
    except ValueError as error:
        if isinstance(error, UsageError):
            raise
        # An invalid/conflicting usage payload is not evidence of zero usage.
        # Persist the request with unknown accounting and release its attempt
        # slot so a bad adapter response cannot deadlock subsequent work.
        usage = {key: None for key in KEYS}
        usage['request_count'] = 1
        usage_status = 'invalid'
    with locked(lock):
        rows = load_rows(ledger)
        existing = next((row for row in rows if row.get('token') == token_path.name), None)
        if existing is not None:
            token_path.unlink(missing_ok=True)
            return existing
        row = dict(record)
        row.update({'finished_at': time.time(), 'duration_ms': max(0, int((time.time() - record['started_at']) * 1000)),
                    'status': status, 'exit_code': code, 'input_tokens': usage['input_tokens'],
                    'output_tokens': usage['output_tokens'], 'cost_micros': usage['cost_micros'],
                    'request_count': usage['request_count'],
                    'cost_status': 'known' if usage['cost_micros'] is not None else 'unknown',
                    'usage_status': usage_status})
        rows.append(row)
        save_rows(ledger, rows)
        token_path.unlink(missing_ok=True)
        return row


def extract_native(tool, rollout, start, output, database=None, session=None):
    """Write only the native events after one TUI freshness watermark."""
    try:
        start = int(start)
    except (TypeError, ValueError):
        raise UsageError('invalid native usage watermark') from None
    if start < 0:
        raise UsageError('invalid native usage watermark')
    if tool == 'opencode':
        if not isinstance(database, str) or not database or not isinstance(session, str) or not session:
            raise UsageError('OpenCode usage extraction needs database and session')
        try:
            with closing(sqlite3.connect(Path(database).resolve().as_uri() + '?mode=ro', uri=True,
                                         timeout=1)) as conn:
                rows = conn.execute(
                    'SELECT data FROM session_message WHERE session_id=? AND seq>? ORDER BY seq',
                    (session, start)).fetchall()
            data = ''.join(str(row[0]) + '\n' for row in rows if isinstance(row[0], str))
        except sqlite3.Error as error:
            raise UsageError('cannot read OpenCode usage stream') from error
    else:
        if not isinstance(rollout, str) or not rollout:
            data = ''
        else:
            try:
                fd = os.open(rollout, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            except FileNotFoundError:
                data = ''
            except OSError as error:
                raise UsageError('cannot read native usage stream') from error
            else:
                try:
                    size = os.fstat(fd).st_size
                    if start > size:
                        data = ''
                    else:
                        os.lseek(fd, start, os.SEEK_SET)
                        raw = os.read(fd, MAX_OUTPUT + 1)
                        if len(raw) > MAX_OUTPUT:
                            raise UsageError('native usage stream is too large')
                        if start and start < size:
                            os.lseek(fd, start - 1, os.SEEK_SET)
                            previous = os.read(fd, 1)
                            if previous != b'\n':
                                boundary = raw.find(b'\n')
                                raw = raw[boundary + 1:] if boundary >= 0 else b''
                        data = raw.decode('utf-8', 'replace')
                finally:
                    os.close(fd)
    atomic_write(output, data)


def json_records(raw):
    # A partial final JSONL record is still in flight, not a completed receipt.
    records = []
    for line in raw.splitlines(keepends=True):
        if not line.endswith(b'\n'):
            break
        if not line.strip():
            continue
        value = json.loads(line)
        if isinstance(value, dict):
            records.append(value)
    return records


def codex_total(record):
    payload = record.get('payload')
    if record.get('type') != 'event_msg' or not isinstance(payload, dict) or payload.get('type') != 'token_count':
        return None
    info = payload.get('info')
    total = info.get('total_token_usage') if isinstance(info, dict) else None
    if not isinstance(total, dict):
        return None
    if any(type(total.get(key)) is not int or total[key] < 0
           for key in ('input_tokens', 'output_tokens')):
        raise ValueError('invalid cumulative Codex usage')
    return {key: total[key] for key in ('input_tokens', 'output_tokens')}


def snapshot_managed_native(project, tool, source, cursor, database, pane, owner, generation):
    """Validate a live exact identity before admitting a managed TUI feed."""
    if tool == 'pi':
        spec = importlib.util.spec_from_file_location('ck_usage_watcher', Path(__file__).with_name('ck-watcher.py'))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        project = os.path.realpath(project)
        home = Path(os.environ.get('PI_CODING_AGENT_DIR') or os.environ.get('PI_DIR') or Path.home() / '.pi/agent')
        sessions = home / 'sessions'
        directory = sessions / ('-' + project.replace('/', '-') + '-')
        if not directory.is_dir():
            directory = sessions / ('-' + project.rstrip('/').replace('/', '-') + '--')
        record = module.managed_file_record(tool, project, pane, owner, generation)
        if not record:
            raise UsageError('native identity does not match the live pane binding')
        selected = module.managed_file_rollout(tool, directory, project, pane, owner, generation)
        if source:
            if selected != source:
                raise UsageError('native source does not match the live pane binding')
            return snapshot_native(tool, source, cursor, database=database)
        if record.get('session_pending') is not True:
            return snapshot_native(tool, source, cursor, database=database)
        if int(cursor) != 0 or selected:
            raise UsageError('new Pi transcript changed before admission')
        return dict(tool=tool, source='', cursor=0, available=False, pending_creation=True,
                    session_id=record['session_id'], project=project, sessions_root=str(directory.resolve()))
    if tool != 'codex':
        raise UsageError('unsupported managed native admission tool')
    spec = importlib.util.spec_from_file_location('ck_usage_session', Path(__file__).with_name('ck-session.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    binding = module.Binding(project, tool, pane, owner, generation)
    record = binding.current()
    if not source or binding.source(for_feed=True) != source:
        raise UsageError('native source does not match the live pane binding')
    fresh = ({'session_id': record.get('thread_id'), 'project': binding.project}
             if record.get('new_thread') is True else None)
    return snapshot_native(tool, source, cursor, database=database, new_session=fresh)


def snapshot_native(tool, source, cursor, database=None, *, new_session=None):
    """Capture a byte/sequence watermark and file identity before key delivery."""
    if tool not in ('codex', 'claude', 'pi', 'opencode'):
        raise UsageError('invalid native usage tool')
    try:
        cursor = int(cursor)
    except (ValueError, TypeError):
        raise UsageError('invalid native usage cursor') from None
    if cursor < 0 or not isinstance(source, str) or len(source) > 4096:
        raise UsageError('invalid native usage source/cursor')
    result = {'tool': tool, 'source': source, 'cursor': cursor, 'available': False}
    target = database if tool == 'opencode' else source
    if not target:
        return result  # No exact transcript yet: account unknown, never guess.
    if tool == 'opencode':
        result['database'] = os.path.abspath(database)
    try:
        fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        if tool == 'codex' and new_session and cursor == 0:
            sid, project = new_session.get('session_id'), new_session.get('project')
            path = Path(source)
            home = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')
            if (not isinstance(sid, str) or str(uuid.UUID(sid)) != sid or
                    not isinstance(project, str) or not Path(project).is_absolute() or
                    not path.is_absolute() or not path.name.endswith('-' + sid + '.jsonl') or
                    not path.resolve().is_relative_to((home / 'sessions').resolve()) or path.is_symlink()):
                raise UsageError('invalid new Codex transcript identity')
            result.update(pending_creation=True, initial_baseline=True, session_id=sid,
                          project=os.path.realpath(project), sessions_root=str((home / 'sessions').resolve()),
                          baseline={'input_tokens': 0, 'output_tokens': 0})
        return result
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise UsageError('native usage source must be a regular file')
        if tool != 'opencode' and cursor > info.st_size:
            return result
        result.update(device=info.st_dev, inode=info.st_ino, available=True)
        if tool == 'codex':
            result['baseline'] = {'input_tokens': 0, 'output_tokens': 0} if cursor == 0 else None
            start = max(0, cursor - 4 * 1024 * 1024)
            os.lseek(fd, start, os.SEEK_SET)
            raw = os.read(fd, cursor - start)
            if start:
                boundary = raw.find(b'\n')
                raw = raw[boundary + 1:] if boundary >= 0 else b''
            records = json_records(raw)
            if (new_session and not start and records and
                    all(record.get('type') in ('session_meta', 'turn_context') for record in records)):
                # Metadata may materialize between selection and admission.
                result.update(initial_baseline=True, baseline={'input_tokens': 0, 'output_tokens': 0})
            for record in reversed(records):
                total = codex_total(record)
                if total is not None:
                    result['baseline'] = total
                    break
    finally:
        os.close(fd)
    return result


def native_records(native, source):
    if not isinstance(native, dict):
        return []
    pending = native.get('tool') in ('codex', 'pi') and native.get('pending_creation') is True
    if source != native.get('source') and not (pending and native.get('tool') == 'pi'):
        return []
    if not native.get('available') and not pending:
        return []
    tool, cursor = native.get('tool'), native.get('cursor')
    if type(cursor) is not int or cursor < 0:
        raise ValueError('invalid native usage cursor')
    target = native.get('database') if tool == 'opencode' else source
    try:
        if pending:
            path, directory = Path(source), Path(native['sessions_root'])
            # Unlike Path.resolve on older Python, strict realpath reports
            # symlink loops as OSError and absent transcripts as FileNotFoundError.
            if not path.is_absolute() or path.suffix != '.jsonl':
                return []
            resolved = Path(os.path.realpath(path, strict=True))
            if not resolved.is_relative_to(directory) or (tool == 'pi' and resolved.parent != directory):
                return []
        fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return []
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or
                (not pending and (info.st_dev, info.st_ino) != (native.get('device'), native.get('inode')))):
            return []
        if tool == 'opencode':
            with closing(sqlite3.connect(Path(target).resolve().as_uri() + '?mode=ro', uri=True, timeout=1)) as conn:
                rows = conn.execute(
                    'SELECT id,type,data FROM session_message WHERE session_id=? AND seq>? ORDER BY seq LIMIT 10001',
                    (source, cursor)).fetchall()
            if len(rows) > 10000 or sum(len(row[2]) for row in rows) > MAX_OUTPUT:
                raise ValueError('native usage stream exceeds bounds')
            return [{'id': ident, 'type': kind, 'data': json.loads(data)} for ident, kind, data in rows]
        if cursor > info.st_size:
            return []
        os.lseek(fd, cursor, os.SEEK_SET)
        raw = os.read(fd, MAX_OUTPUT + 1)
        if len(raw) > MAX_OUTPUT:
            raise ValueError('native usage stream exceeds bounds')
        if cursor:
            os.lseek(fd, cursor - 1, os.SEEK_SET)
            if os.read(fd, 1) != b'\n':
                boundary = raw.find(b'\n')
                raw = raw[boundary + 1:] if boundary >= 0 else b''
        records = json_records(raw)
        if pending:
            # No inode existed at admission: accept only the exact main-session
            # metadata from the file descriptor we just read, before its usage.
            first = records[0] if records else {}
            meta = (first if tool == 'pi' and first.get('type') == 'session' else
                    first.get('payload') if tool == 'codex' and first.get('type') == 'session_meta' else None)
            if not isinstance(meta, dict):
                return []
            cwd, origin = meta.get('cwd'), meta.get('source')
            if (cursor != 0 or meta.get('id') != native.get('session_id') or
                    not isinstance(cwd, str) or not Path(cwd).is_absolute() or
                    os.path.realpath(cwd) != native.get('project') or meta.get('parentThreadId') or
                    (isinstance(origin, dict) and 'subagent' in origin) or
                    (isinstance(origin, str) and origin.lower().startswith('subagent'))):
                return []
        return records
    finally:
        os.close(fd)


def normalized_native_usage(native, records):
    tool = native.get('tool')
    if tool == 'codex':
        responses = {}
        previous = baseline = native.get('baseline')
        steps = 0
        for record in records:
            if record.get('type') == 'token_usage_record':
                payload = record.get('payload')
                if isinstance(payload, dict):
                    ident, value = payload.get('response_id'), payload.get('usage')
                    if isinstance(ident, str) and isinstance(value, dict):
                        # Keep only accounting fields, never copy provider text.
                        value = {key: value.get(key) for key in ('input_tokens', 'output_tokens', 'cost_micros')}
                        if ident in responses and responses[ident] != value:
                            raise ValueError('conflicting native response usage')
                        responses[ident] = value
            total = codex_total(record)
            if total is not None:
                if previous is not None:
                    if any(total[key] < previous[key] for key in ('input_tokens', 'output_tokens')):
                        raise ValueError('cumulative native usage decreased')
                    if total != previous:
                        steps += 1
                previous = total
        if responses:
            return [{'usage': value} for value in responses.values()]
        if baseline is not None and previous is not None and steps:
            delta = {key: previous[key] - baseline[key] for key in ('input_tokens', 'output_tokens')}
            delta['request_count'] = steps
            return [{'usage': delta}]
        return []
    normalized, seen = [], {}
    for index, record in enumerate(records):
        if tool == 'claude':
            if record.get('type') != 'assistant' or record.get('isSidechain'):
                continue
            message = record.get('message')
            if not isinstance(message, dict):
                continue
            ident = message.get('id') or record.get('uuid') or str(index)
            usage = message.get('usage')
            usage = dict(usage) if isinstance(usage, dict) else {}
            value = {'type': 'result', 'usage': usage}
        elif tool == 'pi':
            message = record.get('message')
            if record.get('type') != 'message' or not isinstance(message, dict) or message.get('role') != 'assistant':
                continue
            ident = record.get('id') or message.get('id') or str(index)
            usage = message.get('usage')
            value = {'type': 'message_end', 'message': {'id': ident, 'role': 'assistant',
                     'usage': usage if isinstance(usage, dict) else {}}}
        elif tool == 'opencode':
            data = record.get('data')
            if record.get('type') != 'assistant' or not isinstance(data, dict):
                continue
            ident = record.get('id') or str(index)
            value = {'type': 'message.part.updated', 'properties': {'part': {
                'type': 'step-finish', 'id': ident, 'tokens': data.get('tokens'), 'cost': data.get('cost')}}}
        else:
            raise ValueError('invalid native usage tool')
        if ident in seen:
            if seen[ident] != value:
                raise ValueError('conflicting native response usage')
            continue
        seen[ident] = value
        normalized.append(value)
    return normalized


def finish_native(token_path, source, status, exit_code, owner_pid=None):
    token_path = Path(token_path)
    # Let the existing idempotency path return a durable previous result.
    if not token_path.exists():
        return finish(token_path, '', status, exit_code, owner_pid)
    record = json.loads(read_regular(token_path, 64 * 1024))
    project = token_path.parent.parent.parent.resolve()
    if record.get('project') != str(project) or record.get('token') != token_path.name:
        raise UsageError('native usage attempt does not match project')
    native = record.get('native')
    try:
        events = normalized_native_usage(native, native_records(native, source)) if isinstance(native, dict) else []
        data = ''.join(json.dumps(event) + '\n' for event in events)
    except (OSError, ValueError, TypeError, RecursionError, sqlite3.Error):
        # Corrupt or inaccessible native accounting cannot strand a reservation
        # or masquerade as a zero-cost response.
        data = 'CK_USAGE_INPUT_TOKENS: invalid\n'
    with tempfile.TemporaryDirectory(prefix='.usage-native-', dir=project / '.codingkeeper') as directory:
        output = Path(directory) / 'accounting.jsonl'
        atomic_write(output, data)
        return finish(token_path, output, status, exit_code, owner_pid)


def summary(project):
    _, ledger, lock, _, attempts = state_paths(project)
    with locked(lock):
        rows = load_rows(ledger)
        changed, live, recovered = recover_dead_attempts(rows, attempts)
        if changed:
            save_rows(ledger, rows)
            for path in recovered:
                path.unlink(missing_ok=True)
        active = len(live)
    value = totals(rows)
    value.update({'active': active, 'budget': budget(project)})
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    begin_parser = sub.add_parser('begin')
    begin_parser.add_argument('--project', default='.')
    begin_parser.add_argument('--phase', required=True)
    begin_parser.add_argument('--tool', required=True)
    begin_parser.add_argument('--leaf-id', required=True)
    begin_parser.add_argument('--task', default='')
    begin_parser.add_argument('--task-file')
    begin_parser.add_argument('--native-source')
    begin_parser.add_argument('--native-cursor', default='0')
    begin_parser.add_argument('--native-database')
    begin_parser.add_argument('--native-binding', nargs=3, metavar=('PANE', 'OWNER', 'GENERATION'))
    begin_parser.add_argument('--owner-pid', type=int,
                              help='live caller process that owns this attempt')
    finish_parser = sub.add_parser('finish')
    finish_parser.add_argument('attempt')
    finish_parser.add_argument('--output', required=True)
    finish_parser.add_argument('--status', required=True)
    finish_parser.add_argument('--exit-code', default='0')
    finish_parser.add_argument('--owner-pid', type=int,
                               help='live caller process that owns this attempt')
    native_parser = sub.add_parser('finish-native')
    native_parser.add_argument('attempt')
    native_parser.add_argument('--source', default='')
    native_parser.add_argument('--status', required=True)
    native_parser.add_argument('--exit-code', default='0')
    native_parser.add_argument('--owner-pid', type=int)
    extract_parser = sub.add_parser('extract')
    extract_parser.add_argument('--tool', required=True, choices=('codex', 'claude', 'pi', 'opencode'))
    extract_parser.add_argument('--rollout', default='')
    extract_parser.add_argument('--start', required=True)
    extract_parser.add_argument('--output', required=True)
    extract_parser.add_argument('--database')
    extract_parser.add_argument('--session')
    summary_parser = sub.add_parser('summary')
    summary_parser.add_argument('--project', default='.')
    args = parser.parse_args(argv)
    try:
        if args.command == 'begin':
            task = args.task
            if args.task_file:
                task = read_regular(args.task_file, 1024 * 1024).decode('utf-8')
            if args.native_binding:
                native = snapshot_managed_native(args.project, args.tool, args.native_source, args.native_cursor,
                                                 args.native_database, *args.native_binding)
            else:
                native = (snapshot_native(args.tool, args.native_source, args.native_cursor,
                                          database=args.native_database)
                          if args.native_source is not None else None)
            print(begin(args.project, args.phase, args.tool, args.leaf_id, task,
                        owner_pid=args.owner_pid, native=native))
        elif args.command == 'finish':
            print(json.dumps(finish(args.attempt, args.output, args.status, args.exit_code,
                                    owner_pid=args.owner_pid), sort_keys=True))
        elif args.command == 'finish-native':
            print(json.dumps(finish_native(args.attempt, args.source, args.status, args.exit_code,
                                           owner_pid=args.owner_pid), sort_keys=True))
        elif args.command == 'extract':
            extract_native(args.tool, args.rollout, args.start, args.output,
                           database=args.database, session=args.session)
            print(args.output)
        else:
            print(json.dumps(summary(args.project), sort_keys=True))
        return 0
    except (OSError, UsageError, ValueError, TypeError, json.JSONDecodeError) as error:
        print('ck-usage: ' + str(error), file=os.sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
