#!/usr/bin/env python3
"""Session safety: use the actual cleanup/selectors in isolated SQLite/HOME worlds."""
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import sqlite3
import signal
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def connect(path):
    with closing(sqlite3.connect(path)) as db:
        with db:
            yield db


class SessionSafetyAudit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='ck-session-safety-')
        self.world = Path(self.tmp.name).resolve()
        self.home = self.world / 'home'
        self.project = self.world / 'project'
        self.project.mkdir()
        (self.home / '.codingkeeper').mkdir(parents=True)
        self.db = self.home / '.zcode/cli/db/db.sqlite'
        self.tasks = self.home / '.zcode/v2/tasks-index.sqlite'
        self.db.parent.mkdir(parents=True)
        self.tasks.parent.mkdir(parents=True)
        with connect(self.db) as db:
            db.executescript('''
                PRAGMA foreign_keys=ON;
                CREATE TABLE session (id TEXT PRIMARY KEY, title TEXT, time_updated INTEGER,
                                      directory TEXT, path TEXT);
                CREATE TABLE message (id TEXT PRIMARY KEY, session_id TEXT REFERENCES session(id) ON DELETE CASCADE);
                CREATE TABLE part (id TEXT PRIMARY KEY, message_id TEXT REFERENCES message(id) ON DELETE CASCADE);
                CREATE TABLE session_entry (id TEXT PRIMARY KEY, session_id TEXT REFERENCES session(id) ON DELETE CASCADE);
                CREATE TABLE model_usage (id TEXT PRIMARY KEY, session_id TEXT REFERENCES session(id) ON DELETE CASCADE);
            ''')
        with connect(self.tasks) as db:
            db.execute('CREATE TABLE tasks (task_id TEXT PRIMARY KEY, title TEXT, updated_at INTEGER)')
        self.env = dict(os.environ, HOME=str(self.home), ZCODE_SESSION_DB=str(self.db),
                        ZCODE_TASKS_DB=str(self.tasks), CODEXC_FLEET_TEMP_FILTER='0',
                        CODEXC_NOTIFY='0', CODEXC_BANNER='0', CODEXC_ACTIVE_WINDOW='')

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, sid, title='ordinary', children=False):
        old = int((time.time() - 7200) * 1000)
        with connect(self.db) as db:
            db.execute('INSERT INTO session VALUES (?,?,?,?,?)',
                       (sid, title, old, str(self.project), str(self.project)))
            if children:
                db.execute('INSERT INTO message VALUES (?,?)', ('m_' + sid, sid))
                db.execute('INSERT INTO part VALUES (?,?)', ('p_' + sid, 'm_' + sid))
                for name in ('session_entry', 'model_usage'):
                    db.execute('INSERT INTO ' + name + ' VALUES (?,?)', ('e_' + sid, sid))
        with connect(self.tasks) as db:
            db.execute('INSERT INTO tasks VALUES (?,?,?)', (sid, title, old))

    def ids(self):
        with connect(self.db) as db:
            sessions = {row[0] for row in db.execute('SELECT id FROM session')}
        with connect(self.tasks) as db:
            tasks = {row[0] for row in db.execute('SELECT task_id FROM tasks')}
        return sessions, tasks

    def sweep(self):
        source = (ROOT / 'burn-watch.sh').read_text().split('\ncase "${1:-}" in')[0]
        return subprocess.run(['/bin/bash', '-c', source + '\ncleanup_probe_sessions',
                               str(ROOT / 'burn-watch.sh')], cwd=self.project, env=self.env,
                              capture_output=True, text=True, timeout=15)

    def review_cleanup(self, raw):
        source = "import runpy,sys; runpy.run_path(sys.argv[1])['drop_session_rows'](sys.argv[2].encode())"
        return subprocess.run([sys.executable, '-c', source, str(ROOT / 'codexc-review-leaf'),
                               json.dumps(raw)], cwd=self.project, env=self.env,
                              capture_output=True, text=True, timeout=15)

    def test_sweep_never_deletes_unowned_sessions_by_title(self):
        for number, title in enumerate(('replyOK', 'Reply with exactly: OK',
                                       'Review the single leaf normally', '你是独立开发者，分析架构',
                                       '[codexc-headless] my useful conversation', 'neutral')):
            self.add('sess_manual_' + str(number), title)
        before = self.ids()
        result = self.sweep()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.ids(), before, 'titles cannot prove ownership or permission to delete')

    def test_auto_init_live_and_retry_sessions_are_preserved(self):
        state = self.project / '.codingkeeper'
        state.mkdir()
        (state / 'queue.md').write_text('## ready\n')
        (state / 'gate.sh').write_text('#!/bin/bash\nexit 0\n')
        # Auto-init intentionally has no review-leaf.sh; also protect all title branches.
        for suffix, sid, title in (('', 'sess_live', '[codexc-headless] live'),
                                   ('.retry', 'sess_retry', '你是独立研究员，请保留')):
            (state / ('zcode-session-id' + suffix)).write_text(sid + '\n')
            self.add(sid, title)
        (self.home / '.codingkeeper/projects').write_text(str(self.project) + '\n')
        before = self.ids()
        result = self.sweep()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.ids(), before)

    def test_review_cleanup_cascades_through_children_and_sidebar(self):
        self.add('sess_review', 'Review the single leaf', children=True)
        result = self.review_cleanup({'sessionId': 'sess_review', 'response': 'BUGS: 0'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.ids(), (set(), set()))
        with connect(self.db) as db:
            for table in ('message', 'part', 'session_entry', 'model_usage'):
                self.assertEqual(db.execute('SELECT COUNT(*) FROM ' + table).fetchone()[0], 0, table)
            self.assertEqual(db.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_cleanup_removes_native_input_history_without_touching_other_inputs(self):
        self.add('sess_owned', children=True)
        self.add('sess_other')
        with connect(self.db) as db:
            # Native ZCode keeps input_history without a session foreign key.
            db.execute('CREATE TABLE input_history (id TEXT PRIMARY KEY, session_id TEXT, text TEXT)')
            db.executemany('INSERT INTO input_history VALUES (?,?,?)', (
                ('owned', 'sess_owned', 'same prompt'),
                ('other', 'sess_other', 'same prompt'),
                ('project', None, 'same prompt')))
        result = self.review_cleanup({'sessionId': 'sess_owned', 'response': 'BUGS: 0'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.ids(), ({'sess_other'}, {'sess_other'}))
        with connect(self.db) as db:
            self.assertEqual(set(db.execute('SELECT id FROM input_history')), {('other',), ('project',)})

    def test_cleanup_removes_all_runtime_presence_owners_for_exact_session(self):
        self.add('sess_owned', children=True)
        self.add('sess_other')
        with connect(self.db) as db:
            # Native desktop runtimes have a composite key and no session FK.
            db.execute('CREATE TABLE session_runtime_presence '
                       '(session_id TEXT, owner_id TEXT, process_id INTEGER, PRIMARY KEY(session_id, owner_id))')
            db.executemany('INSERT INTO session_runtime_presence VALUES (?,?,?)', (
                ('sess_owned', 'desktop', 123), ('sess_owned', 'second-owner', 456),
                ('sess_other', 'desktop', 123)))
        result = self.review_cleanup({'sessionId': 'sess_owned'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.ids(), ({'sess_other'}, {'sess_other'}))
        with connect(self.db) as db:
            self.assertEqual(db.execute('SELECT * FROM session_runtime_presence').fetchall(),
                             [('sess_other', 'desktop', 123)])

    def test_runtime_presence_schema_error_rolls_back_both_stores_and_can_retry(self):
        self.add('sess_owned', children=True)
        with connect(self.db) as db:
            db.execute('CREATE TABLE session_runtime_presence (owner_id TEXT)')
            db.execute('INSERT INTO session_runtime_presence VALUES (?)', ('desktop',))
        result = self.review_cleanup({'sessionId': 'sess_owned'})
        self.assertIn('cleanup', result.stderr.lower())
        self.assertEqual(self.ids(), ({'sess_owned'}, {'sess_owned'}))
        with connect(self.db) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM message').fetchone()[0], 1)
            db.execute('ALTER TABLE session_runtime_presence ADD COLUMN session_id TEXT')
            db.execute('UPDATE session_runtime_presence SET session_id=?', ('sess_owned',))
        self.assertTrue(list((self.home / '.codingkeeper/zcode-cleanup').glob('*.json')))
        result = self.sweep()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.ids(), (set(), set()))
        with connect(self.db) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM session_runtime_presence').fetchone()[0], 0)
        self.assertFalse(list((self.home / '.codingkeeper/zcode-cleanup').glob('*.json')))

    def test_cleanup_removes_sidebar_memberships_and_admission_for_exact_task(self):
        self.add('sess_owned')
        self.add('sess_other')
        with connect(self.tasks) as db:
            # Both native projection tables lack a tasks foreign key.
            for table in ('task_group_members', 'task_group_admissions'):
                db.execute('CREATE TABLE ' + table + ' (workspace_key TEXT, task_id TEXT)')
                db.executemany('INSERT INTO ' + table + ' VALUES (?,?)', (
                    ('one', 'sess_owned'), ('two', 'sess_owned'), ('one', 'sess_other')))
        result = self.review_cleanup({'sessionId': 'sess_owned', 'response': 'BUGS: 0'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.ids(), ({'sess_other'}, {'sess_other'}))
        with connect(self.tasks) as db:
            for table in ('task_group_members', 'task_group_admissions'):
                self.assertEqual(list(db.execute('SELECT task_id FROM ' + table)), [('sess_other',)], table)

    def test_cleanup_removes_exact_session_creation_commands_across_workspaces(self):
        self.add('sess_owned', children=True)
        self.add('sess_other', children=True)
        with connect(self.tasks) as db:
            # Native idempotency mappings have no tasks/session foreign key.
            db.execute('CREATE TABLE session_creation_commands ('
                       'workspace_key TEXT, client_id TEXT, command_id TEXT, session_id TEXT, '
                       'PRIMARY KEY (workspace_key, client_id, command_id))')
            db.executemany('INSERT INTO session_creation_commands VALUES (?,?,?,?)', (
                ('one', 'desktop', 'create-owned', 'sess_owned'),
                ('two', 'desktop', 'create-owned', 'sess_owned'),
                ('one', 'desktop', 'create-other', 'sess_other')))
        result = self.review_cleanup({'sessionId': 'sess_owned'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.ids(), ({'sess_other'}, {'sess_other'}))
        with connect(self.tasks) as db:
            self.assertEqual(list(db.execute('SELECT session_id FROM session_creation_commands')),
                             [('sess_other',)])
        with connect(self.db) as db:
            self.assertEqual(list(db.execute('SELECT session_id FROM message')), [('sess_other',)])

    def test_cleanup_reclaims_sidebar_only_deferred_draft_and_creation_command(self):
        self.add('sess_other', children=True)
        with connect(self.tasks) as db:
            # New-task UI allocates a sidebar ID before the first persisted turn.
            db.execute('INSERT INTO tasks VALUES (?,?,?)', ('sess_draft', '', 0))
            db.execute('CREATE TABLE session_creation_commands (session_id TEXT, command_id TEXT)')
            db.executemany('INSERT INTO session_creation_commands VALUES (?,?)', (
                ('sess_draft', 'draft-command'), ('sess_other', 'other-command')))
        self.assertEqual(self.ids(), ({'sess_other'}, {'sess_other', 'sess_draft'}))
        result = self.review_cleanup({'sessionId': 'sess_draft'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.ids(), ({'sess_other'}, {'sess_other'}))
        with connect(self.tasks) as db:
            self.assertEqual(list(db.execute('SELECT session_id FROM session_creation_commands')),
                             [('sess_other',)])
        self.assertFalse(list((self.home / '.codingkeeper/zcode-cleanup').glob('*.json')))

    def test_creation_command_schema_error_preserves_both_stores_then_retries(self):
        self.add('sess_owned', children=True)
        with connect(self.db) as db:
            db.execute('CREATE TABLE input_history (session_id TEXT)')
            db.execute('INSERT INTO input_history VALUES (?)', ('sess_owned',))
        with connect(self.tasks) as db:
            db.execute('CREATE TABLE session_creation_commands (unexpected TEXT)')
            db.execute('INSERT INTO session_creation_commands VALUES (?)', ('keep',))
        result = self.review_cleanup({'sessionId': 'sess_owned'})
        self.assertIn('cleanup', result.stderr.lower())
        self.assertEqual(self.ids(), ({'sess_owned'}, {'sess_owned'}))
        with connect(self.db) as db:
            self.assertEqual(list(db.execute('SELECT session_id FROM message')), [('sess_owned',)])
            self.assertEqual(list(db.execute('SELECT session_id FROM input_history')), [('sess_owned',)])
        self.assertTrue(list((self.home / '.codingkeeper/zcode-cleanup').glob('*.json')))
        with connect(self.tasks) as db:
            db.execute('ALTER TABLE session_creation_commands ADD COLUMN session_id TEXT')
            db.execute('UPDATE session_creation_commands SET session_id=?', ('sess_owned',))
        result = self.sweep()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.ids(), (set(), set()))
        with connect(self.tasks) as db:
            self.assertEqual(list(db.execute('SELECT * FROM session_creation_commands')), [])
        self.assertFalse(list((self.home / '.codingkeeper/zcode-cleanup').glob('*.json')))

    def test_derived_schema_error_rolls_back_both_stores_and_remains_retryable(self):
        self.add('sess_owned', children=True)
        with connect(self.db) as db:
            db.execute('CREATE TABLE input_history (id TEXT PRIMARY KEY, session_id TEXT)')
            db.execute('INSERT INTO input_history VALUES (?,?)', ('owned', 'sess_owned'))
        with connect(self.tasks) as db:
            db.execute('CREATE TABLE task_group_members (unexpected TEXT)')
        result = self.review_cleanup({'sessionId': 'sess_owned', 'response': 'BUGS: 0'})
        self.assertIn('cleanup', result.stderr.lower())
        self.assertEqual(self.ids(), ({'sess_owned'}, {'sess_owned'}))
        with connect(self.db) as db:
            self.assertEqual(list(db.execute('SELECT id FROM input_history')), [('owned',)])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM message').fetchone()[0], 1)
        self.assertTrue(list((self.home / '.codingkeeper/zcode-cleanup').glob('*.json')))
        with connect(self.tasks) as db:
            db.execute('ALTER TABLE task_group_members ADD COLUMN task_id TEXT')
        result = self.sweep()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.ids(), (set(), set()))
        with connect(self.db) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM input_history').fetchone()[0], 0)
        self.assertFalse(list((self.home / '.codingkeeper/zcode-cleanup').glob('*.json')))

    def test_sidebar_lock_preserves_both_databases_then_retries(self):
        self.add('sess_pending', 'Review the single leaf')
        before = self.ids()
        with connect(self.tasks) as lock:
            lock.execute('BEGIN EXCLUSIVE')
            result = self.review_cleanup({'sessionId': 'sess_pending', 'response': 'BUGS: 0'})
            # Read the unlocked CLI while the sidebar is locked.
            with connect(self.db) as db:
                self.assertEqual({row[0] for row in db.execute('SELECT id FROM session')}, before[0])
            self.assertIn('cleanup', result.stderr.lower(), 'failure must be visible, not swallowed')
        self.assertEqual(self.ids(), before)
        result = self.sweep()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.ids(), (set(), set()), 'owned failed cleanup must retry idempotently')

    def test_daily_does_not_nudge_completed_parent_for_failed_child(self):
        sessions = self.home / '.codex/sessions'
        sessions.mkdir(parents=True)
        now = time.time()
        for name, origin, end, age in (
                ('parent', 'cli', 'task_complete', 10),
                ('child', {'subagent': {'thread_spawn': {'parent_thread_id': 'parent'}}}, 'turn_aborted', 0)):
            path = sessions / (name + '.jsonl')
            path.write_text(json.dumps({'type': 'session_meta', 'payload': {
                'id': name, 'cwd': str(self.project), 'source': origin}}) + '\n' +
                json.dumps({'type': 'event_msg', 'payload': {'type': end}}) + '\n')
            os.utime(path, (now - age, now - age))
        source = (ROOT / 'codexc-daily').read_text().split('\ncase "${1:-run}" in')[0]
        body = r'''
log() { :; }; notify() { :; }; ck_run_check() { return 0; }
resolve_session_name() { printf audit; }
send_text() { printf 'UNEXPECTED_SEND'; }
tmux() {
 case "$1" in
  has-session) return 0 ;;
  display-message) case "$*" in
   *session_path*|*pane_current_path*) printf '%s' "$PWD" ;;
   *pane_current_command*) printf codex ;; *pane_id*) printf '%%1' ;;
  esac ;;
  show-options) printf codex ;; capture-pane) : ;; *) return 1 ;;
 esac
}
run_now
'''
        env = dict(self.env, CODEX_HOME=str(self.home / '.codex'), CODEXC_DAILY_IDLE='0')
        result = subprocess.run(['/bin/bash', '-c', source + body, str(ROOT / 'codexc-daily')],
                                cwd=self.project, env=env, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('UNEXPECTED_SEND', result.stdout)

    def test_same_project_multiple_sessions_are_not_selected_by_mtime(self):
        source = (ROOT / 'codexc-loop').read_text().rsplit('# ---- dispatch', 1)[0]
        for tool in ('claude', 'pi', 'opencode'):
            with self.subTest(tool=tool):
                data = self.world / tool
                data.mkdir()
                if tool == 'opencode':
                    with connect(data / 'opencode.db') as db:
                        db.execute('CREATE TABLE session_v2 (id TEXT, directory TEXT, time_updated INTEGER)')
                        db.executemany('INSERT INTO session_v2 VALUES (?,?,?)',
                                       [('pane_a', str(self.project), 1), ('pane_b', str(self.project), 2)])
                else:
                    munged = str(self.project).replace('/', '-').replace('.', '-') if tool == 'claude' else '-' + str(self.project).replace('/', '-') + '-'
                    folder = data / ('projects' if tool == 'claude' else 'sessions') / munged
                    folder.mkdir(parents=True)
                    for sid in ('pane-a', 'pane-b'):
                        (folder / (sid + '.jsonl')).write_text('{}\n')
                env = dict(self.env, CODEXC_TOOL=tool, CLAUDE_CONFIG_DIR=str(data),
                           PI_DIR=str(data), PI_CODING_AGENT_DIR=str(data), OPENCODE_DATA_DIR=str(data), CODEXC_LOOP_ROLLOUT='')
                body = '\ntmux() { case "$*" in *pane_current_path*) printf "%s" "$PWD" ;; esac; }\nfind_rollout %1\n'
                result = subprocess.run(['/bin/bash', '-c', source + body, str(ROOT / 'codexc-loop')],
                                        cwd=self.project, env=env, capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), '', 'cwd/mtime cannot identify a pane')


    def test_daily_cold_start_resumes_the_selected_id_not_last(self):
        sessions = self.home / '.codex/sessions'
        sessions.mkdir(parents=True)
        path = sessions / 'chosen.jsonl'
        path.write_text(json.dumps({'type': 'session_meta', 'payload': {
            'id': 'selected-main', 'cwd': str(self.project), 'source': 'cli'}}) + '\n' +
            json.dumps({'type': 'event_msg', 'payload': {'type': 'turn_aborted'}}) + '\n')
        source = (ROOT / 'codexc-daily').read_text().split('\ncase "${1:-run}" in')[0]
        body = r'''
log() { :; }; notify() { :; }; ck_run_check() { return 0; }
resolve_session_name() { printf audit; }; codex() { :; }
tmux() { case "$1" in has-session) return 1 ;; new-session) printf '%s' "$*" ;; *) return 1 ;; esac; }
run_now
'''
        env = dict(self.env, CODEX_HOME=str(self.home / '.codex'), CODEXC_DAILY_IDLE='0')
        result = subprocess.run(['/bin/bash', '-c', source + body, str(ROOT / 'codexc-daily')],
                                cwd=self.project, env=env, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('resume selected-main', result.stdout)
        self.assertNotIn('--last', result.stdout)

    def test_review_cleanup_preserves_active_id_until_pointer_removed(self):
        self.add('sess_live', '你是独立研究员', children=True)
        with connect(self.db) as db:
            db.execute('CREATE TABLE session_runtime_presence (session_id TEXT, owner_id TEXT)')
            db.execute('INSERT INTO session_runtime_presence VALUES (?,?)', ('sess_live', 'desktop'))
        state = self.project / '.codingkeeper'
        state.mkdir()
        (state / 'zcode-session-id.retry').write_text('sess_live\n')
        before = self.ids()
        result = self.review_cleanup({'sessionId': 'sess_live'})
        self.assertEqual(self.ids(), before)
        self.assertIn('active/retry', result.stderr)
        with connect(self.db) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM session_runtime_presence').fetchone()[0], 1)
        (state / 'zcode-session-id.retry').unlink()
        result = self.sweep()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.ids(), (set(), set()))
        with connect(self.db) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM session_runtime_presence').fetchone()[0], 0)

    def test_missing_sidebar_is_not_created_and_request_remains_retryable(self):
        self.add('sess_missing')
        self.tasks.unlink()
        result = self.review_cleanup({'sessionId': 'sess_missing'})
        self.assertIn('cleanup', result.stderr.lower())
        self.assertFalse(self.tasks.exists(), 'cleanup must not create a nonexistent production DB')
        with connect(self.db) as db:
            self.assertEqual(db.execute('SELECT id FROM session').fetchall(), [('sess_missing',)])
        with connect(self.tasks) as db:
            db.execute('CREATE TABLE tasks (task_id TEXT PRIMARY KEY, title TEXT, updated_at INTEGER)')
            db.execute("INSERT INTO tasks VALUES ('sess_missing','ordinary',0)")
        result = self.sweep()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.ids(), (set(), set()))

    def test_bad_or_conflicting_root_ids_never_delete_anything(self):
        self.add('sess_root')
        self.add('sess_tool')
        before = self.ids()
        for output in ({'sessionId': "sess_x';DELETE FROM session;--"},
                       {'sessionId': ['sess_root']}):
            with self.subTest(output=output):
                result = self.review_cleanup(output)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.ids(), before)
                self.assertIn('cleanup', result.stderr.lower())
        raw = '\n'.join(json.dumps(item) for item in (
            {'type': 'turn.started', 'sessionId': 'sess_root'},
            {'type': 'result', 'sessionId': 'sess_tool'}))
        command = "import runpy,sys; runpy.run_path(sys.argv[1])['drop_session_rows'](sys.argv[2].encode())"
        result = subprocess.run([sys.executable, '-c', command, str(ROOT / 'codexc-review-leaf'), raw],
                                cwd=self.project, env=self.env, capture_output=True, text=True, timeout=15)
        self.assertEqual(self.ids(), before)
        self.assertIn('conflicting', result.stderr.lower())

    def test_tool_event_id_is_not_a_disposable_root(self):
        self.add('sess_root', children=True)
        self.add('sess_tool', children=True)
        raw = '\n'.join(json.dumps(item) for item in (
            {'type': 'turn.started', 'sessionId': 'sess_root'},
            {'type': 'tool.started', 'sessionId': 'sess_tool'},
            {'type': 'result', 'sessionId': 'sess_root', 'response': 'BUGS: 0'}))
        command = "import runpy,sys; runpy.run_path(sys.argv[1])['drop_session_rows'](sys.argv[2].encode())"
        result = subprocess.run([sys.executable, '-c', command, str(ROOT / 'codexc-review-leaf'), raw],
                                cwd=self.project, env=self.env, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.ids(), ({'sess_tool'}, {'sess_tool'}))
        self.assertEqual(self.sweep().returncode, 0)
        self.assertEqual(self.ids(), ({'sess_tool'}, {'sess_tool'}))


    def test_pane_open_file_binds_its_rollout_despite_newer_sibling(self):
        # Real file descriptors + real lsof, but no real Agent or tmux service.
        source = (ROOT / 'codexc-loop').read_text().rsplit('# ---- dispatch', 1)[0]
        for tool in ('codex', 'claude', 'pi'):
            with self.subTest(tool=tool):
                data = self.world / ('open-' + tool)
                data.mkdir()
                if tool == 'codex':
                    folder = data / 'sessions'
                else:
                    munged = str(self.project).replace('/', '-').replace('.', '-') if tool == 'claude' else '-' + str(self.project).replace('/', '-') + '-'
                    folder = data / ('projects' if tool == 'claude' else 'sessions') / munged
                folder.mkdir(parents=True)
                a, b = folder / 'pane-a.jsonl', folder / 'pane-b.jsonl'
                for path in (a, b):
                    path.write_text(json.dumps({'type': 'session_meta', 'payload': {
                        'cwd': str(self.project), 'source': 'cli'}}) + '\n' if tool == 'codex' else '{}\n')
                os.utime(a, (100, 100)); os.utime(b, (200, 200))
                env = dict(self.env, CODEXC_TOOL=tool, CODEX_HOME=str(data),
                           CLAUDE_CONFIG_DIR=str(data), PI_DIR=str(data), PI_CODING_AGENT_DIR=str(data),
                           CODEXC_LOOP_ROLLOUT='', AUDIT_OWNER=str(os.getpid()))
                body = r'''
tmux() { case "$*" in *pane_current_path*) printf '%s' "$PWD" ;; *pane_pid*) printf '%s' "$AUDIT_OWNER" ;; esac; }
find_rollout %1
'''
                with a.open('rb'):
                    result = subprocess.run(['/bin/bash', '-c', source + body, str(ROOT / 'codexc-loop')],
                                            cwd=self.project, env=env, capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), str(a))


    def test_disposable_capture_is_recorded_while_live_and_reclaimed_after_crash(self):
        self.add('sess_interrupted', children=True)
        output, error = self.world / 'capture.out', self.world / 'capture.err'
        code = "import json,time; print(json.dumps({'type':'turn.started','sessionId':'sess_interrupted'}), flush=True); time.sleep(300)"
        env = dict(self.env)
        command = [sys.executable, str(ROOT / 'ck-zcode-session.py'), 'capture-disposable',
                   'review', str(output), str(error),
                   sys.executable, '-u', '-c', code]
        process = subprocess.Popen(command, cwd=self.project, env=env, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            deadline = time.monotonic() + 5
            pending = self.home / '.codingkeeper/zcode-cleanup'
            while time.monotonic() < deadline and not list(pending.glob('*.json')):
                time.sleep(.025)
            self.assertTrue(list(pending.glob('*.json')), 'ownership must survive a killed reviewer, not only clean exits')
            self.assertNotEqual(self.sweep().returncode, 0, 'a running disposable CLI must not be reaped')
            self.assertEqual(self.ids(), ({'sess_interrupted'}, {'sess_interrupted'}))
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=5)
        result = self.sweep()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.ids(), (set(), set()))
        self.assertFalse((self.world / 'not-a-worker-session.retry').exists())


    def test_sidebar_schema_error_rolls_back_and_can_retry(self):
        self.add('sess_schema', children=True)
        with connect(self.tasks) as db:
            db.execute('ALTER TABLE tasks RENAME TO saved_tasks')
            db.execute('CREATE TABLE tasks (unexpected TEXT)')
        result = self.review_cleanup({'sessionId': 'sess_schema'})
        self.assertIn('cleanup', result.stderr.lower())
        with connect(self.db) as db:
            self.assertEqual(db.execute('SELECT id FROM session').fetchall(), [('sess_schema',)])
            self.assertEqual(db.execute('SELECT COUNT(*) FROM message').fetchone()[0], 1)
        with connect(self.tasks) as db:
            db.execute('DROP TABLE tasks')
            db.execute('ALTER TABLE saved_tasks RENAME TO tasks')
        self.assertEqual(self.sweep().returncode, 0)
        self.assertEqual(self.ids(), (set(), set()))

    def test_pending_retry_reconciles_a_partially_committed_cleanup(self):
        self.add('sess_reconcile', children=True)
        # WAL databases do not promise a single power-loss commit across files.
        for path in (self.db, self.tasks):
            with connect(path) as db:
                self.assertEqual(db.execute('PRAGMA journal_mode=WAL').fetchone()[0], 'wal')
        with connect(self.tasks) as lock:
            lock.execute('BEGIN IMMEDIATE')
            result = self.review_cleanup({'sessionId': 'sess_reconcile'})
            self.assertIn('cleanup', result.stderr.lower())
        # Simulate the durable CLI commit surviving while the sidebar did not.
        with connect(self.db) as db:
            db.execute('PRAGMA foreign_keys=ON')
            db.execute("DELETE FROM session WHERE id='sess_reconcile'")
        self.assertEqual(self.ids(), (set(), {'sess_reconcile'}))
        result = self.sweep()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.ids(), (set(), set()))
        self.assertEqual(self.sweep().returncode, 0, 'retry after a commit must be idempotent')

    def test_linked_or_malformed_cleanup_request_fails_closed(self):
        self.add('sess_private')
        before = self.ids()
        pending = self.home / '.codingkeeper/zcode-cleanup'
        pending.mkdir()
        target = self.world / 'keep.json'
        target.write_text(json.dumps({'id': 'sess_private'}))
        (pending / 'linked.json').symlink_to(target)
        (pending / 'broken.json').write_text('{broken')
        result = self.sweep()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('cleanup', result.stderr.lower())
        self.assertEqual(self.ids(), before)
        self.assertEqual(target.read_text(), json.dumps({'id': 'sess_private'}))


    def test_disposable_process_generation_is_timezone_independent(self):
        import runpy
        from unittest.mock import patch
        helper = runpy.run_path(str(ROOT / 'ck-zcode-cleanup.py'))
        births = []
        for zone in ('Pacific/Honolulu', 'Asia/Shanghai'):
            with patch.dict(os.environ, TZ=zone):
                births.append(helper['process_birth'](os.getpid()))
        self.assertTrue(births[0])
        self.assertEqual(births[0], births[1], 'a different launchd TZ must not make a live owner look reused/dead')


    def test_review_records_ownership_before_a_supervisor_crash(self):
        self.add('sess_review_crash', children=True)
        binaries = self.world / 'bin'
        binaries.mkdir()
        node = binaries / 'node'
        node.write_text('#!' + sys.executable + '\n' +
                        "import json,time\nprint(json.dumps({'type':'turn.started','sessionId':'sess_review_crash'}), flush=True)\ntime.sleep(300)\n")
        node.chmod(0o755)
        cjs = self.world / 'fake.cjs'
        cjs.touch()
        env = dict(self.env, ZCODE_CJS=str(cjs), PATH=str(binaries) + os.pathsep + os.environ['PATH'])
        script = "import runpy,sys; from pathlib import Path; runpy.run_path(sys.argv[1])['run_cli']('zcode','private review',Path.cwd())"
        process = subprocess.Popen([sys.executable, '-c', script, str(ROOT / 'codexc-review-leaf')],
                                   cwd=self.project, env=env, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, start_new_session=True)
        try:
            pending = self.home / '.codingkeeper/zcode-cleanup'
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and not list(pending.glob('*.json')):
                time.sleep(.025)
            self.assertTrue(list(pending.glob('*.json')), 'review must record ownership before it returns')
            self.assertNotEqual(self.sweep().returncode, 0)
            self.assertEqual(self.ids(), ({'sess_review_crash'}, {'sess_review_crash'}))
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=5)
        result = self.sweep()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.ids(), (set(), set()))

    def test_daily_has_no_selection_for_child_only_or_ambiguous_mains(self):
        sessions = self.home / '.codex/sessions'
        sessions.mkdir(parents=True)
        source = (ROOT / 'codexc-daily').read_text().split('\ncase "${1:-run}" in')[0]
        env = dict(self.env, CODEX_HOME=str(self.home / '.codex'), CODEXC_DAILY_IDLE='0')
        def write(name, origin):
            (sessions / (name + '.jsonl')).write_text(json.dumps({'type': 'session_meta', 'payload': {
                'id': name, 'cwd': str(self.project), 'source': origin}}) + '\n')
        write('child', 'subagent-review')
        for situation in ('child only', 'two mains'):
            with self.subTest(situation=situation):
                if situation == 'two mains':
                    write('parent-a', 'cli'); write('parent-b', 'vscode')
                result = subprocess.run(['/bin/bash', '-c', source + '\nlatest_rollout', str(ROOT / 'codexc-daily')],
                                        cwd=self.project, env=env, capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), '')


if __name__ == '__main__':
    unittest.main()
