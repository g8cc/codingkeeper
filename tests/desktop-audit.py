#!/usr/bin/env python3
"""Compile and exercise desktop input handling without launching the GUI."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

repo = Path(__file__).resolve().parent.parent
source = (repo / 'desktop/CodingKeeperBar.swift').read_text().split('\nlet app = NSApplication.shared\n')[0]

# 桌面栏 registry() 的临时根过滤必须与 ck-common register_project 守卫同步扩展
# (2026-11-19 审查: shell 守卫扩到 /var/folders 后桌面栏漏跟 → 守卫拒收的残留
# 条目仍被桌面栏当炉子显示, 两口径漂移)
for _prefix in ('/tmp/', '/private/tmp/', '/var/tmp/', '/private/var/tmp/',
                '/var/folders/', '/private/var/folders/'):
    if f'"{_prefix}"' not in source:
        raise SystemExit(f'DESKTOP ALIGNMENT FAIL: 桌面栏 tmpPrefixes 缺 {_prefix} — 与 shell 守卫漂移')
    if f'{_prefix}*' not in (repo / 'ck-common.sh').read_text():
        raise SystemExit(f'DESKTOP ALIGNMENT FAIL: shell 守卫缺 {_prefix}* — 桌面栏已支持而 shell 缺失')
if '加任务到 queue.md 或 ck resume 复燃' in source:
    raise SystemExit('FAIL: paused projects must not be described as needing new tasks')
source += r'''
let delegate = AppDelegate()
func check(_ value: Bool, _ text: String) {
    if !value { fputs("FAIL: " + text + "\n", stderr); exit(1) }
}
switch CommandLine.arguments[1] {
case "counts":
    check(delegate.compactState(expanded: false, flashing: false, hovering: false, active: 3, pending: 0) == "counts", "running alone must keep the counter visible")
    check(delegate.compactState(expanded: false, flashing: false, hovering: false, active: 0, pending: 0) == "idle", "no tasks should collapse")
    check(delegate.compactState(expanded: false, flashing: false, hovering: false, active: 0, pending: 2) == "counts", "pending must stay visible")
    check(delegate.compactState(expanded: false, flashing: false, hovering: true, active: 0, pending: 0) == "counts", "hover must keep counts available")
    check(delegate.compactState(expanded: false, flashing: true, hovering: false, active: 2, pending: 1) == "flashStart", "start flash must retain its title")
    check(delegate.compactState(expanded: true, flashing: true, hovering: true, active: 2, pending: 1) == "expanded", "user expansion takes priority")
    delegate.lastCountsModel = [("codex", 5, 3), ("zcode", 2, 11), ("pi", 0, 2)]
    check(delegate.runningTotal == 7 && delegate.runningLabel == "燃烧中 7", "total includes active tasks across tools, excluding paused and waiting")
    delegate.lastCountsModel = [("codex", 0, 3)]
    check(delegate.runningLabel == "燃烧中 0", "a pause must never be shown as running")
case "duration":
    check(delegate.duration(1e100) == "—", "future timestamps must not overflow Int")
    check(delegate.duration(.infinity) == "—", "infinity must not overflow Int")
    check(delegate.duration(.nan) == "—", "NaN is invalid")
case "waiting_window", "waiting_quota", "backoff", "waiting_fuel", "waiting_interaction", "waiting_provider", "waiting_transport":
    let status = delegate.readStatus(CommandLine.arguments[2])
    check(status.waiting, "waiting phases must be recognized by the panel")
    check(!status.running, "waiting phases must never count as running, even with a fresh active heartbeat")
    let message = delegate.waitingDescription(status)
    let expected = ["waiting_window": "等待", "waiting_quota": "等待上游额度", "backoff": "重试等待", "waiting_fuel": "等待新任务", "waiting_interaction": "用户正在交互", "waiting_provider": "等待 provider 配置变更", "waiting_transport": "等待本地重连"][CommandLine.arguments[1]]!
    check(message.hasPrefix(expected), "waiting state must show its Chinese reason")
    if !["waiting_fuel", "waiting_interaction", "waiting_provider", "waiting_transport"].contains(CommandLine.arguments[1]) {
        check(message.contains(":"), "a valid next_run_at must show its local clock time")
    }
    if ["waiting_interaction", "waiting_provider", "waiting_transport"].contains(CommandLine.arguments[1]) {
        check(!message.contains(":"), "human interaction/provider changes cannot promise a fixed resume time")
    }
    check(delegate.waitingSummary([status]) == message, "the small banner must directly explain waiting")
    var running = AppDelegate.ProjStatus()
    running.running = true
    check(delegate.waitingSummary([status, running]).isEmpty, "mixed running tools must not claim global waiting")
case "park_transport", "park_recheck", "park_auto", "park_manual", "park_custom":
    let status = delegate.readStatus(CommandLine.arguments[2])
    let message = status.pauseDescription
    let expected = ["park_transport": "本地连接中断", "park_recheck": "回执", "park_auto": "自动挂起", "park_manual": "人工暂停", "park_custom": "ck status"][CommandLine.arguments[1]]!
    check(status.parked && !status.running && !status.waiting, "halt overrides prior phase")
    check(message.contains(expected) && !message.contains("queue.md") && !message.contains("private"), "pause guidance must use the actual cause and avoid raw text")
case "waiting_manual_halt", "waiting_stale":
    let status = delegate.readStatus(CommandLine.arguments[2])
    check(!status.waiting && !status.running, "a manual halt or stale heartbeat must override old waiting state")
    check(delegate.waitingDescription(status).isEmpty, "a dead or halted runner cannot promise an automatic next run")
    check(delegate.waitingSummary([status]).isEmpty, "small banner must not promise a halted or stale runner will resume")
case "waiting_invalid":
    let status = delegate.readStatus(CommandLine.arguments[2])
    check(!status.running && status.nextRunAt == 0, "invalid next_run_at must not revive a waiting task")
    check(delegate.waitingDescription(status) == "等待运行时段", "invalid next time must have a useful fallback")
case "working", "halted":
    let status = delegate.readStatus(CommandLine.arguments[2])
    check(status.running == (CommandLine.arguments[1] == "working"), "running still requires no project halt")
case "lock-hold":
    let lock = KeeperInstanceLock()
    guard try lock.acquire(CommandLine.arguments[2]) else { exit(42) }
    withExtendedLifetime(lock) {
        try! "ready".write(toFile: CommandLine.arguments[3], atomically: true, encoding: .utf8)
        Thread.sleep(forTimeInterval: 60)
    }
case "lock-check":
    let lock = KeeperInstanceLock()
    do {
        guard try lock.acquire(CommandLine.arguments[2]) else { exit(42) }
    } catch { exit(43) }
case "future":
    let status = delegate.readStatus(CommandLine.arguments[2])
    check(!status.running, "a far-future heartbeat cannot keep a dead task alive")
case "large":
    let status = delegate.readStatus(CommandLine.arguments[2])
    check(status.task.isEmpty, "oversize status files must be rejected before parsing")
case "fifo":
    let status = delegate.readStatus(CommandLine.arguments[2])
    check(status.task.isEmpty, "nonregular status files must not block the panel")
case "hit":
    let view = KeeperContentView(frame: NSRect(x: 0, y: 0, width: 200, height: 200))
    view.contentRect = view.bounds
    let child = NSView(frame: NSRect(x: 0, y: 80, width: 100, height: 100))
    view.addSubview(child)
    view.setExpandedAppearance(true)
    check(view.hitTest(NSPoint(x: 20, y: 100)) === child, "expanded panel must deliver scroll/click to children")
    check(view.acceptsFirstMouse(for: nil), "inactive compact banner must accept the first click")
    view.wantsLayer = true
    view.setExpandedAppearance(false)
    check(view.hitTest(NSPoint(x: 20, y: 100)) === view, "compact labels must route the first click to the banner")
    check(view.hitTest(NSPoint(x: 190, y: 20)) === view, "compact blank pixels must remain clickable")
    check(view.hitTest(NSPoint(x: 210, y: 20)) == nil, "outside the banner must pass through")
    let alpha = view.layer!.backgroundColor!.alpha
    check(alpha > 0 && alpha <= 0.01, "compact surface needs near-transparent pixels for WindowServer mouse delivery")
    check(view.backdrop.isHidden, "compact surface must not blur menu icons")
    view.setExpandedAppearance(true)
    check(!view.backdrop.isHidden, "expanded details keep their readable backdrop")
    check(view.hitTest(NSPoint(x: 20, y: 100)) === child, "expanding must restore child input")
    view.setExpandedAppearance(false)
    check(view.backdrop.isHidden, "collapsing must remove the blur again")
default: exit(2)
}
print("PASS " + CommandLine.arguments[1])
'''
with tempfile.TemporaryDirectory(prefix='ck-desktop-test-') as temp:
    # 工具链自检: swiftc 本身损坏 (SDK/编译器错配) 时整条 desktop 检查零信号,
    # 诚实跳过而不是把环境问题当代码红灯 (与 tests/swift-gate.sh 同一规则)
    probe = subprocess.run([str(repo / 'tests/swift-gate.sh'), '--probe-only'], text=True,
                           capture_output=True, timeout=300,
                           env={**os.environ, 'SWIFT_GATE_PROBE_TIMEOUT': '120'})
    if probe.returncode == 2:
        print((probe.stdout or 'SKIP: Swift 工具链损坏 — desktop 检查本次未覆盖').strip())
        raise SystemExit(0)
    if probe.returncode != 0:
        print('FAIL 工具链探针异常退出', probe.returncode, (probe.stdout + probe.stderr)[:250])
        raise SystemExit(1)
    root = Path(temp)
    swift = root / 'main.swift'
    swift.write_text(source)
    binary = root / 'desktop-audit'
    subprocess.run(['swiftc', '-module-cache-path', os.environ.get('SWIFT_MODULECACHE_PATH', str(root / 'modules')), str(swift), '-o', str(binary)], check=True)
    failures = 0
    for mode in ('counts', 'park_transport', 'park_recheck', 'park_auto', 'park_manual', 'park_custom', 'duration', 'future', 'large', 'fifo', 'hit', 'waiting_window', 'waiting_quota', 'backoff', 'waiting_fuel', 'waiting_interaction', 'waiting_provider', 'waiting_transport', 'waiting_invalid', 'working', 'halted', 'waiting_manual_halt', 'waiting_stale'):
        project = root / mode
        kd = project / '.codingkeeper'
        kd.mkdir(parents=True)
        status = kd / 'status.json'
        if mode in ('waiting_window', 'waiting_quota', 'backoff', 'waiting_fuel', 'waiting_interaction', 'waiting_provider', 'waiting_transport'):
            status.write_text(json.dumps({'phase': mode, 'active': True, 'ts': time.time(), 'next_run_at': time.time()+3600}))
        elif mode.startswith('park_'):
            status.write_text(json.dumps({'phase': 'waiting_fuel', 'active': True, 'ts': time.time()}))
            reasons = {'park_transport': 'transport lost; work preserved', 'park_recheck': 'worker recheck mismatch',
                       'park_auto': 'automatic runner park', 'park_manual': 'operator pause', 'park_custom': 'private'}
            (kd / 'loop.halt').write_text(reasons[mode] + '\n')
        elif mode in ('waiting_manual_halt', 'waiting_stale'):
            age = 180 if mode == 'waiting_stale' else 0
            status.write_text(json.dumps({'phase': 'waiting_window', 'active': True, 'ts': time.time()-age, 'next_run_at': time.time()+3600}))
            if mode == 'waiting_manual_halt':
                (kd / 'loop.halt').touch()
        elif mode == 'waiting_invalid':
            status.write_text(json.dumps({'phase': 'waiting_window', 'active': True, 'ts': time.time(), 'next_run_at': 1e100}))
        elif mode in ('working', 'halted'):
            status.write_text(json.dumps({'phase': 'working', 'active': True, 'ts': time.time()}))
            if mode == 'halted':
                (kd / 'loop.halt').touch()
        elif mode == 'future':
            status.write_text(json.dumps({'active': True, 'ts': 1e100, 'started_at': 1e100}))
        elif mode == 'large':
            status.write_text(json.dumps({'task': 'x' * (1024 * 1024), 'active': True}))
        elif mode == 'fifo':
            os.mkfifo(status)
        try:
            result = subprocess.run([str(binary), mode, str(project)], text=True, capture_output=True, timeout=5)
            if result.returncode:
                print('FAIL', mode, result.stderr[:250])
                failures += 1
            else:
                print(result.stdout.strip())
        except subprocess.TimeoutExpired:
            print('FAIL', mode, 'blocked on status input')
            failures += 1
    # Two real test processes contend for one temporary lock; no NSApplication
    # is created. A forced holder exit must release the lock without stale PIDs.
    lock_path = root / 'desktop.lock'
    ready = root / 'lock-ready'
    holder = subprocess.Popen([str(binary), 'lock-hold', str(lock_path), str(ready)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not ready.exists() and holder.poll() is None:
            time.sleep(.05)
        if not ready.exists():
            raise AssertionError('lock holder did not start')
        other = subprocess.run([str(binary), 'lock-check', str(lock_path)], capture_output=True, timeout=5)
        if other.returncode != 42:
            raise AssertionError('second panel instance acquired the same lock')
        holder.kill()
        holder.wait(timeout=5)
        recovered = subprocess.run([str(binary), 'lock-check', str(lock_path)], capture_output=True, timeout=5)
        if recovered.returncode != 0:
            raise AssertionError('lock was not released after holder death')
        victim = root / 'victim'
        victim.write_text('keep')
        link = root / 'lock-link'
        link.symlink_to(victim)
        refused = subprocess.run([str(binary), 'lock-check', str(link)], capture_output=True, timeout=5)
        if refused.returncode != 43 or victim.read_text() != 'keep':
            raise AssertionError('lock followed or modified a symbolic link')
        print('PASS single-instance contention, crash recovery and symlink rejection')
    except (AssertionError, subprocess.TimeoutExpired) as exc:
        print('FAIL single-instance', exc)
        failures += 1
    finally:
        if holder.poll() is None:
            holder.kill()
        holder.communicate(timeout=5)
    raise SystemExit(bool(failures))
