#!/usr/bin/env python3
"""Opt-in, visible, one-turn Codex reviewer in an attached worker's tmux window."""
import os
from pathlib import Path
import re
import runpy
import signal
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parent
session = runpy.run_path(str(ROOT / 'ck-session.py'))


def turn_result(records, thread, prompt, *, read_only):
    """Use only the completed turn for our single input. Never parse screen text."""
    turn = answer = None
    matched = readonly = False
    for row in records:
        payload = row.get('payload')
        if not isinstance(payload, dict):
            continue
        if row.get('type') == 'turn_context':
            if read_only:
                policy = payload.get('sandbox_policy') or {}
                if not turn or payload.get('turn_id') != turn or policy.get('type') != 'read-only':
                    raise ValueError('review context is not read-only')
                readonly = True
            continue
        if row.get('type') != 'event_msg':
            continue
        kind = payload.get('type')
        if kind in ('turn_aborted', 'task_aborted', 'error') or payload.get('error'):
            raise ValueError('native turn failed or was interrupted')
        if kind == 'task_started':
            if turn or not payload.get('turn_id'):
                raise ValueError('expected exactly one native turn')
            turn = payload['turn_id']
        elif kind == 'item_completed' and (payload.get('item') or {}).get('type') == 'UserMessage':
            parts = payload['item'].get('content') or []
            if (not turn or matched or payload.get('turn_id') != turn or payload.get('thread_id') != thread
                    or len(parts) != 1 or parts[0].get('type') != 'text'
                    or parts[0].get('text') not in ((prompt,) if read_only else (prompt, prompt.replace('\n', '')))):
                raise ValueError('native input does not match the reserved turn')
            matched = True
        elif kind == 'task_complete':
            if (not matched or answer is not None or payload.get('turn_id') != turn
                    or (read_only and not readonly) or not isinstance(payload.get('last_agent_message'), str)):
                raise ValueError('unverified native completion')
            answer = payload['last_agent_message']
    return answer


def tm(*args, data=None):
    result = subprocess.run(['tmux', *args], input=data, capture_output=True, text=True, timeout=6)
    if result.returncode:
        raise ValueError('interactive review tmux operation failed: ' + args[0])
    return result.stdout.rstrip('\n')


def display(pane, fmt):
    return tm('display-message', '-p', '-t', pane, fmt)


def attached(worker):
    if not re.fullmatch(r'%[0-9]+', worker):
        raise ValueError('interactive review requires an attached worker pane')
    details = display(worker, '#{pane_id}\t#{session_attached}\t#{pane_pid}\t#{@codexc_owner}\t#{@codexc_tool}\t#{@codexc_project}')
    fields = details.split('\t')
    if (len(fields) != 6 or fields[0] != worker or not fields[1].isdigit() or int(fields[1]) < 1
            or not fields[2].isdigit() or fields[2] != fields[3] or fields[4:] != ['codex', str(Path.cwd())]):
        raise ValueError('interactive review requires an attached Codex worker in this project')
    return details


def serve(generation, parent, started):
    # This pane is created by the tmux server, outside the runner process group.
    # Watch the exact invoking adapter even after SIGKILL, and reap only our TUI.
    pane = os.environ['TMUX_PANE']
    binding = session['Binding'](Path.cwd(), 'codex', pane, os.getpid(), generation)
    if not session['alive'](int(parent), started):
        return 1
    binding.prepare()
    attempt = binding.begin()
    command = ['codex', '--no-daemon', '--sandbox', 'read-only', '--ask-for-approval', 'never']
    transport = session['CodexTransport'](binding, attempt, command, dict(os.environ))
    child = None
    try:
        command = transport.start()
        child = subprocess.Popen(command)
        while child.poll() is None:
            if not session['alive'](int(parent), started):
                break
            transport.maintain()
            time.sleep(.5)
        return child.poll() or 0
    finally:
        try:
            if child is not None and child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=3)
        finally:
            transport.close()
            binding.release(transport.attempt)


def composer_empty(pane):
    screen = tm('capture-pane', '-p', '-t', pane).splitlines()
    x, y, visible = map(int, display(pane, '#{cursor_x} #{cursor_y} #{cursor_flag}').split())
    return (not session['disconnected_screen']('\n'.join(screen)) and visible == 1 and x == 2 and 0 <= y < len(screen) and
            screen[y].rstrip() in ('› Ask Codex to do anything', '» Ask Codex to do anything') and
            not any('to interrupt' in line for line in screen[-8:]))


