#!/usr/bin/env python3
"""Pane-owned provider rollouts must require process-tree evidence."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('ck_pane_rollout', ROOT / 'ck-watcher.py')
WATCHER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(WATCHER)


class PaneRolloutAudit(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='ck-pane-rollout-audit-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.project = self.root / 'project'
        self.project.mkdir()
        self.sessions = self.root / 'sessions'
        self.sessions.mkdir()
        self.first = self.session('first.jsonl')

    def session(self, name):
        path = self.sessions / name
        path.write_text(json.dumps({'type': 'user', 'cwd': str(self.project),
                                    'sessionId': path.stem}) + '\n')
        return path

    def test_pane_without_open_file_proof_does_not_select_unique_old_session(self):
        # A directory's only persisted session may belong to a previous TUI.
        # A current pane owner with no file evidence must not inherit it.
        with patch.object(WATCHER, 'pane_open_files', return_value=[]):
            self.assertEqual(WATCHER.unique_project_rollout(
                self.sessions, self.project, owner='12345'), '')

    def test_pane_selects_its_single_open_session_file(self):
        with patch.object(WATCHER, 'pane_open_files', return_value=[str(self.first)]):
            selected = WATCHER.unique_project_rollout(self.sessions, self.project, owner='12345')
        self.assertEqual(Path(selected).resolve(), self.first.resolve())

    def test_multiple_open_session_files_remain_ambiguous(self):
        second = self.session('second.jsonl')
        with patch.object(WATCHER, 'pane_open_files', return_value=[str(self.first), str(second)]):
            self.assertEqual(WATCHER.unique_project_rollout(
                self.sessions, self.project, owner='12345'), '')

    def test_invalid_path_or_cwd_does_not_hide_the_owned_transcript(self):
        cycle = self.sessions / 'cycle'
        cycle.symlink_to(cycle.name)
        malformed = self.sessions / 'bad.jsonl'
        malformed.write_text(json.dumps({'type': 'user', 'cwd': '/bad\x00path'}) + '\n')
        for bad in (cycle / 'child.jsonl', malformed):
            with self.subTest(path=bad), patch.object(WATCHER, 'pane_open_files',
                                                      return_value=[str(bad), str(self.first)]):
                self.assertEqual(WATCHER.unique_project_rollout(
                    self.sessions, self.project, owner='12345'), str(self.first))

    def test_cyclic_session_directory_cannot_supply_a_rollout(self):
        cycle = self.root / 'cycle'
        cycle.symlink_to(cycle.name)
        with self.subTest(selector='project'):
            self.assertEqual(WATCHER.unique_project_rollout(cycle, self.project), '')
        with self.subTest(selector='managed'), patch.object(
                WATCHER, 'managed_file_record', return_value={'session_id': 'first'}):
            self.assertEqual(WATCHER.managed_file_rollout(
                'pi', cycle, self.project, '%1', '12345', 'a' * 32), '')

    def test_codex_pane_without_open_file_proof_does_not_select_old_session(self):
        codex = self.sessions / 'old.jsonl'
        codex.write_text(json.dumps({'type': 'session_meta', 'payload': {
            'id': 'old', 'cwd': str(self.project), 'source': 'cli'}}) + '\n')
        for owner in ('12345', '', '0', 'invalid'):
            with self.subTest(owner=owner):
                output = io.StringIO()
                with patch.object(WATCHER, 'pane_open_files', return_value=[]), contextlib.redirect_stdout(output):
                    WATCHER.select_codex_rollout([str(self.sessions), str(self.project),
                                                  '--pane-pid', owner])
                self.assertEqual(output.getvalue(), '')

    def test_caller_without_pane_owner_retains_unique_project_lookup(self):
        with patch.object(WATCHER, 'pane_open_files', return_value=[]):
            selected = WATCHER.unique_project_rollout(self.sessions, self.project)
        self.assertEqual(Path(selected).resolve(), self.first.resolve())


if __name__ == '__main__':
    unittest.main(verbosity=2)
