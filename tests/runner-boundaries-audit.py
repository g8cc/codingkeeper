#!/usr/bin/env python3
"""Runner cancellation boundaries with private projects and offline workers."""
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest


ROOT = Path(os.environ.get('CK_AUDIT_SOURCE', Path(__file__).resolve().parents[1]))

TUI = r'''
notify() { :; }
register_project() { :; }
sleep() { :; }
tmux() { return 0; }
pane_idle() { return 0; }
gate_run() { : > "$1"; return 0; }
find_rollout() { printf '%s' "$PWD/.codingkeeper/rollout.jsonl"; }
iterations=0
pane_alive() {
    iterations=$((iterations + 1))
    [ "$iterations" -lt 15 ]
}
feed_msg() {
    printf '%s\n' "$2" >> .codingkeeper/feeds
    printf '%s\n' '{"payload":{"type":"task_complete","last_agent_message":"TASK_RESULT: DONE"}}' >> .codingkeeper/rollout.jsonl
}
review_run() {
    printf 'review\n' >> .codingkeeper/reviews
    printf 'BUGS: 0\n' > "$2"
    printf 0
}
'''

HEADLESS = r'''
notify() { :; }
register_project() { :; }
banner_set() { :; }
headless_wait_status() { printf '%s\n' "$2" >> .codingkeeper/wait-phases; }
fixture_step() {
    local count
    printf '%s\n' "$1" >> ".codingkeeper/$1"
    count=$(wc -l < ".codingkeeper/$1")
    [ "$count" -le 12 ] || exit 88
    FIXTURE_RESULT="$(printf '%s\n' "$2" | sed -n "${count// /}p")"
    FIXTURE_RESULT="${FIXTURE_RESULT:-$3}"
}
fixture_pause() {
    touch .codingkeeper/pause-pending
    if [ "${PAUSE_POLICY:-window}" = manual ]; then
        printf 'operator pause\n' > .codingkeeper/loop.halt
    fi
}
ck_window_check() {
    CK_WINDOW_NEXT_OPEN=0
    if [ -e .codingkeeper/pause-pending ]; then
        CK_WINDOW_REASON=outside_window
        [ "${PAUSE_POLICY:-window}" != invalid ] || CK_WINDOW_REASON=invalid_timezone
        return 125
    fi
    return 0
}
ck_interaction_check() {
    [ "${PAUSE_POLICY:-window}" != interaction ] || [ ! -e .codingkeeper/pause-pending ]
}
sleep() {
    if [ -e .codingkeeper/pause-pending ]; then
        rm .codingkeeper/pause-pending
        printf 'resumed\n' >> .codingkeeper/resumes
        if [ "${MUTATE_ON_PAUSE:-0}" = 1 ]; then printf 'changed while paused\n' > product.txt; fi
    elif [ -e .codingkeeper/journal ]; then
        exit 0
    fi
}
headless_turn() {
    printf '%s\n' "$1" >> .codingkeeper/prompts
    fixture_step workers "$WORKER_RESULTS" "${WORKER_DEFAULT:-done}"
    : > "$2"
    case "$FIXTURE_RESULT" in
        done) printf 'TASK_RESULT: DONE\n' > "$2" ;;
        125) fixture_pause; return 125 ;;
        *) return "$FIXTURE_RESULT" ;;
    esac
}
gate_run() {
    fixture_step gates "$GATE_RESULTS" 0
    printf 'gate result %s\n' "$FIXTURE_RESULT" > "$1"
    [ "$FIXTURE_RESULT" != 125 ] || fixture_pause
    return "$FIXTURE_RESULT"
}
review_run() {
    fixture_step reviews "$REVIEW_RESULTS" 0
    : > "$2"
    if [ "$FIXTURE_RESULT" = 125 ]; then fixture_pause; return 125; fi
    printf 'BUGS: %s\n' "$FIXTURE_RESULT" > "$2"
    printf '%s' "$FIXTURE_RESULT"
}
'''