def wait_for_input(owned, binding, source, pane, *, deadline=None):
    # Native startup can briefly redraw the footer and hide the cursor. Never
    # retry a paste or send to a changed thread, even during that redraw.
    for _ in range(120):
        owned()
        if binding.source(for_feed=True) != source or os.path.lexists(source):
            raise ValueError('review pane changed before input')
        if composer_empty(pane):
            return
        if deadline is not None and time.monotonic() >= deadline:
            raise ValueError('review input readiness timed out')
        time.sleep(.25)
    raise ValueError('review input is not empty or unavailable')


def run(prompt, directory, usage):
    prompt = prompt.rstrip('\n')
    worker = os.environ.get('TMUX_PANE', '')
    original = attached(worker)
    if not usage or not os.environ.get('TMUX') or any(ord(c) < 32 and c not in '\t\n' for c in prompt):
        raise ValueError('interactive review requires tmux, usage accounting and plain text')
    generation = uuid.uuid4().hex
    parent = os.getpid()
    args = ['split-window', '-d', '-P', '-F', '#{pane_id} #{pane_pid}', '-t', worker, '-c', str(Path.cwd())]
    for key in ('PATH', 'HOME', 'CODEX_HOME'):
        if key in os.environ:
            args += ['-e', key + '=' + os.environ[key]]
    pane, owner = tm(*args, sys.executable, str(Path(__file__).resolve()), 'serve', generation,
                     str(parent), session['birth'](parent)).split()
    binding = session['Binding'](Path.cwd(), 'codex', pane, owner, generation)
    def owned():
        if (display(pane, '#{pane_id} #{pane_pid} #{pane_dead}') != f'{pane} {owner} 0'
                or attached(worker) != original or (Path('.codingkeeper') / 'loop.halt').exists()):
            raise ValueError('interactive review ownership changed or paused')
    deadline = time.monotonic() + 90
    while True:
        owned()
        record = binding.current()
        if record.get('state') == 'bound':
            source = binding.source(for_feed=True)
            if source and record.get('new_thread') and not os.path.lexists(source) and composer_empty(pane):
                break
        if record.get('state') == 'invalid' or time.monotonic() > deadline:
            raise ValueError('interactive reviewer did not become ready')
        time.sleep(.5)
    source = binding.source(for_feed=True)
    if not source or not record.get('new_thread') or os.path.lexists(source):
        raise ValueError('review requires an unused new Codex thread')
    native = usage.snapshot_managed_native(Path.cwd(), 'codex', source, 0, None, pane, owner, generation)
    wait_for_input(owned, binding, source, pane, deadline=deadline)
    attempt = usage.begin(Path.cwd(), 'review', 'codex', directory.name, prompt, native=native)
    status, code = 'failed', 1
    try:
        # Private named buffer keeps prompt content out of process arguments.
        tm('load-buffer', '-b', generation, '-', data=prompt)
        try:
            wait_for_input(owned, binding, source, pane, deadline=deadline)
            tm('paste-buffer', '-p', '-d', '-b', generation, '-t', pane)
        finally:
            try:
                tm('delete-buffer', '-b', generation)
            except ValueError:
                pass
        time.sleep(.45)
        owned()
        if (os.path.lexists(source) or binding.source(for_feed=True) != source or
                session['disconnected_screen'](tm('capture-pane', '-p', '-t', pane))):
            raise ValueError('review pane changed before submission')
        tm('send-keys', '-t', pane, 'Enter')
        size = -1
        while True:
            owned()
            if binding.current(record['attempt']).get('source') != source:
                raise ValueError('interactive reviewer switched threads')
            if os.path.lexists(source):
                current = os.lstat(source).st_size
                if current != size:
                    size = current
                    rows = usage.native_records(native, source)
                    result = turn_result(rows, record['thread_id'], prompt, read_only=True)
                    if result is not None:
                        if binding.source() != source:
                            raise ValueError('interactive reviewer identity changed')
                        status, code = 'success', 0
                        return result
            time.sleep(1)
    finally:
        usage.finish_native(attempt, source, status, code)


