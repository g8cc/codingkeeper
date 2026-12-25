#!/usr/bin/env python3
"""A provider turn cap may replace a managed conversation, never the work item."""
import json
import os
from pathlib import Path
import runpy
import shlex
import signal
import sqlite3
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ERROR = {'error': {'code': 'session_turn_limit_exceeded', 'message':
         '当前会话模型已回复 100 轮，达到上限。Codex 请输入 /compact 压缩上下文后继续，或输入 /new 新开会话；其他客户端请新建对话。'
         'This conversation has reached 100 model turns. Run /compact to continue with a summarized context, or /new to start a new session.',
         'type': 'invalid_request_error'}}


class TurnLimitAudit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='ck-turn-limit-', dir='/private/tmp')
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)
        self.state = self.project / '.codingkeeper'
        self.state.mkdir()
        (self.project / 'home').mkdir()
        (self.project / '.gitignore').write_text('home/\n.codingkeeper/\n')
        (self.state / 'queue.md').write_text('## ready\n- [ ] CK-42 verify export\n')
        (self.state / 'gate.sh').write_text('#!/bin/bash\ngrep -q ready .codingkeeper/queue.md\n')
        (self.state / 'old').touch()
        self.env = dict(PATH=os.environ['PATH'], HOME=str(self.project / 'home'), CODEXC_ACTIVE_WINDOW='',
                        CODEXC_NOTIFY='0', CODEXC_LOOP_NOTIFY='0', CODEXC_BANNER='0', CODEXC_REQUIRE_GATE='1',
                        CODEXC_AUTO_RESUME='0', CODEXC_REVIEW_PARALLEL='0', CODEXC_USAGE_ENABLE='0',
                        CODEXC_TOOL='codex', CODEXC_LOOP_IDLE='0', CODEXC_PROVIDER_RECOVERY='1',
                        CODEXC_NATIVE_READY_TIMEOUT='2', CODEXC_TURN_RETRIES='1', GIT_CONFIG_GLOBAL='/dev/null')
        subprocess.run(['git', 'init', '-q'], cwd=self.project, env=self.env, check=True)
        self.env['LIMIT_EVENT'] = json.dumps({'type': 'event_msg', 'payload': {'type': 'task_complete',
                                             'error': {'message': json.dumps(ERROR, ensure_ascii=False)}}}, ensure_ascii=False)

    def shell(self, body, lane='codexc-loop', **env):
        marker = '# ---- dispatch' if lane == 'codexc-loop' else '\ncase "${1:-}" in'
        source = (ROOT / lane).read_text().rsplit(marker, 1)[0]
        common = r'''
register_project() { :; }
notify() { :; }
sleep() { [ ! -e .codingkeeper/journal ] || exit 0; command sleep .05; }
review_run() { echo review >> .codingkeeper/reviews; printf 'BUGS: 0\n' > "$2"; printf 0; }
'''
        proc = subprocess.Popen(['/bin/bash', '-c', source + '\n' + common + body, str(ROOT / lane)],
                                cwd=self.project, env=self.env | env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, start_new_session=True)
        try:
            out, err = proc.communicate(timeout=40)
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.communicate(timeout=5)
        self.assertEqual(proc.returncode, 0, out + err)
        return out

    def test_only_explicit_native_errors_identify_the_cap(self):
        check = runpy.run_path(str(ROOT / 'ck-provider.py'))['error_is_session_limit']
        for item in (ERROR, ERROR['error'], {'message': json.dumps(ERROR)}, 'HTTP 400: ' + json.dumps(ERROR),
                     {'code': 'session_turn_limit_exceeded'}, {'message': 'This conversation has reached 27 model turns.'},
                     '当前会话模型已回复 20 轮，达到上限。'):
            self.assertTrue(check(item), item)
        for item in ('quota exceeded', 'context_length_exceeded', 'rate limit reached', '100 turns',
                     'session_turn_limit_exceeded_extra', '429 Too Many Requests', 'invalid_request_error',
                     'Use /new or /compact', {'code': 'insufficient_quota', 'message': 'no tokens'}):
            self.assertFalse(check(item), item)
        self.assertFalse(runpy.run_path(str(ROOT / 'ck-provider.py'))['error_is_provider'](
            '429 ' + json.dumps(ERROR)))

    def test_error_event_is_distinct_from_success_text_and_unfinished_records(self):
        for event, expected in [(self.env['LIMIT_EVENT'], 'session_limit'),
                                (json.dumps({'payload': {'type': 'error', **ERROR}}), 'session_limit'),
                                (json.dumps({'payload': {'type': 'task_complete', 'last_agent_message': json.dumps(ERROR)}}), 'clean'),
                                (json.dumps({'payload': {'type': 'task_complete', 'error': {'code': 'rate_limit'}}}), 'error')]:
            with self.subTest(expected=expected):
                (self.state / 'old').write_text(event + '\n')
                self.assertEqual(self.shell('turn_status .codingkeeper/old .codingkeeper/msg').strip(), expected)

    def test_other_tuis_recognize_limits_without_sending_codex_commands(self):
        for tool, record in [('claude', dict(type='assistant', isApiErrorMessage=True,
                                             message={'content': [{'type': 'text', 'text': json.dumps(ERROR)}]})),
                             ('pi', dict(type='message', message={'role': 'assistant', 'stopReason': 'error',
                                                                 'errorMessage': json.dumps(ERROR)}))]:
            (self.state / 'old').write_text(json.dumps(record) + '\n')
            self.assertEqual(self.shell('turn_status .codingkeeper/old .codingkeeper/msg', CODEXC_TOOL=tool).strip(), 'session_limit')
            self.assertGreater(int((self.state / 'msg.tok').read_text()), 0)
        with sqlite3.connect(self.state / 'opencode.db') as db:
            db.execute('CREATE TABLE session_message (session_id TEXT, type TEXT, seq INTEGER, data TEXT)')
            db.execute('INSERT INTO session_message VALUES (?,?,?,?)', ('s', 'assistant', 42, json.dumps(ERROR)))
        self.assertEqual(self.shell('turn_status s .codingkeeper/msg', CODEXC_TOOL='opencode',
                                    OPENCODE_DATA_DIR=str(self.state)).strip(), 'session_limit')
        self.assertEqual((self.state / 'msg.tok').read_text(), '42')

    def test_codex_feed_delimits_the_prompt_even_if_enter_arrives_in_the_same_read(self):
        # A busy terminal can read a complete paste and the submit key together.
        # Capture bytes as consumed, including all send-keys calls in order.
        prompt = '[CodingKeeper 会话续接] ' + '核对已有工作 123 ' * 120
        body = r"""
tmux() {
    if [ "$1" = capture-pane ]; then echo "? for shortcuts"; return; fi
    [ "$1 $2 $3" = 'send-keys -t %7' ] || return 1
    shift 3
    if [ "$1" = Enter ]; then printf '\r'; return; fi
    [ "$1" = -l ] || return 1
    shift; if [ "$1" = -- ]; then shift; fi
    printf '%s' "$@"
}
feed_msg %7 "$PROMPT" > .codingkeeper/wire
"""
        for tool in ('codex', 'claude', 'pi', 'opencode'):
            with self.subTest(tool=tool):
                self.shell(body, CODEXC_TOOL=tool, PROMPT=prompt)
                text = '\x1b[200~' + prompt + '\x1b[201~' if tool == 'codex' else prompt
                self.assertEqual((self.state / 'wire').read_bytes(), (text + '\r').encode())

    def test_codex_feed_cannot_end_its_own_paste_or_submit_after_send_failure(self):
        body = r"""
tmux() {
    if [ "$1" = capture-pane ]; then echo "? for shortcuts"; return; fi
    if [ "$4" = Enter ]; then echo submitted; return 0; fi
    [ "$FAIL" != 1 ]
}
if feed_msg %7 "$PROMPT"; then echo sent; else echo rejected; fi
"""
        for text, fail in [('bad\x1b[201~\r/new', '0'), ('safe', '1')]:
            self.assertEqual(self.shell(body, PROMPT=text, FAIL=fail), 'rejected\n')

    def test_reconnect_footer_blocks_worker_and_review_input_but_not_history(self):
        review = runpy.run_path(str(ROOT / 'ck-tui-review.py'))['composer_empty']
        review.__globals__['display'] = lambda *_: '2 1 1'
        for footer, ready in [('⌃r reconnect · ⌃c quit', False), ('Ctrl+R reconnect · Ctrl+C quit', False),
                              ('← for agents · ? for shortcuts', True)]:
            screen = '■ Automatic reconnect failed.\n» Ask Codex to do anything\n\n  model · /project\n  ' + footer
            out = self.shell('''pane=%1
tmux() { if [ "$1" = capture-pane ]; then echo "$SCREEN"; else echo 2,1,1; fi; }
if pane_busy "$pane"; then echo busy; else echo idle; fi
if codex_composer_ready 'Ask Codex to do anything'; then echo ready; else echo blocked; fi
''', SCREEN=screen)
            self.assertEqual(out.split(), ['idle', 'ready'] if ready else ['busy', 'blocked'])
            review.__globals__['tm'] = lambda *_: screen
            self.assertEqual(review('%1'), ready)
            # Each footer is a separate unmanaged pane. Its safety pause must
            # survive redraws, but must not leak into the next example.
            halt = self.state / 'loop.halt'
            if not ready:
                self.assertEqual(halt.read_text(), 'transport lost; work preserved')
                halt.unlink()
            else:
                self.assertFalse(halt.exists())

    def test_codex_current_footer_rule_is_still_an_empty_composer(self):
        # Xingchi's 100-turn error is rendered with a horizontal rule directly
        # beneath the empty composer and the previous task in the footer. The
        # cursor and placeholder still prove that no draft is being submitted.
        screen = "\n".join([
            "■ {\"error\":{\"code\":\"session_turn_limit_exceeded\"}}",
            "",
            "────────────────────────────────────────────────",
            "» Ask Codex to do anything",
            "────────────────────────────────────────────────",
            "  gpt-6.3-astra ultra · /project · 回复",
            "  TASK_RESULT: DONE",
            "  ← for agents · ? for shortcuts",
        ])
        out = self.shell(
            'pane=%1; tmux() { if [ "$1" = capture-pane ]; then echo "$SCREEN"; else echo "$CURSOR"; fi; }\n'
            "if codex_composer_ready 'Ask Codex to do anything'; then echo ready; else echo busy; fi",
            SCREEN=screen, CURSOR='2,3,1')
        self.assertEqual(out.strip(), 'ready')

    def test_codex_composer_rejects_non_rule_text_below_placeholder(self):
        screen = "» Ask Codex to do anything\n  stale draft\n\n  model · /project\n  ← for agents · ? for shortcuts"
        out = self.shell(
            'pane=%1; tmux() { if [ "$1" = capture-pane ]; then echo "$SCREEN"; else echo "$CURSOR"; fi; }\n'
            "if codex_composer_ready 'Ask Codex to do anything'; then echo ready; else echo busy; fi",
            SCREEN=screen, CURSOR='2,0,1')
        self.assertEqual(out.strip(), 'busy')

    def test_composer_only_accepts_the_current_input_and_no_dialog(self):
        placeholder = '› Ask Codex to do anything'
        footer = '\n\n  ck-native-smoke default · /project\n  ← for agents · ? for shortcuts'
        wrapped = '\n\n  ck-native-smoke default · /project · task\n  CK-001 more text…\n  ? for shortcuts'
        for body, cursor, expected in [(placeholder + footer, '2,0,1', 'ready'),
                                      (placeholder + wrapped, '2,0,1', 'ready'),
                                      (placeholder + footer, '2,0,0', 'busy'),
                                      (placeholder + footer, '12,0,1', 'busy'),
                                      (placeholder + '\n› my draft' + footer, '10,1,1', 'busy'),
                                      (placeholder + '\n  my multiline draft' + footer, '2,0,1', 'busy'),
                                      (placeholder + '\n  Press enter to confirm', '2,0,1', 'busy'),
                                      (placeholder + '\n  esc to interrupt', '2,0,1', 'busy')]:
            with self.subTest(body=body, cursor=cursor):
                out = self.shell('pane=%1; tmux() { if [ "$1" = capture-pane ]; then echo "$SCREEN"; else echo "$CURSOR"; fi; }\n'
                                 "if codex_composer_ready 'Ask Codex to do anything'; then echo ready; else echo busy; fi",
                                 SCREEN=body, CURSOR=cursor)
                self.assertEqual(out.strip(), expected)

    def test_resumed_codex_composer_uses_double_chevron_for_input_and_command(self):
        footer = '\n\n  gpt-6.3-astra ultra · /project · task\n  ← for agents · ? for shortcuts'
        for text, cursor, wanted, ready in [
                ('» Ask Codex to do anything', '2,0,1', 'Ask Codex to do anything', True),
                ('» /new', '6,0,1', '/new', True),
                ('› /new', '6,0,1', '/new', True),
                ('» /new draft', '6,0,1', '/new', False),
                ('» /new', '6,0,0', '/new', False),
                ('» Ask Codex to do anything' + footer + '\n» draft', '2,0,1', 'Ask Codex to do anything', False)]:
            with self.subTest(text=text, cursor=cursor):
                out = self.shell('pane=%1; tmux() { if [ "$1" = capture-pane ]; then echo "$SCREEN"; else echo "$CURSOR"; fi; }\n'
                                 'if codex_composer_ready "$WANTED"; then echo yes; else echo no; fi',
                                 SCREEN=text + footer, CURSOR=cursor, WANTED=wanted)
                self.assertEqual(out.strip(), 'yes' if ready else 'no')

    def test_busy_tui_driver_keeps_the_same_task_fresh_without_a_watcher_write(self):
        for banner in ('1', '0'):
            with self.subTest(banner=banner):
                self.shell(r'''
turn=0
pane_alive() { turn=$((turn+1)); [ "$turn" -le 3 ]; }
pane_idle() {
    [ "$turn" -gt 1 ] || return 0
    if [ "$turn" = 2 ]; then
        cp .codingkeeper/status.json .codingkeeper/started
    else
        cp .codingkeeper/status.json .codingkeeper/busy
    fi
    return 1
}
date() {
    if [ "$1" = +%s ]; then echo $((1700000000 + 31 * turn)); else command date "$@"; fi
}
find_rollout() { printf '%s' "$PWD/.codingkeeper/old"; }
feed_msg() { :; }
tmux() { echo "$*" >> .codingkeeper/tmux-calls; }
status_touch() { echo "$turn" >> .codingkeeper/pulses; status_write "$_ST_TASK" "$_ST_TOOL" "$_ST_ACTIVE" "$_ST_STARTED" "$_ST_PHASE" "$_ST_NEXT"; }
run_driver '%2'
''', CODEXC_BANNER=banner)
                pulses = self.state / 'pulses'
                self.assertEqual(pulses.read_text().splitlines() if pulses.exists() else [], ['2', '3'])
                first, last = [json.loads((self.state / filename).read_text()) for filename in ('started', 'busy')]
                self.assertTrue(first['active'] and last['active'])
                self.assertEqual(first['started_at'], last['started_at'])
                self.assertEqual(first['task'], last['task'])
                self.assertIn('CK-42', last['task'])
                self.assertEqual((self.state / 'tmux-calls').exists(), banner == '1')
                for name in ('pulses', 'tmux-calls', 'busy', 'started', 'status.json'):
                    (self.state / name).unlink(missing_ok=True)

    def drive(self, scenario, **env):
        return self.shell(r'''
iterations=0; current=old; original=''; turns=0
pane_alive() { iterations=$((iterations+1)); [ "$iterations" -le 10 ] && [ ! -f .codingkeeper/journal ] && [ ! -f .codingkeeper/loop.halt ] && [ ! -f .codingkeeper/burn-exhausted.json ]; }
pane_idle() { return 0; }
tui_usage_begin() { pending_usage=1; }
tui_usage_finish() {
    if [ "${pending_usage:-0}" = 1 ]; then
        echo "$1" >> .codingkeeper/settled
        pending_usage=0
    fi
}
find_rollout() { printf '%s' "$PWD/.codingkeeper/$current"; }
codex_rotation_source() {
    [ "$SCENARIO" != unbound ] || return 1
    if [ "$1" = current ]; then printf 'attempt'; else [ "$current" = new ] && find_rollout; fi
}
codex_composer_ready() {
    [ "$SCENARIO" != draft ] && { [ "$SCENARIO" != compact-busy ] || [ "${compact_submitted:-0}" = 0 ]; }
}
tmux() {
    case "$*" in
        *' -l /compact') pending_command=compact; echo /compact >> .codingkeeper/commands ;;
        *' -l /new') pending_command=new; echo /new >> .codingkeeper/commands ;;
        *' Enter')
            if [ "$pending_command" = compact ]; then
                compact_submitted=1
                if [ "$SCENARIO" = compact-ok ] || [ "$SCENARIO" = compact-repeat ]; then
                    printf '%s\n' '{"payload":{"type":"task_complete","last_agent_message":"compacted"}}' >> .codingkeeper/old
                elif [ "$SCENARIO" != compact-busy ]; then
                    printf '%s\n' "$LIMIT_EVENT" >> .codingkeeper/old
                fi
            else
                current=new
            fi
            if [ "$SCENARIO" = pause ] && [ "$pending_command" = new ]; then echo operator > .codingkeeper/loop.halt; fi ;;
        *) return 1 ;;
    esac
}
feed_msg() {
    turns=$((turns+1)); [ "$turns" -le 4 ] || exit 89
    printf '%s\n' "$2" >> .codingkeeper/feeds
    printf '%s\n' "$CODEXC_LEAF_EVIDENCE_DIR" >> .codingkeeper/leaves
    case "$turns:$SCENARIO" in
        1:fuel-*) printf '%s\n' "$LIMIT_EVENT" >> .codingkeeper/old ;;
        2:fuel-noop) printf '%s\n' '{"payload":{"type":"task_complete","last_agent_message":"TASK_RESULT: DONE (idle)"}}' >> .codingkeeper/new ;;
        1:repair) printf '%s\n' '{"payload":{"type":"task_complete","last_agent_message":"TASK_RESULT: DONE"}}' >> .codingkeeper/old ;;
        2:repair) touch work.txt; printf '%s\n' "$LIMIT_EVENT" >> .codingkeeper/old ;;
        1:*) echo preserved > work.txt; printf '%s\n' "$LIMIT_EVENT" >> .codingkeeper/old ;;
        2:repeat|2:fuel-repeat) printf '%s\n' "$LIMIT_EVENT" >> .codingkeeper/new ;;
        2:compact-repeat) printf '%s\n' "$LIMIT_EVENT" >> .codingkeeper/old ;;
        2:compact-ok) printf '%s\n' '{"payload":{"type":"task_complete","last_agent_message":"TASK_RESULT: DONE"}}' >> .codingkeeper/old ;;
        *) printf '%s\n' '{"payload":{"type":"task_complete","last_agent_message":"TASK_RESULT: DONE"}}' >> .codingkeeper/new ;;
    esac
}
run_driver '%2'
''', SCENARIO=scenario, **env)

    def test_managed_codex_compacts_then_resubmits_on_the_same_thread(self):
        self.drive('compact-ok')
        self.assertEqual((self.state / 'commands').read_text().splitlines(), ['/compact'])
        self.assertEqual((self.state / 'settled').read_text().splitlines(), ['failed', 'success'])
        self.assertEqual((self.state / 'feeds').read_text().count('CK-42'), 2)
        self.assertEqual(len(set((self.state / 'leaves').read_text().splitlines())), 1)
        self.assertFalse((self.state / 'loop.halt').exists())

    def test_failed_compaction_falls_back_to_the_existing_new_thread_handoff(self):
        self.drive('compact-limit')
        self.assertEqual((self.state / 'commands').read_text().splitlines(), ['/compact', '/new'])
        # Compact is a control command, not a usage reservation. Only the
        # original limited worker and the replacement worker are settled.
        self.assertEqual((self.state / 'settled').read_text().splitlines(), ['failed', 'success'])
        self.assertEqual((self.state / 'feeds').read_text().count('CK-42'), 2)
        self.assertEqual(len(set((self.state / 'leaves').read_text().splitlines())), 1)

    def test_limit_after_successful_compaction_rotates_without_compacting_again(self):
        self.drive('compact-repeat')
        self.assertEqual((self.state / 'commands').read_text().splitlines(), ['/compact', '/new'])
        self.assertEqual((self.state / 'settled').read_text().splitlines(), ['failed', 'failed', 'success'])
        self.assertEqual((self.state / 'feeds').read_text().count('CK-42'), 3)
        self.assertEqual(len(set((self.state / 'leaves').read_text().splitlines())), 1)
        self.assertIn('- [x] CK-42', (self.state / 'queue.md').read_text())

    def test_unconfirmed_compaction_parks_if_composer_stays_busy(self):
        self.drive('compact-busy')
        self.assertEqual((self.state / 'commands').read_text().splitlines(), ['/compact'])
        self.assertEqual((self.state / 'settled').read_text().splitlines(), ['failed'])
        self.assertEqual((self.state / 'feeds').read_text().count('CK-42'), 1)
        self.assertEqual((self.state / 'loop.halt').read_text(), 'session turn limit')
        self.assertIn('- [ ] CK-42', (self.state / 'queue.md').read_text())
        self.assertFalse((self.state / 'journal').exists())
        self.assertFalse(list(self.state.glob('evidence/*/session-rollover.json')))

    def test_new_bound_thread_gets_same_task_and_same_leaf(self):
        self.drive('ok')
        self.assertEqual((self.state / 'settled').read_text().splitlines(), ['failed', 'success'])
        self.assertIn('- [x] CK-42', (self.state / 'queue.md').read_text(),
                      (self.state / 'loop.halt').read_text() if (self.state / 'loop.halt').exists() else 'no halt')
        self.assertEqual((self.state / 'commands').read_text().splitlines(), ['/compact', '/new'])
        self.assertEqual((self.state / 'feeds').read_text().count('CK-42'), 2)
        self.assertEqual(len(set((self.state / 'leaves').read_text().splitlines())), 1)
        self.assertEqual((self.state / 'reviews').read_text().splitlines(), ['review', 'review'])
        self.assertEqual(len(list(self.state.glob('evidence/*/accepted.json'))), 1)

    def fuel_handoff(self, scenario):
        (self.state / 'queue.md').write_text('## ready\n## review-needed\n## done\n')
        self.drive(scenario, CODEXC_LOOP_IDLE='1', CODEXC_IDLE_PARK='1', CODEXC_FUEL_RECHECK='0',
                   CODEXC_PROMPT_IDS='delivery-session-handoff')
        self.assertEqual((self.state / 'commands').read_text().splitlines(), ['/compact', '/new'])
        first, second = (self.state / 'leaves').read_text().splitlines()
        self.assertEqual(first, second)
        directory = Path(first)
        goal = (directory / 'goal.txt').read_text()
        self.assertEqual((self.state / 'feeds').read_text().count(goal), 2)
        self.assertTrue((directory / 'session-rollover.json').is_file())
        self.assertFalse((directory / 'accepted.json').exists())
        self.assertFalse((self.state / 'journal').exists())
        fuel = json.loads((directory / 'leaf.json').read_text())['fuel']
        self.assertEqual(fuel['id'], 'delivery-session-handoff')
        cursor = json.loads((self.state / 'burn-cursor.json').read_text())
        return directory, fuel, cursor

    def test_recovered_fuel_noop_closes_only_the_reserved_direction(self):
        directory, fuel, cursor = self.fuel_handoff('fuel-noop')
        self.assertTrue((directory / 'noop.json').is_file())
        self.assertFalse((self.state / 'active-leaf.json').exists())
        self.assertTrue((self.state / 'burn-exhausted.json').is_file())
        self.assertEqual(cursor['completed'], fuel['token'])
        self.assertNotIn('pending', cursor)

    def test_repeated_fuel_limit_keeps_the_same_reservation_pending(self):
        directory, fuel, cursor = self.fuel_handoff('fuel-repeat')
        self.assertFalse((directory / 'noop.json').exists())
        self.assertTrue((self.state / 'active-leaf.json').is_file())
        self.assertEqual((self.state / 'loop.halt').read_text(), 'session turn limit')
        self.assertEqual(cursor['pending']['token'], fuel['token'])
        self.assertNotIn('completed', cursor)

    def test_gate_repair_keeps_feedback_and_the_original_assignment(self):
        (self.state / 'gate.sh').write_text('#!/bin/bash\n[ -f work.txt ] || { echo need-export; exit 1; }\n')
        self.drive('repair')
        handoff = (self.state / 'feeds').read_text().split('会话续接]')[-1]
        self.assertIn('CK-42', handoff)
        self.assertIn('need-export', handoff)
        self.assertEqual((self.state / 'settled').read_text().splitlines(), ['success', 'failed', 'success'])
        self.assertEqual(len((self.state / 'journal').read_text().splitlines()), 1)
        self.assertIn('gate retries 1', (self.state / 'journal').read_text())

    def test_failed_replacement_does_not_loop_or_accept(self):
        self.drive('repeat')
        self.assertEqual((self.state / 'settled').read_text().splitlines(), ['failed', 'failed'])
        self.assertEqual((self.state / 'commands').read_text().splitlines(), ['/compact', '/new'])
        self.assertIn('session turn limit', (self.state / 'loop.halt').read_text())
        self.assertFalse((self.state / 'journal').exists())
        self.assertEqual((self.project / 'work.txt').read_text(), 'preserved\n')

    def test_operator_pause_wins_during_handoff(self):
        self.drive('pause')
        self.assertEqual((self.state / 'loop.halt').read_text(), 'operator\n')
        self.assertEqual((self.state / 'feeds').read_text().count('CK-42'), 1)

    def test_unverified_or_busy_panes_and_disabled_policy_are_never_switched(self):
        for scenario in ('unbound', 'draft', 'disabled'):
            with self.subTest(scenario=scenario):
                (self.state / 'loop.halt').unlink(missing_ok=True)
                self.drive(scenario, CODEXC_SESSION_ROLLOVER='0' if scenario == 'disabled' else '1')
                self.assertFalse((self.state / 'commands').exists())
                self.assertTrue((self.state / 'loop.halt').exists())

    def headless(self, tool, repeated=False, same_id=False, zero_error=False):
        binary = self.project / ('node' if tool == 'zcode' else 'dsh')
        binary.write_text('''#!/usr/bin/env python3
import json,os,sys
from pathlib import Path
state=Path('.codingkeeper')
args=sys.argv[1:]
old='--resume' in args or '--session-id' in args
sid='sess_old' if old or os.environ['SAME_ID']=='1' else 'sess_new'
text=args[args.index('--prompt')+1] if '--prompt' in args else sys.stdin.read()
with open(state/'calls','a') as f: print(json.dumps([sid,text]),file=f)
if old or os.environ['REPEAT']=='1':
    print(os.environ['ERROR_JSON']);sys.exit(0 if os.environ['ZERO_ERROR']=='1' else 1)
print(json.dumps(dict(type='session',sessionId=sid,cwd=os.getcwd())))
print(json.dumps(dict(type='status',phase='turn_end',reason=dict(kind='completed'))))
print(json.dumps(dict(type='final',text='TASK_RESULT: DONE')) if '--json' in args and '--prompt' not in args else json.dumps(dict(type='result',sessionId=sid,response='TASK_RESULT: DONE')))
''')
        binary.chmod(0o700)
        path = self.state / (tool + '-session-id')
        path.write_text('sess_old\n')
        db = self.state / 'fake.sqlite'
        with sqlite3.connect(db) as conn:
            conn.execute('CREATE TABLE session (id TEXT, directory TEXT, path TEXT)')
            conn.execute('INSERT INTO session VALUES (?, ?, NULL)', ('sess_old', str(self.project)))
        self.shell('run_runner\n', 'codexc-headless', PATH=str(self.project) + ':' + self.env['PATH'],
                   ZCODE_CJS=str(binary), DSH_BIN=str(binary), ZCODE_SESSION_DB=str(db),
                   CODEXC_HEADLESS_CMD=shlex.quote(str(ROOT / ('codexc-' + tool + '-worker'))),
                   REPEAT=str(int(repeated)), ERROR_JSON=json.dumps(ERROR),
                   SAME_ID=str(int(same_id)), ZERO_ERROR=str(int(zero_error)))
        calls = [json.loads(row) for row in (self.state / 'calls').read_text().splitlines()]
        self.assertEqual([row[0] for row in calls], ['sess_old', 'sess_old' if same_id else 'sess_new'])
        self.assertTrue(all('CK-42' in row[1] for row in calls))
        self.assertEqual(len(list(self.state.glob('evidence/*/baseline.json'))), 1)
        self.assertEqual(len(list(self.state.glob('evidence/*/previous-session-id'))), 1)
        if repeated or same_id:
            self.assertFalse((self.state / 'journal').exists())
            self.assertIn('session turn limit', (self.state / 'loop.halt').read_text())
        else:
            self.assertEqual(path.read_text(), 'sess_new\n')
            self.assertIn('- [x] CK-42', (self.state / 'queue.md').read_text(),
                      (self.state / 'loop.halt').read_text() if (self.state / 'loop.halt').exists() else 'no halt')
            self.assertEqual(len(list(self.state.glob('evidence/*/accepted.json'))), 1)

    def test_dsh_must_replace_the_previous_session_before_acceptance(self):
        self.headless('dsh', same_id=True)

    def test_zcode_must_replace_the_previous_session_before_acceptance(self):
        self.headless('zcode', same_id=True)

    def test_zcode_recognizes_native_error_even_with_zero_exit_code(self):
        self.headless('zcode', zero_error=True)

    def test_dsh_opens_new_conversation_before_retry(self):
        self.headless('dsh')

    def test_zcode_opens_new_conversation_before_retry(self):
        self.headless('zcode')

    def test_repeated_limit_in_headless_parks_once(self):
        self.headless('dsh', repeated=True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