class RunnerBoundariesAudit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='ck-runner-boundaries-', dir='/private/tmp')
        self.addCleanup(self.tmp.cleanup)
        self.world = Path(self.tmp.name)
        self.state = self.world / '.codingkeeper'
        self.state.mkdir()
        (self.world / 'home').mkdir()
        self.env = dict(PATH=os.environ['PATH'], HOME=str(self.world / 'home'),
                        CODEX_HOME=str(self.world / 'home/.codex'), TMPDIR=str(self.world),
                        CODEXC_ACTIVE_WINDOW='', CODEXC_LOOP_NOTIFY='0', CODEXC_NOTIFY='0',
                        CODEXC_LOOP_IDLE='0', CODEXC_AUTO_RESUME='0', CODEXC_BANNER='0',
                        CODEXC_REQUIRE_GATE='1', CODEXC_REVIEW_PASS='2',
                        CODEXC_REVIEW_ROUNDS='2', CODEXC_REVIEW_PARSE_RETRIES='0',
                        CODEXC_TURN_TIMEOUT='3600', CODEXC_LOOP_STALL='300',
                        CODEXC_HEADLESS_CMD='true', CODEXC_REVIEW_PARALLEL='0',
                        GIT_CONFIG_NOSYSTEM='1')
        subprocess.run(['git', 'init', '-q', str(self.world)], check=True,
                       env=self.env, capture_output=True, timeout=10)
        (self.world / '.gitignore').write_text('.codingkeeper/\nhome/\n')
        (self.world / 'product.txt').write_text('original candidate\n')
        (self.state / 'queue.md').write_text('## ready\n- [ ] task\n')
        (self.state / 'gate.sh').write_text('#!/bin/bash\nexit 0\n')
        (self.state / 'rollout.jsonl').write_text('')

    def test_tui_idle_work_must_have_actual_evidence(self):
        (self.state / 'queue.md').write_text('## ready\n')
        for evidence in ('', '证据: <实际依据>'):
            with self.subTest(evidence=evidence):
                (self.state / 'loop.halt').unlink(missing_ok=True)
                self.shell(TUI + r'''
pane_alive() { iterations=$((iterations+1)); [ "$iterations" -le 6 ] && [ ! -f .codingkeeper/loop.halt ] && [ ! -f .codingkeeper/journal ]; }
feed_msg() {
    echo change >> product.txt
    printf '%s\n' "$EVENT" >> .codingkeeper/rollout.jsonl
}
run_driver fixture
''', CODEXC_LOOP_IDLE='1', CODEXC_USAGE_ENABLE='0', EVENT=json.dumps({'payload': {
                    'type': 'task_complete', 'last_agent_message': evidence + '\nTASK_RESULT: DONE'}}))
                self.assertFalse((self.state / 'journal').exists())
                self.assertIn('missing evidence', (self.state / 'loop.halt').read_text())
                self.assertIn('change', (self.world / 'product.txt').read_text())
                self.assertFalse((self.state / 'reviews').exists())

    def shell(self, body, script='codexc-loop', timeout=30, **environment):
        path = ROOT / script
        marker = '# ---- dispatch' if script == 'codexc-loop' else '\ncase "${1:-}" in'
        source = path.read_text().rsplit(marker, 1)[0]
        process = subprocess.Popen(['/bin/bash', '-c', source + '\n' + body, str(path)],
                                   cwd=self.world, env=self.env | environment, text=True,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   start_new_session=True)
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=5)
        self.assertEqual(process.returncode, 0, stdout + stderr)
        return stdout

    def trace(self, name):
        path = self.state / name
        return path.read_text().splitlines() if path.exists() else []

    def assert_accepted(self):
        self.assertIn('- [x] task', (self.state / 'queue.md').read_text())
        self.assertFalse((self.state / 'loop.halt').exists())
        receipts = list((self.state / 'evidence').glob('*/accepted.json'))
        self.assertEqual(len(receipts), 1)
        for name in ('baseline.json', 'candidate.json'):
            manifest = json.loads((receipts[0].parent / name).read_text())
            self.assertIs(manifest['git'], True)
            self.assertIn('product.txt', manifest['files'])
            if name == 'candidate.json':
                self.assertEqual(manifest['files']['product.txt']['sha256'],
                                 hashlib.sha256((self.world / 'product.txt').read_bytes()).hexdigest())

    def headless(self, workers='done', gates='0', reviews='0', body='', **environment):
        self.shell(HEADLESS + body + '\nrun_runner\n', script='codexc-headless',
                   WORKER_RESULTS=workers, GATE_RESULTS=gates, REVIEW_RESULTS=reviews,
                   **environment)

    def assert_parked(self, reason):
        self.assertTrue((self.state / 'loop.halt').exists(), 'runner accepted or exited without parking')
        self.assertIn(reason, (self.state / 'loop.halt').read_text())
        self.assertIn('- [ ] task', (self.state / 'queue.md').read_text())
        self.assertFalse((self.state / 'journal').exists())

    def assert_main_worker_once(self):
        self.assertEqual(sum('队列任务:' in prompt for prompt in self.trace('prompts')), 1)

    def test_headless_gate_and_repair_resume_restore_running_status(self):
        self.shell(r'''
task=fixture
CK_TURN_TS=123
leaf_gate_run() {
    if [ ! -e .codingkeeper/interrupted ]; then touch .codingkeeper/interrupted; return 125; fi
    status_touch
    cp .codingkeeper/status.json .codingkeeper/gate-status.json
    return 0
}
headless_wait_ready() { headless_wait_status waiting waiting_window 999; }
leaf_verify() { return 0; }
headless_gate_run .codingkeeper/gate-result
rm .codingkeeper/interrupted
headless_turn() {
    if [ ! -e .codingkeeper/interrupted ]; then touch .codingkeeper/interrupted; return 125; fi
    status_touch
    cp .codingkeeper/status.json .codingkeeper/repair-status.json
    printf 'TASK_RESULT: DONE\n' > "$2"
}
headless_repair_turn repair .codingkeeper/repair-result gate
''', script='codexc-headless')
        for stage in ('gate', 'repair'):
            with self.subTest(stage=stage):
                status = json.loads((self.state / (stage + '-status.json')).read_text())
                self.assertTrue(status['active'], status)
                self.assertEqual(status['started_at'], 123)
                self.assertEqual(status['next_run_at'], 0)
                self.assertNotIn('waiting', status['phase'])

    def test_headless_post_review_gate_retries_worker_with_turn_budget(self):
        self.headless(workers='done\ndone\n42\ndone', gates='0\n1\n0', reviews='1\n0',
                      CODEXC_GATE_RETRIES='1', CODEXC_TURN_RETRIES='3', CODEXC_REVIEW_PASS='1')
        self.assert_accepted()
        self.assert_main_worker_once()
        self.assertEqual(len(self.trace('workers')), 4)
        self.assertEqual(len(self.trace('gates')), 3)

    def test_headless_post_review_gate_enforces_smaller_turn_budget(self):
        self.headless(workers='done\ndone\n42', gates='0\n1', reviews='1', WORKER_DEFAULT='42',
                      CODEXC_GATE_RETRIES='3', CODEXC_TURN_RETRIES='1', CODEXC_REVIEW_PASS='1')
        self.assert_parked('gate fix turn failed')
        self.assertEqual(len(self.trace('workers')), 3)
        self.assertEqual(len(self.trace('gates')), 2)

    def test_headless_initial_gate_pause_keeps_task_and_worker(self):
        self.headless(gates='125\n0')
        self.assert_accepted()
        self.assert_main_worker_once()
        self.assertEqual(len(self.trace('gates')), 2)
        self.assertEqual(self.trace('resumes'), ['resumed'])

    def test_headless_repaired_gate_pause_keeps_repair_budget(self):
        self.headless(gates='1\n125\n0', CODEXC_GATE_RETRIES='1')
        self.assert_accepted()
        self.assert_main_worker_once()
        self.assertEqual(len(self.trace('workers')), 2)
        self.assertEqual(len(self.trace('gates')), 3)

    def test_headless_review_fix_gate_pause_keeps_review_budget(self):
        self.headless(gates='0\n125\n0', reviews='1\n0', CODEXC_REVIEW_PASS='1',
                      CODEXC_REVIEW_ROUNDS='1')
        self.assert_parked('review rounds exhausted')
        self.assert_main_worker_once()
        self.assertEqual(len(self.trace('workers')), 2)
        self.assertEqual(len(self.trace('reviews')), 1)

    def test_headless_post_review_gate_pause_cannot_reset_review_budget(self):
        self.headless(gates='0\n1\n125\n0', reviews='1\n0', CODEXC_REVIEW_PASS='1',
                      CODEXC_GATE_RETRIES='1', CODEXC_REVIEW_ROUNDS='1')
        self.assert_parked('review rounds exhausted')
        self.assert_main_worker_once()
        self.assertEqual(len(self.trace('workers')), 3)
        self.assertEqual(len(self.trace('gates')), 4)
        self.assertEqual(len(self.trace('reviews')), 1)

    def test_headless_cancelled_review_preserves_zero_streak_and_budget(self):
        self.headless(reviews='0\n125\n0', PAUSE_POLICY='interaction')
        self.assert_accepted()
        self.assert_main_worker_once()
        self.assertEqual(len(self.trace('gates')), 1)
        self.assertEqual(len(self.trace('reviews')), 3)
        self.assertIn('waiting_interaction', self.trace('wait-phases'))

    def test_headless_cancelled_review_preserves_parse_budget(self):
        self.headless(reviews='parse-fail\n125\nparse-fail', CODEXC_REVIEW_PARSE_RETRIES='1',
                      CODEXC_REVIEW_ROUNDS='3')
        self.assert_parked('review output unparseable')
        self.assert_main_worker_once()
        self.assertEqual(len(self.trace('reviews')), 3)

    def test_headless_parallel_review_pause_does_not_consume_budget(self):
        self.headless(CODEXC_REVIEW_PARALLEL='1', body=r'''
review_batch() {
    printf '%s\n' "$3" >> .codingkeeper/batches
    if [ ! -e .codingkeeper/batch-cancelled ]; then
        touch .codingkeeper/batch-cancelled
        fixture_pause
        return 125
    fi
    return 0
}
''')
        self.assert_accepted()
        self.assert_main_worker_once()
        self.assertEqual(len(self.trace('gates')), 1)
        self.assertEqual(self.trace('batches'), ['2', '2'])

    def test_headless_gate_repair_pause_preserves_failed_turns(self):
        self.headless(workers='done\n42\n125\n42', gates='1',
                      CODEXC_GATE_RETRIES='1', CODEXC_TURN_RETRIES='2')
        self.assert_parked('gate fix turn failed')
        self.assert_main_worker_once()
        self.assertEqual(len(self.trace('workers')), 4)
        self.assertEqual(len(self.trace('gates')), 1)

    def test_headless_review_repair_pause_preserves_failed_turns(self):
        self.headless(workers='done\n42\n125\n42', reviews='1', CODEXC_TURN_RETRIES='2')
        self.assert_parked('review fix turn failed')
        self.assert_main_worker_once()
        self.assertEqual(len(self.trace('workers')), 4)
        self.assertEqual(len(self.trace('reviews')), 1)

    def test_headless_post_review_gate_repair_pause_preserves_failed_turns(self):
        self.headless(workers='done\ndone\n42\n125\n42', gates='0\n1', reviews='1',
                      CODEXC_GATE_RETRIES='3', CODEXC_TURN_RETRIES='2')
        self.assert_parked('gate fix turn failed')
        self.assert_main_worker_once()
        self.assertEqual(len(self.trace('workers')), 5)
        self.assertEqual(len(self.trace('reviews')), 1)
        self.assertEqual(len(self.trace('gates')), 2)

    def test_headless_manual_halt_during_gate_is_preserved(self):
        self.headless(gates='125', PAUSE_POLICY='manual')
        self.assert_parked('operator pause')
        self.assertEqual(len(self.trace('workers')), 1)
        self.assertEqual(self.trace('resumes'), [])

    def test_headless_manual_halt_during_review_is_preserved(self):
        self.headless(reviews='125', PAUSE_POLICY='manual')
        self.assert_parked('operator pause')
        self.assertEqual(len(self.trace('workers')), 1)
        self.assertEqual(self.trace('resumes'), [])

    def test_headless_invalid_policy_during_gate_stops(self):
        self.headless(gates='125', PAUSE_POLICY='invalid')
        self.assert_parked('invalid availability policy or quota state')
        self.assertEqual(len(self.trace('workers')), 1)

    def test_headless_review_pause_rejects_changed_candidate(self):
        self.headless(reviews='0\n125\n0', MUTATE_ON_PAUSE='1')
        self.assert_parked('review changed candidate')
        self.assert_main_worker_once()
        self.assertEqual(len(self.trace('gates')), 1)

    def reserve_completion(self, status='success', repair=''):
        self.shell(TUI + 'leaf_begin dGFzaw== && leaf_candidate')
        leaf = json.loads((self.state / 'active-leaf.json').read_text())
        source = self.state / 'rollout.jsonl'
        prompt = ('[codexc-loop] 队列任务: task —— 完成后若有代码改动请 git commit, '
                  '最后一条消息以 TASK_RESULT: DONE 结尾 (受阻则 TASK_RESULT: BLOCKED: 原因)')
        if repair:
            prompt = '[codexc-loop] ' + repair + ' —— 请核对本工单 evidence 中的完整日志，修复后单列一行 证据: 写出复验结果，末行以 TASK_RESULT: DONE 结尾'
        records = [dict(type='event_msg', payload=p) for p in (
            dict(type='task_started', turn_id='turn'),
            dict(type='item_completed', turn_id='turn', thread_id='thread', item=dict(
                type='UserMessage', content=[dict(type='text', text=prompt)])),
            dict(type='task_complete', turn_id='turn', last_agent_message='Report\nTASK_RESULT: DONE'))]
        source.write_text(''.join(json.dumps(event) + '\n' for event in records))
        row = dict(schema=1, project=str(self.world), token='b' * 32, task_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
                   phase='repair' if repair else 'worker', tool='codex', leaf_id=leaf['id'], status=status, native=dict(
                       tool='codex', cursor=0, available=True, source=str(source), device=source.stat().st_dev,
                       inode=source.stat().st_ino))
        (self.state / 'usage.jsonl').write_text(json.dumps(row) + '\n')
        return row['token']

    def recheck(self, token):
        self.shell(TUI + r"""
recheck_source() { printf '%s\tthread' "$PWD/.codingkeeper/rollout.jsonl"; }
gate_run() { echo gate >> .codingkeeper/gates; : > "$1"; }
run_driver audit
""", CODEXC_RECHECK_TURN=token)
        self.assertEqual(self.trace('feeds'), [])

    def auto_recheck(self, **env):
        self.shell(TUI + r"""
recheck_source() { printf '%s\tthread' "$PWD/.codingkeeper/rollout.jsonl"; }
codex_composer_ready() { [ "${DRAFT:-0}" = 0 ]; }
codex_transport_waiting() { return 1; }
gate_run() { echo gate >> .codingkeeper/gates; : > "$1"; }
pane_alive() {
    iterations=$((iterations + 1))
    [ "$iterations" -le 6 ] && [ ! -e .codingkeeper/loop.halt ] && [ ! -e .codingkeeper/journal ]
}
run_driver %7
""", CK_SESSION_BINDING_SCRIPT=str(ROOT / 'ck-session.py'), CK_PROVIDER_GENERATION='a'*32,
                   CODEXC_USAGE_ENABLE='0', **env)
        self.assertEqual(self.trace('feeds'), [])

    def test_auto_recheck_completed_repair_on_driver_restart(self):
        self.reserve_completion('interrupted', '独立审查发现 2 个 bug: fixes')
        self.auto_recheck()
        self.assert_accepted()
        self.assertEqual(self.trace('gates'), ['gate'])
        self.assertEqual(self.trace('reviews'), ['review', 'review'])

    def test_auto_recheck_declines_draft_then_waits(self):
        self.reserve_completion()
        self.auto_recheck(DRAFT='1')
        self.assertFalse(self.trace('gates'))
        self.assertFalse(self.trace('journal'))
        self.assertFalse(self.trace('loop.halt'))

    def test_auto_recheck_declines_later_conversation(self):
        self.later_conversation()
        self.auto_recheck()
        self.assert_parked('worker recheck mismatch')

    def test_auto_recheck_does_not_repin_modified_candidate(self):
        self.reserve_completion()
        (self.world / 'product.txt').write_text('unrelated local change')
        self.auto_recheck()
        self.assert_parked('worker recheck mismatch')
        self.assertFalse(self.trace('gates'))

    def test_auto_recheck_waits_for_unfinished_turn_without_feeding(self):
        self.reserve_completion('interrupted')
        source = self.state / 'rollout.jsonl'
        source.write_text(''.join(source.read_text().splitlines(keepends=True)[:-1]))
        self.auto_recheck()
        self.assertFalse(self.trace('gates'))
        self.assertFalse(self.trace('journal'))
        self.assertFalse(self.trace('loop.halt'))

    def test_auto_recheck_does_not_clear_manual_pause(self):
        self.reserve_completion()
        (self.state / 'loop.halt').write_text('operator pause')
        self.auto_recheck()
        self.assert_parked('operator pause')

    def test_recheck_result_remains_compatible_with_running_loops(self):
        token = self.reserve_completion(repair='独立审查发现 1 个 bug: fixes')
        result = subprocess.run([sys.executable, str(ROOT / 'ck-tui-review.py'), 'recheck', token,
                                 str(self.state / 'rollout.jsonl'), 'thread'], cwd=self.world,
                                env=self.env, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(result.stdout.split()), 6)
        self.assertRegex(result.stdout.split()[-1], r'^[a-f0-9]{64}$')

    def test_tui_recheck_repeats_gate_and_independent_reviews_without_a_worker(self):
        self.recheck(self.reserve_completion())
        self.assert_accepted()
        self.assertEqual(self.trace('gates'), ['gate'])
        self.assertEqual(self.trace('reviews'), ['review', 'review'])

    def test_tui_recheck_finished_review_repair_does_not_resend(self):
        self.recheck(self.reserve_completion('timeout', '独立审查发现 2 个 bug: fixes'))
        self.assert_accepted()
        self.assertEqual(self.trace('gates'), ['gate'])
        self.assertEqual(self.trace('reviews'), ['review', 'review'])

    def test_tui_recheck_finished_gate_repair_does_not_resend(self):
        self.recheck(self.reserve_completion(repair='gate 未通过(第 1 次): fixes'))
        self.assert_accepted()

    def later_conversation(self, complete=True):
        token = self.reserve_completion(repair='独立审查发现 2 个 bug: fixes')
        source = self.state / 'rollout.jsonl'
        events = [json.loads(line) for line in source.read_text().splitlines()]
        for event in events:
            event['payload']['turn_id'] = 'later'
        events[1]['payload']['item']['content'][0]['text'] = 'manual question'
        events[2]['payload']['last_agent_message'] = 'manual answer, not a worker receipt'
        with source.open('a') as stream:
            for event in events if complete else events[:-1]:
                stream.write(json.dumps(event) + '\n')
        return token + '@' + hashlib.sha256(source.read_bytes()).hexdigest()

    def test_recheck_later_conversation_pins_the_original_receipt(self):
        self.recheck(self.later_conversation())
        self.assert_accepted()
        reports = list((self.state / 'evidence').glob('*/worker-final-*.log'))
        self.assertTrue(reports)
        self.assertTrue(all('Report' in path.read_text() and 'manual' not in path.read_text() for path in reports))

    def test_recheck_later_conversation_requires_explicit_pin(self):
        self.recheck(self.later_conversation().split('@')[0])
        self.assert_parked('worker recheck mismatch')

    def test_recheck_later_conversation_rejects_live_turn(self):
        self.recheck(self.later_conversation(complete=False))
        self.assert_parked('worker recheck mismatch')

    def test_recheck_later_conversation_rejects_stale_pin(self):
        token = self.later_conversation()
        source = self.state / 'rollout.jsonl'
        source.write_text(source.read_text().replace('manual question', 'second question'))
        self.recheck(token)
        self.assert_parked('worker recheck mismatch')

    def test_tui_recheck_rejects_edited_repair_input(self):
        token = self.reserve_completion(repair='独立审查发现 2 个 bug: fixes')
        source = self.state / 'rollout.jsonl'
        source.write_text(source.read_text().replace('fixes', 'other'))
        self.recheck(token)
        self.assert_parked('worker recheck mismatch')
        self.assertFalse(self.trace('gates'))

    def test_tui_recheck_rejects_unrelated_repair_input(self):
        self.recheck(self.reserve_completion(repair='other request'))
        self.assert_parked('worker recheck mismatch')

    def test_tui_completed_recheck_releases_guard_for_next_queue_task(self):
        (self.state / 'queue.md').write_text('## ready\n- [ ] task\n- [ ] next task\n')
        token = self.reserve_completion()
        self.shell(TUI + r"""
recheck_source() { printf '%s\tthread' "$PWD/.codingkeeper/rollout.jsonl"; }
leaf_gate_run() {
    printf '%s\n' "${2:-normal}" >> .codingkeeper/gate-modes
    if [ "${2:-}" = recheck ]; then leaf_verify || return 126; else python3 "$CK_COMMON_DIR/ck-leaf.py" candidate "$CODEXC_LEAF_EVIDENCE_DIR" >/dev/null || return 126; fi
    : > "$1"; leaf_verify
}
run_driver audit
""", CODEXC_RECHECK_TURN=token)
        self.assertEqual(self.trace('gate-modes'), ['recheck', 'normal'])
        self.assertIn('- [x] task', (self.state / 'queue.md').read_text())
        self.assertIn('- [x] next task', (self.state / 'queue.md').read_text())
        self.assertFalse((self.state / 'loop.halt').exists())

    def test_tui_recheck_rejects_a_different_candidate_before_gate(self):
        token = self.reserve_completion()
        (self.world / 'product.txt').write_text('later user change')
        self.recheck(token)
        self.assertEqual(self.trace('gates'), [])
        self.assertEqual(self.trace('reviews'), [])
        self.assertTrue((self.state / 'loop.halt').exists())
        self.assertFalse((self.state / 'journal').exists())

    def test_tui_recheck_rejects_same_size_report_change_in_review(self):
        token = self.reserve_completion()
        self.shell(TUI + r"""
recheck_source() { printf '%s\tthread' "$PWD/.codingkeeper/rollout.jsonl"; }
review_run() {
    python3 -c 'import pathlib; f=pathlib.Path(".codingkeeper/rollout.jsonl"); f.write_bytes(f.read_bytes().replace(b"Report", b"Edited"))'
    printf 'BUGS: 0\n' > "$2"; printf 0
}
run_driver audit
""", CODEXC_RECHECK_TURN=token, CODEXC_REVIEW_PASS='1')
        self.assert_parked('worker recheck mismatch')
        self.assertEqual(self.trace('feeds'), [])

    def test_tui_recheck_keeps_the_original_candidate_on_gate_entry(self):
        token = self.reserve_completion('timeout')
        self.shell(TUI + r"""
recheck_source() { printf '%s\tthread' "$PWD/.codingkeeper/rollout.jsonl"; }
leaf_save_output() { if [ "$2" = worker-final ]; then echo late-edit > product.txt; fi; return 0; }
gate_run() { echo gate >> .codingkeeper/gates; : > "$1"; }
run_driver audit
""", CODEXC_RECHECK_TURN=token)
        self.assertEqual(self.trace('gates'), [])
        self.assertTrue((self.state / 'loop.halt').exists())
        candidate, = (self.state / 'evidence').glob('*/candidate.json')
        self.assertEqual(json.loads(candidate.read_text())['files']['product.txt']['sha256'],
                         hashlib.sha256(b'original candidate\n').hexdigest())

    def test_tui_repair_phase_visible_after_review_feedback(self):
        self.shell(TUI + r"""
review_run() { printf 'BUGS: 1\n' > "$2"; printf 1; }
pane_alive() {
    if [ -e .codingkeeper/feeds ] && [ "$(wc -l < .codingkeeper/feeds)" -ge 2 ]; then
        cp .codingkeeper/status.json .codingkeeper/repair-status; return 1
    fi
    iterations=$((iterations+1)); [ "$iterations" -lt 12 ]
}
run_driver audit
""")
        status = json.loads((self.state / 'repair-status').read_text())
        self.assertEqual(status['phase'], 'repair')
        self.assertTrue(status['active'])
        self.assertIn('修复', status['task'])

    def test_recover_review_killed_once_retries_only_review(self):
        self.shell(TUI + r"""
review_run() {
    printf 'review\n' >> .codingkeeper/reviews
    if [ ! -f .codingkeeper/killed ]; then
        touch .codingkeeper/killed
        printf '0'; return 137
    fi
    printf 'BUGS: 0\n' > "$2"; printf 0
}
run_driver audit
""")
        self.assert_accepted()
        self.assertEqual(len(self.trace('feeds')), 1)
        self.assertEqual(len(self.trace('reviews')), 3)

    def test_recover_review_repeated_kills_stop_before_acceptance(self):
        self.shell(TUI + r"""
review_run() { echo review >> .codingkeeper/reviews; printf '0'; return 137; }
run_driver audit
""")
        self.assert_parked('review process interrupted')
        self.assertEqual(len(self.trace('feeds')), 1)
        self.assertEqual(len(self.trace('reviews')), 3)

    def test_recover_review_changed_candidate_is_not_retried(self):
        self.shell(TUI + r"""
review_run() { echo review >> .codingkeeper/reviews; echo changed >> product.txt; return 137; }
run_driver audit
""")
        self.assert_parked('review changed candidate')
        self.assertEqual(len(self.trace('reviews')), 1)

    def test_recover_review_child_exit_is_typed_even_if_it_printed_zero(self):
        result = self.shell(r"""
notify() { :; }
review_run task .codingkeeper/log
""", CODEXC_REVIEW_CMD='echo BUGS: 0; exit 137')
        self.assertEqual(result.strip(), 'interrupted')

    def test_recover_late_completion_before_wall_timeout(self):
        self.shell(TUI + r"""
pane_alive() {
    iterations=$((iterations+1)); [ "$iterations" != 2 ] || feed_started=1
    [ "$iterations" -le 8 ] && [ ! -e .codingkeeper/journal ] && [ ! -e .codingkeeper/loop.halt ]
}
run_driver audit
""")
        self.assert_accepted()
        self.assertEqual(len(self.trace('feeds')), 1)

    def test_tui_review_refusal_parks_once_with_specific_reason(self):
        self.shell(TUI + r"""
review_run() { echo review >> .codingkeeper/reviews; printf 'interactive-required'; }
run_driver audit
""", CODEXC_REVIEW_PARSE_RETRIES='1')
        self.assertEqual(self.trace('reviews'), ['review'])
        self.assert_parked('review requires interactive client')

    def test_headless_parallel_refusal_is_not_a_parse_retry(self):
        self.headless(reviews='interactive-required\ninteractive-required', CODEXC_REVIEW_PARALLEL='1',
                      CODEXC_REVIEW_PARSE_RETRIES='1', CODEXC_REVIEW_ROUNDS='4')
        self.assertEqual(len(self.trace('reviews')), 2)
        self.assert_parked('review requires interactive client')

    def test_tui_review_project_opt_in_and_explicit_override(self):
        prefs = self.world / 'home/.codingkeeper/codex-tui-review.projects'
        prefs.parent.mkdir(parents=True, exist_ok=True)
        prefs.write_text(str(self.world) + '\n')
        (self.state / 'review-lane').write_text('zcode\n')
        self.shell(r"""
review_groups_prepare || exit 1
review_collect task .codingkeeper/output
printf '%s' "$REVIEW_RESULT" > .codingkeeper/choice
""", TMUX_PANE='', CODEXC_TOOL='codex', PATH=self.fake_codex())
        self.assertEqual(self.trace('calls'), [])
        self.assertEqual(self.trace('choice'), ['parse-fail'])
        self.assertIn('CODEXC_LEAF_EVIDENCE_DIR', (self.state / 'output').read_text())
        self.assertEqual(self.shell('review_run task .codingkeeper/output', CODEXC_TOOL='codex',
                         CODEXC_REVIEW_CMD="printf 'BUGS: 3'", PATH=self.fake_codex()), '3')
        self.assertEqual(self.shell('review_run task .codingkeeper/output', CODEXC_TOOL='claude',
                         PATH=self.fake_codex()), '0')
        prefs.write_text(str(self.world) + '-sibling\n')
        self.assertEqual(self.shell('review_run task .codingkeeper/output', CODEXC_TOOL='codex',
                         PATH=self.fake_codex()), '0')
        self.assertEqual(self.trace('calls'), ['exec', 'exec'])
        self.assertEqual(self.trace('review-lane'), ['zcode'])

    def fake_codex(self):
        executable = self.world / 'home/codex'
        executable.write_text(r"""#!/bin/bash
echo "$1" >> .codingkeeper/calls
if [ -n "${REFUSAL:-}" ]; then echo "$REFUSAL" >&2; exit 1; fi
while [ "$#" -gt 1 ]; do
    if [ "$1" = --output-last-message ]; then printf 'BUGS: 0\n' > "$2"; exit 0; fi
    shift
done
exit 3
""")
        executable.chmod(0o700)
        return str(executable.parent) + os.pathsep + self.env['PATH']

    def test_review_distinguishes_client_policy_from_other_403(self):
        for refusal, expected in [
                ('ERROR: unexpected status 403 Forbidden: 本站模型仅支持最新交互式官方编程客户端使用', 'interactive-required'),
                ('ERROR: unexpected status 403 Forbidden: permission denied', 'parse-fail'),
                ('ERROR: unexpected status 500: 仅支持最新交互式官方编程客户端使用', 'parse-fail')]:
            with self.subTest(refusal=refusal):
                self.assertEqual(self.shell('review_run task .codingkeeper/output', REFUSAL=refusal,
                                            PATH=self.fake_codex()), expected)

    def test_tui_recheck_rejects_an_unbound_request(self):
        self.reserve_completion()
        self.recheck('a' * 32)
        self.assertEqual(self.trace('gates'), [])
        self.assertTrue((self.state / 'loop.halt').exists())
        self.assertFalse((self.state / 'journal').exists())

    def test_tui_cancelled_gate_resumes_without_another_worker_turn(self):
        self.shell(TUI + r'''
gate_run() {
    printf 'gate\n' >> .codingkeeper/gates
    : > "$1"
    if [ ! -e .codingkeeper/gate-cancelled ]; then
        touch .codingkeeper/gate-cancelled
        return 125
    fi
    return 0
}
run_driver audit
''')
        self.assert_accepted()
        self.assertEqual(len(self.trace('feeds')), 1)
        self.assertEqual(len(self.trace('gates')), 2)
        self.assertEqual(len(self.trace('reviews')), 2)

    def test_tui_cancelled_review_preserves_parse_and_review_budgets(self):
        self.shell(TUI + r'''
review_run() {
    printf 'review\n' >> .codingkeeper/reviews
    : > "$2"
    if [ ! -e .codingkeeper/review-cancelled ]; then
        touch .codingkeeper/review-cancelled
        printf window-closed
        return 125
    fi
    printf 'BUGS: 0\n' > "$2"
    printf 0
}
run_driver audit
''')
        self.assert_accepted()
        self.assertEqual(len(self.trace('feeds')), 1)
        self.assertEqual(len(self.trace('reviews')), 3)

    def test_tui_cancelled_gate_resumes_after_a_long_closed_window(self):
        self.shell(TUI + r'''
date() {
    if [ "$1" = +%s ] && [ -e .codingkeeper/window-waited ]; then
        printf '%s\n' "$(( $(command date +%s) + 600 ))"
    else
        command date "$@"
    fi
}
ck_run_check() {
    if [ -e .codingkeeper/gate-cancelled ] && [ ! -e .codingkeeper/window-waited ]; then
        touch .codingkeeper/window-waited
        CK_WINDOW_REASON=outside_window
        return 125
    fi
    return 0
}
gate_run() {
    printf 'gate\n' >> .codingkeeper/gates
    : > "$1"
    if [ ! -e .codingkeeper/gate-cancelled ]; then
        touch .codingkeeper/gate-cancelled
        return 125
    fi
    return 0
}
run_driver audit
''')
        self.assert_accepted()
        self.assertEqual(len(self.trace('feeds')), 1)
        self.assertEqual(len(self.trace('gates')), 2)

    def test_tui_review_pause_rejects_changed_candidate(self):
        self.shell(TUI + r'''
sleep() {
    if [ -e .codingkeeper/review-cancelled ] && [ ! -e .codingkeeper/mutated ]; then
        printf 'changed while paused\n' > product.txt
        touch .codingkeeper/mutated
        printf 'candidate-mutated\n' >> .codingkeeper/pause-events
    fi
}
pane_alive() {
    iterations=$((iterations + 1))
    [ "$iterations" -lt 8 ] && [ ! -e .codingkeeper/loop.halt ]
}
review_run() {
    printf 'review\n' >> .codingkeeper/reviews
    : > "$2"
    if [ ! -e .codingkeeper/review-cancelled ]; then
        touch .codingkeeper/review-cancelled
        printf 'review-cancelled\n' >> .codingkeeper/pause-events
        printf window-closed
        return 125
    fi
    printf 'review-resumed\n' >> .codingkeeper/pause-events
    printf 'BUGS: 0\n' > "$2"
    printf 0
}
run_driver audit
''', timeout=15)
        self.assert_parked('review changed candidate')
        self.assertEqual((self.world / 'product.txt').read_text(), 'changed while paused\n')
        self.assertEqual(self.trace('pause-events'),
                         ['review-cancelled', 'candidate-mutated', 'review-resumed'])
        self.assertEqual(len(self.trace('feeds')), 1)
        self.assertEqual(self.trace('reviews'), ['review', 'review'])
        self.assertEqual(list((self.state / 'evidence').glob('*/accepted.json')), [])
        candidates = list((self.state / 'evidence').glob('*/candidate.json'))
        self.assertEqual(len(candidates), 1)
        candidate = json.loads(candidates[0].read_text())
        self.assertIs(candidate['git'], True)
        self.assertEqual(candidate['files']['product.txt']['sha256'],
                         hashlib.sha256(b'original candidate\n').hexdigest())
        log = (self.world / 'home/.codingkeeper/codexc-watch.log').read_text()
        self.assertIn('parked: review changed candidate', log)

    def test_tui_manual_halt_during_review_does_not_become_parse_failure(self):
        self.shell(TUI + r'''
review_run() {
    printf 'operator pause\n' > .codingkeeper/loop.halt
    : > "$2"
    printf window-closed
    return 125
}
run_driver audit
''')
        self.assertEqual((self.state / 'loop.halt').read_text(), 'operator pause\n')
        self.assertIn('- [ ] task', (self.state / 'queue.md').read_text())
        log = (self.world / 'home/.codingkeeper/codexc-watch.log').read_text()
        self.assertNotIn('review output unparseable', log)
        self.assertFalse((self.state / 'journal').exists())

    def test_gate_process_exit_125_consumes_failure_budget(self):
        (self.state / 'gate.sh').write_text('#!/bin/bash\nprintf "gate\\n" >> .codingkeeper/gates\nexit 125\n')
        stubs = TUI.replace('gate_run() { : > "$1"; return 0; }\n', '')
        self.shell(stubs + r'''
sleep() {
    if [ "$1" != "$CODEXC_LOOP_POLL" ]; then command sleep "$@"; fi
}
run_driver audit
''', CODEXC_GATE_RETRIES='1')
        self.assertTrue((self.state / 'loop.halt').exists())
        self.assertEqual(len(self.trace('gates')), 2)
        self.assertEqual(len(self.trace('feeds')), 2)
        self.assertIn('- [ ] task', (self.state / 'queue.md').read_text())
        self.assertFalse((self.state / 'journal').exists())

    def test_lost_completion_during_gate_cancellation_stops_explicitly(self):
        self.shell(TUI + r'''
gate_run() {
    : > "$1"
    : > .codingkeeper/rollout.jsonl
    return 125
}
run_driver audit
''')
        self.assertTrue((self.state / 'loop.halt').exists())
        self.assertEqual(len(self.trace('feeds')), 1)
        self.assertIn('- [ ] task', (self.state / 'queue.md').read_text())
        self.assertFalse((self.state / 'journal').exists())

    def test_lost_completion_during_review_cancellation_stops_explicitly(self):
        self.shell(TUI + r'''
find_rollout() {
    if [ -f .codingkeeper/rollout.jsonl ]; then printf '%s' "$PWD/.codingkeeper/rollout.jsonl"; fi
}
review_run() {
    : > "$2"
    rm .codingkeeper/rollout.jsonl
    printf window-closed
    return 125
}
run_driver audit
''')
        self.assertTrue((self.state / 'loop.halt').exists())
        self.assertEqual(len(self.trace('feeds')), 1)
        self.assertIn('- [ ] task', (self.state / 'queue.md').read_text())
        self.assertFalse((self.state / 'journal').exists())

    def test_terminated_tui_driver_clears_status_and_preserves_unaccepted_task(self):
        path = ROOT / 'codexc-loop'
        source = path.read_text().rsplit('# ---- dispatch', 1)[0]
        body = r"""
notify() { :; }
register_project() { :; }
tmux() { return 0; }
pane_alive() { return 0; }
pane_idle() { return 0; }
find_rollout() { printf '%s' "$PWD/.codingkeeper/rollout.jsonl"; }
feed_msg() { printf '%s\n' "$2" >> .codingkeeper/feeds; }
run_driver audit
"""
        process = subprocess.Popen(['/bin/bash', '-c', source + '\n' + body, str(path)],
                                   cwd=self.world, env=self.env | {
                                       'CODEXC_BANNER': '1', 'CODEXC_USAGE_ENABLE': '0',
                                       'CODEXC_LOOP_POLL': '1'},
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                   start_new_session=True)
        try:
            deadline = time.monotonic() + 10
            before = {}
            while time.monotonic() < deadline:
                try:
                    before = json.loads((self.state / 'status.json').read_text())
                except (OSError, ValueError):
                    pass
                if before.get('active') is True:
                    break
                self.assertIsNone(process.poll(), 'driver must reach an active task')
                time.sleep(.05)
            self.assertTrue(before.get('active'), 'observe an actual TUI driver feed')
            process.terminate()
            stdout, stderr = process.communicate(timeout=8)
            self.assertEqual(process.returncode, 143, stdout + stderr)
            final = json.loads((self.state / 'status.json').read_text())
            self.assertFalse(final['active'])
            self.assertEqual(final['phase'], 'stopped')
            self.assertEqual(final['task'], before['task'])
            self.assertFalse((self.state / 'runner.owner').exists())
            self.assertFalse((self.state / 'loop.pid').exists())
            self.assertIn('- [ ] task', (self.state / 'queue.md').read_text())
            self.assertFalse((self.state / 'loop.halt').exists())
            self.assertFalse((self.state / 'journal').exists())
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.communicate(timeout=5)

    def test_real_gate_exit_codes_do_not_impersonate_controller_signals(self):
        for exit_code, expected in ((0, 0), (42, 42), (125, 1), (126, 1)):
            with self.subTest(exit_code=exit_code):
                (self.state / 'gate.sh').write_text('#!/bin/bash\nexit ' + str(exit_code) + '\n')
                output = self.shell(r'''
trap loop_cleanup EXIT
gate_run .codingkeeper/gate-result
printf '%s\n' "$?"
''', script='codexc-headless')
                self.assertEqual(output.strip(), str(expected))
                if exit_code in (125, 126):
                    self.assertIn(str(exit_code), (self.state / 'gate-result').read_text())


if __name__ == '__main__':
    unittest.main()