def pinned_completion(source, cursor, expected, records, limit):
    """A reviewed transcript suffix may include later completed manual turns."""
    import hashlib
    import json
    with os.fdopen(os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        stream.seek(cursor)
        raw = stream.read(limit + 1)
    if (len(raw) > limit or not raw.endswith(b'\n') or hashlib.sha256(raw).hexdigest() != expected):
        raise ValueError('changed or incomplete transcript after reservation')
    end = offset = cursor
    turn = None
    first = None
    count = 0
    for line in raw.splitlines(keepends=True):
        offset += len(line)
        if not line.strip():
            continue
        item = json.loads(line)
        if count >= len(records) or item != records[count]:
            raise ValueError('transcript does not match reserved events')
        count += 1
        if item.get('type') != 'event_msg':
            continue
        payload = item['payload']
        kind = payload.get('type')
        if kind in ('turn_aborted', 'task_aborted', 'error') or payload.get('error'):
            raise ValueError('interrupted turn in pinned transcript')
        if kind == 'task_started':
            if turn or not payload.get('turn_id'):
                raise ValueError('overlapping turns in pinned transcript')
            turn = payload['turn_id']
        elif kind == 'task_complete':
            if not turn or payload.get('turn_id') != turn:
                raise ValueError('unmatched completion in pinned transcript')
            if first is None:
                first, end = count, offset
            turn = None
    if turn or first is None or count != len(records):
        raise ValueError('incomplete turn in pinned transcript')
    return records[:first], end


def discover(source, thread):
    """Run under the driver's project lock, before it can select another goal."""
    usage = runpy.run_path(str(ROOT / 'ck-usage.py'))
    state = Path('.codingkeeper')
    info = session['read'](state / 'active-leaf.json')
    if not info or (state / 'usage-attempts').is_symlink():
        raise ValueError('invalid recovery metadata')
    # Reconcile a dead driver's reservation exactly once under the ledger lock.
    # A live owner (including an old reviewer) keeps admission closed.
    if usage['summary'](Path.cwd())['active']:
        return 'wait'
    rows = [row for row in usage['load_rows'](state / 'usage.jsonl') if row.get('phase') in ('worker', 'repair')]
    if not rows or rows[-1].get('leaf_id') != info['id']:
        return 'none'
    row = rows[-1]
    if row.get('tool') != 'codex' or not row.get('native'):
        return 'none'
    token = row['token']
    if not re.fullmatch('[a-f0-9]{32}', token):
        raise ValueError('invalid reservation token')
    return recheck(token, source, thread, discover_only=True)


def recheck(token, source, thread, *, discover_only=False):
    """One explicit worker reservation, one completed turn, same active candidate."""
    import base64
    import hashlib
    leaf = runpy.run_path(str(ROOT / 'ck-leaf.py'))
    usage = runpy.run_path(str(ROOT / 'ck-usage.py'))
    state = Path('.codingkeeper')
    project = str(Path.cwd())
    info = leaf['read_json'](state / 'active-leaf.json')
    ident = info['id']
    token, explicit, transcript_digest = token.partition('@')
    directory = state / 'evidence' / ident
    if (not re.fullmatch('[a-f0-9]{32}', ident) or not re.fullmatch('[a-f0-9]{32}', token)
            or info['project'] != project or directory.resolve() != Path.cwd() / directory
            or leaf['read_json'](directory / 'leaf.json') != info
            or any(os.path.lexists(p) for p in (state / 'loop.halt', state / 'acceptance.pending.json',
                                               directory / 'accepted.json', directory / 'noop.json'))):
        raise ValueError('recheck requires an outstanding leaf in this project')
    rows = [row for row in usage['load_rows'](state / 'usage.jsonl') if row.get('phase') in ('worker', 'repair')]
    if not rows:
        raise ValueError('no worker reservation')
    row = rows[-1]
    if (row['token'] != token or row['project'] != project
            or row['tool'] != 'codex' or row['leaf_id'] != ident or row['status'] not in ('success', 'timeout', 'interrupted')
            or row['native']['source'] != source or row['native']['tool'] != 'codex'):
        raise ValueError('recheck does not match the latest worker reservation')
    encoded = info['task_b64']
    if encoded:
        task = base64.b64decode(encoded, validate=True).decode()
        queue = leaf['queue_entries'](leaf['read_queue'](state / 'queue.md'))
        if not queue or queue[0][1] != task:
            raise ValueError('ready task changed before recheck')
        prompt = ('[codexc-loop] 队列任务: ' + task + ' —— 完成后若有代码改动请 git commit, '
                  '最后一条消息以 TASK_RESULT: DONE 结尾 (受阻则 TASK_RESULT: BLOCKED: 原因)')
    else:
        goal = usage['read_regular'](directory / 'goal.txt', 1024 * 1024)
        if not goal or hashlib.sha256(goal).hexdigest() != info['fuel']['goal_sha256']:
            raise ValueError('fuel goal changed before recheck')
        leaf['settle_fuel'](info['fuel'], verify_only=True, allow_completed=False)
        prompt = goal.decode()
    if (directory / 'session-rollover.json').is_file():
        prompt = ('[CodingKeeper 会话续接] 沿用当前工单和已有改动。先核对 git status、当前实现与 '
                  + str(directory) + '/baseline.json，不重复已完成操作，不撤销用户修改。' + prompt)
    before = os.lstat(source)
    records = usage['native_records'](row['native'], source)
    end = before.st_size
    if discover_only and not records and row['status'] == 'interrupted':
        return 'wait'
    if explicit:
        records, end = pinned_completion(source, row['native']['cursor'], transcript_digest, records, usage['MAX_OUTPUT'])
    if row['phase'] == 'repair':
        # Repair text comes from the failed gate/review. Never regenerate it
        # from a newer log. Verify the exact reserved hash and native turn.
        messages = [event['payload']['item'] for event in records
                    if event.get('type') == 'event_msg' and event['payload'].get('type') == 'item_completed'
                    and (event['payload'].get('item') or {}).get('type') == 'UserMessage']
        parts = messages[0].get('content') if len(messages) == 1 else None
        prompt = parts[0].get('text', '') if parts and len(parts) == 1 else ''
        if not re.fullmatch(r'\[codexc-loop\] (?:gate 未通过\(第 [0-9]+ 次\)|独立审查发现 [0-9]+ 个 bug): .*'
                            r' —— 请核对本工单 evidence 中的完整日志，修复后单列一行 证据: 写出复验结果，末行以 TASK_RESULT: DONE 结尾',
                            prompt, re.S):
            raise ValueError('expected a single gate or review repair')
    if hashlib.sha256(prompt.encode()).hexdigest() != row['task_sha256']:
        raise ValueError('worker goal does not match reservation')
    answer = turn_result(records, thread, prompt, read_only=False)
    after = os.lstat(source)
    if (discover_only and answer is None and row['status'] == 'interrupted' and
            not any(event.get('payload', {}).get('type') == 'task_complete' for event in records)):
        return 'wait'
    candidate = leaf['fingerprint'](leaf['manifest'](directory, 'candidate'))
    if (not answer or not answer.strip().endswith('TASK_RESULT: DONE')
            or (before.st_dev, before.st_ino, before.st_size, before.st_ctime_ns) !=
               (after.st_dev, after.st_ino, after.st_size, after.st_ctime_ns)
            or leaf['fingerprint'](leaf['snapshot'](directory)) != candidate):
        raise ValueError('recheck needs matching completion and candidate')
    if discover_only:
        return token
    # Pin the actual reserved events and source, including same-size edits.
    pin = leaf['digest'](leaf['encode']([after.st_dev, after.st_ino, after.st_ctime_ns,
                                        records, candidate, leaf['fingerprint'](leaf['manifest'](directory, 'baseline'))]))
    # Preserve the six-field record already pinned by running controllers.
    print(ident, row['native']['cursor'], after.st_size, encoded or '-', info.get('fuel', {}).get('id', '-'),
          pin, *([end] if explicit else []))


if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == 'discover':
        try:
            print(discover(*sys.argv[2:]))
        except (ValueError, KeyError, OSError, TypeError, RecursionError) as error:
            sys.exit('worker discovery failed: ' + str(error))
        sys.exit(0)
    if len(sys.argv) == 5 and sys.argv[1] == 'recheck':
        try:
            recheck(*sys.argv[2:])
        except (ValueError, KeyError, OSError, TypeError, RecursionError) as error:
            sys.exit('worker recheck failed: ' + str(error))
        sys.exit(0)
    if len(sys.argv) != 5 or sys.argv[1] != 'serve':
        sys.exit(2)
    def stop(signum, _frame):
        raise SystemExit(128 + signum)
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(sig, stop)
    sys.exit(serve(*sys.argv[2:]))
