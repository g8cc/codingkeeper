#!/usr/bin/env python3
"""Exercise real two-step keyboard paths in an isolated project, without a tmux server."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
LANES = {
    'codexc-loop': ('# ---- dispatch', 'feed_msg %7 task'),
    'codexc-daily': ('\ncase "${1:-run}" in', 'send_text %7 task'),
    'codexc': ('# ---- internal: standalone watcher entry', 'run_scheduler 1 %7 task'),
}
LOST = '■ Automatic reconnect failed. Check the server and press Ctrl+R to retry.\n» my draft\n  ⌃r reconnect · ⌃c quit'
READY = '■ Automatic reconnect failed.\n» Ask Codex to do anything\n  model · /project\n  ? for shortcuts'
REASON = 'transport lost; work preserved'
FIXTURE = r'''
WATCHLOG="$PWD/watch.log"
notify() { :; }
waits=0
sleep() { waits=$((waits + 1)); if [ "$waits" -gt 5 ]; then exit 75; fi; }
tmux() {
    case "$1" in
        display-message) echo '%7' ;;
        show-option) case "$*" in
            *@codexc_owner) echo "$$" ;;
            *@codexc_tool) echo codex ;;
            *@codexc_project) pwd -P ;;
            *) return 1 ;;
        esac ;;
        capture-pane)
            if [ -e "$TRACE" ]; then printf '%s\n' "$AFTER"; else printf '%s\n' "$BEFORE"; fi ;;
        send-keys) printf '%s\n' "$4" >> "$TRACE" ;;
        *) return 1 ;;
    esac
}
'''


class TransportAudit(unittest.TestCase):
    def exercise(self, lane, before, after, keys, *, halted=False, lost=True):
        with tempfile.TemporaryDirectory(prefix='ck-transport-audit-') as tmp:
            project = Path(tmp).resolve()
            state = project / '.codingkeeper'
            state.mkdir()
            trace = project / 'keys'
            files = {'queue.md': '## ready\n- [ ] task\n', 'active-leaf.json': '{"id":"original"}',
                     'evidence/original/candidate.json': '{"files":[]}', 'journal': 'earlier acceptance\n'}
            for path, data in files.items():
                (state / path).parent.mkdir(parents=True, exist_ok=True)
                (state / path).write_text(data)
            halt = state / 'loop.halt'
            if halted:
                halt.write_text('operator pause')
            env = dict(HOME=str(project), PATH=os.environ['PATH'], CODEXC_ACTIVE_WINDOW='',
                       CODEXC_NOTIFY='0', CODEXC_TOOL='codex', BEFORE=before, AFTER=after, TRACE=str(trace))
            marker, command = LANES[lane]
            source, split, _ = (ROOT / lane).read_text().rpartition(marker)
            self.assertTrue(split)
            run = subprocess.run(['/bin/bash', '-c', source + '\n' + FIXTURE + command, str(ROOT / lane)],
                                 cwd=project, env=env, text=True, capture_output=True, timeout=12)
            self.assertEqual(trace.read_text().splitlines() if trace.exists() else [], keys, run.stderr)
            self.assertEqual(run.returncode == 0, not lost and not halted, run.stderr)
            for path, data in files.items():
                self.assertEqual((state / path).read_text(), data)
            if halted:
                self.assertEqual(halt.read_text(), 'operator pause')
            elif lost:
                self.assertTrue(halt.exists(), 'lost connection must latch a pause')
                self.assertEqual(halt.read_text(), REASON)
                status = json.loads((state / 'status.json').read_text())
                self.assertEqual(status['phase'], 'waiting_transport')
                self.assertIs(status['active'], False)
                self.assertIs(status['parked'], True)
            else:
                self.assertFalse(halt.exists())

    def test_reconnect_footer_never_receives_input(self):
        for lane in LANES:
            with self.subTest(lane=lane):
                self.exercise(lane, LOST, READY, [])

    def test_disconnect_after_paste_preserves_draft_without_enter(self):
        for lane in LANES:
            with self.subTest(lane=lane):
                self.exercise(lane, READY, LOST, ['-l'])

    def test_existing_operator_pause_wins(self):
        for lane in LANES:
            with self.subTest(lane=lane):
                self.exercise(lane, LOST, LOST, [], halted=True)

    def test_history_alone_is_not_a_disconnect(self):
        for lane in LANES:
            with self.subTest(lane=lane):
                self.exercise(lane, READY, READY, ['-l', 'Enter'], lost=False)

    def test_unavailable_conversation_is_not_a_composer(self):
        for text in ['This conversation is unavailable', 'This conversation is read-only or unavailable',
                     '■ Automatic reconnect timed out while connecting to the server.']:
            with self.subTest(text=text):
                self.exercise('codexc-daily', text, text, [])


if __name__ == '__main__':
    unittest.main()
