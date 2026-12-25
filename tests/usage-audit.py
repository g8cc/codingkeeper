#!/usr/bin/env python3
"""Usage ledger and project-budget contract; no provider or model calls."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


class UsageAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = ROOT / 'ck-usage.py'
        if not path.is_file():
            raise AssertionError('ck-usage.py is missing')
        spec = importlib.util.spec_from_file_location('ck_usage_audit', path)
        cls.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.m)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='ck-usage-audit-')
        self.project = Path(self.tmp.name) / 'project'
        (self.project / '.codingkeeper').mkdir(parents=True)
        self.env = dict(os.environ, HOME=str(Path(self.tmp.name) / 'home'))
        self.output = self.project / '.codingkeeper/out'
        self.output.write_text('')

    def tearDown(self):
        self.tmp.cleanup()

    def write_budget(self, **values):
        (self.project / '.codingkeeper/usage-budget.json').write_text(json.dumps(values))

    def test_begin_finish_records_project_leaf_phase_and_known_usage(self):
        self.write_budget(max_requests=4, max_input_tokens=1000, max_output_tokens=1000,
                          max_cost_micros=5000, max_concurrent=2)
        self.output.write_text('''worker output\nCK_USAGE_INPUT_TOKENS: 120\nCK_USAGE_OUTPUT_TOKENS: 30\nCK_USAGE_COST_MICROS: 700\n''')
        token = self.m.begin(self.project, 'worker', 'zcode', 'leaf-1', 'task with secret')
        self.assertTrue(token)
        self.m.finish(token, self.output, 'success', 0)
        row = json.loads((self.project / '.codingkeeper/usage.jsonl').read_text().splitlines()[0])
        self.assertEqual(row['phase'], 'worker')
        self.assertEqual(row['tool'], 'zcode')
        self.assertEqual(row['leaf_id'], 'leaf-1')
        self.assertEqual(row['input_tokens'], 120)
        self.assertEqual(row['output_tokens'], 30)
        self.assertEqual(row['cost_micros'], 700)
        self.assertEqual(row['cost_status'], 'known')
        self.assertNotIn('secret', row)

    def test_unknown_cost_is_explicit_and_not_zero(self):
        self.write_budget(max_requests=2, max_unknown_cost_requests=1)
        token = self.m.begin(self.project, 'review', 'claude', 'leaf-2', 'review prompt')
        self.m.finish(token, self.output, 'failed', 7)
        row = json.loads((self.project / '.codingkeeper/usage.jsonl').read_text().splitlines()[0])
        self.assertIsNone(row['input_tokens'])
        self.assertIsNone(row['output_tokens'])
        self.assertIsNone(row['cost_micros'])
        self.assertEqual(row['cost_status'], 'unknown')
        self.assertEqual(row['status'], 'failed')

    def test_begin_enforces_request_concurrency_and_budget_without_guessing_tokens(self):
        self.write_budget(max_requests=1, max_concurrent=1, max_unknown_cost_requests=1)
        token = self.m.begin(self.project, 'repair', 'codex', 'leaf-3', 'repair')
        with self.assertRaises(self.m.BudgetExceeded):
            self.m.begin(self.project, 'repair', 'codex', 'leaf-3', 'repair again')
        self.m.finish(token, self.output, 'success', 0)
        with self.assertRaises(self.m.BudgetExceeded):
            self.m.begin(self.project, 'repair', 'codex', 'leaf-3', 'third')

    def test_concurrent_attempt_files_are_recovered_and_finish_is_idempotent(self):
        self.write_budget(max_requests=3, max_concurrent=2, max_unknown_cost_requests=2)
        token = self.m.begin(self.project, 'worker', 'pi', 'leaf-4', 'x')
        self.assertTrue(Path(token).is_file())
        self.m.finish(token, self.output, 'timeout', 124)
        self.m.finish(token, self.output, 'timeout', 124)
        rows = (self.project / '.codingkeeper/usage.jsonl').read_text().splitlines()
        self.assertEqual(len(rows), 1)
        self.assertFalse(Path(token).exists())

    def test_retried_finish_returns_its_own_row_after_another_attempt_finishes(self):
        first = self.m.begin(self.project, 'worker', 'pi', 'first', 'first')
        second = self.m.begin(self.project, 'review', 'codex', 'second', 'second')
        first_record = Path(first).read_bytes()
        self.m.finish(first, self.output, 'success', 0)
        self.m.finish(second, self.output, 'failed', 9)
        # Simulate a crash after the durable ledger append but before pending
        # attempt unlink; the idempotent locked branch must return the match.
        Path(first).write_bytes(first_record)
        duplicate = self.m.finish(first, self.output, 'success', 0)
        self.assertEqual((duplicate['leaf_id'], duplicate['status']), ('first', 'success'))

    def dead_attempt(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / 'ck-usage.py'), 'begin', '--project', str(self.project),
             '--phase', 'worker', '--tool', 'codex', '--leaf-id', 'interrupted-leaf'],
            env=self.env, capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        return Path(result.stdout.strip())

    def test_crashed_attempt_is_charged_unknown_before_a_new_budget_reservation(self):
        self.write_budget(max_requests=1, max_unknown_cost_requests=1)
        pending = self.dead_attempt()
        with self.assertRaises(self.m.BudgetExceeded):
            self.m.begin(self.project, 'worker', 'codex', 'next-leaf')
        rows = [json.loads(line) for line in
                (self.project / '.codingkeeper/usage.jsonl').read_text().splitlines()]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['token'], pending.name)
        self.assertEqual(rows[0]['usage_status'], 'interrupted')
        self.assertEqual(rows[0]['cost_status'], 'unknown')
        self.assertIsNone(rows[0]['input_tokens'])
        self.assertFalse(pending.exists())

    def test_summary_recovers_dead_reservations_once_and_drops_already_finished_pending(self):
        pending = self.dead_attempt()
        stale_record = pending.read_bytes()
        first = self.m.summary(self.project)
        self.assertEqual((first['requests'], first['active'], first['unknown_cost_requests']),
                         (1, 0, 1))
        pending.write_bytes(stale_record)
        self.assertEqual(self.m.summary(self.project), first)
        self.assertFalse(pending.exists())

    def test_failed_crash_recovery_write_preserves_pending_reservation(self):
        pending = self.dead_attempt()
        with mock.patch.object(self.m, 'save_rows', side_effect=OSError('full disk')):
            with self.assertRaises(OSError):
                self.m.summary(self.project)
        self.assertTrue(pending.is_file(), 'pending charge disappeared before durable recovery')
        self.assertEqual(self.m.summary(self.project)['requests'], 1)

    def test_invalid_usage_is_recorded_unknown_and_releases_attempt(self):
        token = self.m.begin(self.project, 'worker', 'headless', 'leaf-invalid', 'task')
        self.output.write_text('CK_USAGE_COST_MICROS: -1\n')
        row = self.m.finish(token, self.output, 'success', 0)
        self.assertEqual(row['cost_status'], 'unknown')
        self.assertIsNone(row['cost_micros'])
        self.assertEqual(row['usage_status'], 'invalid')
        self.assertFalse(Path(token).exists())

    def test_pending_codex_symlink_loop_records_unknown_and_releases_attempt(self):
        sessions = self.project.resolve() / 'sessions'
        sessions.mkdir()
        session_id = '21a1e211-6de4-7b12-a07f-217fd0c2cef4'
        source = sessions / ('rollout-' + session_id + '.jsonl')
        with mock.patch.dict(os.environ, CODEX_HOME=str(sessions.parent)):
            native = self.m.snapshot_native('codex', str(source), 0, new_session={
                'session_id': session_id, 'project': str(self.project)})
        self.assertTrue(native['pending_creation'])
        token = Path(self.m.begin(self.project, 'worker', 'codex', 'symlink-loop', native=native))
        source.symlink_to(source.name)
        row = self.m.finish_native(token, str(source), 'success', 0)
        self.assertEqual(row['usage_status'], 'invalid')
        self.assertEqual(row['cost_status'], 'unknown')
        self.assertIsNone(row['input_tokens'])
        self.assertIsNone(row['output_tokens'])
        self.assertEqual(row['request_count'], 1)
        self.assertFalse(token.exists(), 'malformed native path left its reservation active')
        self.assertEqual(self.m.finish_native(token, str(source), 'success', 0), row)
        self.assertEqual(self.m.summary(self.project)['requests'], 1)

    def test_receipt_errors_cannot_leave_budget_reservations_active(self):
        cases = {
            'cost-overflow': json.dumps({'type': 'result', 'usage': {}, 'total_cost_usd': '1e1000000'}),
            'cost-precision': json.dumps({'type': 'result', 'usage': {}, 'total_cost_usd': 1e30}),
            'pi-message': json.dumps({'type': 'message_end', 'message': {'id': ['bad'], 'usage': {}}}),
            'opencode-session': json.dumps({'type': 'message.part.updated', 'properties': {'part': {
                'type': 'step-finish', 'id': 'first', 'sessionID': {'bad': 1}}}}),
            'nested': '{"usage":{"input_tokens":' + '[' * 10000 + '0' + ']' * 10000 + '}}',
        }
        for name, line in cases.items():
            with self.subTest(name=name):
                token = Path(self.m.begin(self.project, 'worker', 'headless', name))
                self.output.write_text(line + '\n')
                row = self.m.finish(token, self.output, 'success', 0)
                self.assertEqual((row['usage_status'], row['cost_status']), ('invalid', 'unknown'))
                self.assertIsNone(row['cost_micros'])
                self.assertFalse(token.exists())
        summary = self.m.summary(self.project)
        self.assertEqual((summary['unknown_cost_requests'], summary['active']), (len(cases), 0))

    def test_native_read_failure_and_failed_ledger_write_retain_one_retryable_attempt(self):
        native = self.m.snapshot_native('pi', str(self.output), 0)
        token = Path(self.m.begin(self.project, 'worker', 'pi', 'unreadable', native=native))
        self.output.unlink()
        self.output.symlink_to(self.output.name)
        with mock.patch.object(self.m, 'save_rows', side_effect=OSError('full disk')):
            with self.assertRaisesRegex(OSError, 'full disk'):
                self.m.finish_native(token, str(self.output), 'timeout', 124)
        self.assertTrue(token.is_file())
        row = self.m.finish_native(token, str(self.output), 'timeout', 124)
        self.assertEqual((row['usage_status'], row['status'], row['exit_code']), ('invalid', 'timeout', 124))
        self.assertFalse(token.exists())
        self.assertEqual(self.m.summary(self.project)['unknown_cost_requests'], 1)

    def test_unknown_budget_counts_each_native_response_not_just_ledger_rows(self):
        self.write_budget(max_unknown_cost_requests=2)
        first = self.m.begin(self.project, 'worker', 'codex', 'multi-response')
        self.output.write_text('{"usage":{"request_count":2}}\n')
        self.m.finish(first, self.output, 'failed', 1)
        summary = self.m.summary(self.project)
        self.assertEqual((summary['requests'], summary['unknown_cost_requests'],
                          summary['unknown_token_requests'], summary['failed_requests']), (2, 2, 2, 2))
        with self.assertRaises(self.m.BudgetExceeded):
            self.m.begin(self.project, 'worker', 'codex', 'would-bypass')

    def test_claude_integer_micro_cost_is_not_converted_from_dollars_again(self):
        self.output.write_text('{"type":"result","usage":{"input_tokens":1,"output_tokens":2,"cost_micros":6}}\n')
        self.assertEqual(self.m.parse_usage(self.output)['cost_micros'], 6)

    def test_unknown_cost_budget_reserves_in_flight_requests(self):
        self.write_budget(max_unknown_cost_requests=1)
        first = self.m.begin(self.project, 'worker', 'headless', 'one', 'one')
        with self.assertRaises(self.m.BudgetExceeded):
            self.m.begin(self.project, 'worker', 'headless', 'two', 'two')
        Path(first).unlink()

    def test_cli_attempt_can_be_finished_by_a_later_child_of_the_same_owner(self):
        owner = str(os.getpid())
        helper = str(ROOT / 'ck-usage.py')
        begin = subprocess.run([sys.executable, helper, 'begin', '--project', str(self.project),
                                '--phase', 'worker', '--tool', 'headless', '--leaf-id', 'leaf-cli',
                                '--owner-pid', owner], env=self.env, capture_output=True, text=True)
        self.assertEqual(begin.returncode, 0, begin.stderr)
        token = begin.stdout.strip()
        finish = subprocess.run([sys.executable, helper, 'finish', token, '--output', str(self.output),
                                 '--status', 'success', '--exit-code', '0', '--owner-pid', owner],
                                env=self.env, capture_output=True, text=True)
        self.assertEqual(finish.returncode, 0, finish.stderr)
        row = json.loads((self.project / '.codingkeeper/usage.jsonl').read_text().splitlines()[0])
        self.assertEqual(row['owner'], int(owner))
        self.assertEqual(row['leaf_id'], 'leaf-cli')
        self.assertFalse(Path(token).exists())

    def test_usage_parser_accepts_json_usage_but_rejects_negative_or_conflicting_values(self):
        self.output.write_text(json.dumps({'usage': {'input_tokens': 4, 'output_tokens': 5,
                                                      'cost_micros': 6}}) + '\n')
        parsed = self.m.parse_usage(self.output)
        self.assertEqual(parsed['input_tokens'], 4)
        self.assertEqual(parsed['output_tokens'], 5)
        self.assertEqual(parsed['cost_micros'], 6)
        self.output.write_text('CK_USAGE_INPUT_TOKENS: -1\n')
        with self.assertRaises(ValueError):
            self.m.parse_usage(self.output)
        self.output.write_text('CK_USAGE_INPUT_TOKENS: 1\nCK_USAGE_INPUT_TOKENS: 2\n')
        with self.assertRaises(ValueError):
            self.m.parse_usage(self.output)

    def test_extract_native_stream_starts_after_byte_watermark_and_skips_partial_record(self):
        rollout = self.project / 'rollout.jsonl'
        rollout.write_bytes(b'{"old":1}\n{"partial":2}')
        output = self.project / '.codingkeeper/extracted'
        self.m.extract_native('codex', str(rollout), len(b'{"old":1}\n') + 3, str(output))
        self.assertEqual(output.read_text(), '')
        rollout.write_bytes(b'{"old":1}\n{"partial":2}\n{"new":3}\n')
        self.m.extract_native('codex', str(rollout), len(b'{"old":1}\n') + 3, str(output))
        self.assertEqual(output.read_text(), '{"new":3}\n')

    def test_bare_codex_tui_last_usage_without_snapshot_stays_unknown(self):
        records = [
            {'type': 'event_msg', 'payload': {'type': 'token_count', 'info': {
                'last_token_usage': {'input_tokens': 10, 'output_tokens': 2}}}},
            {'type': 'event_msg', 'payload': {'type': 'token_count', 'info': {
                'last_token_usage': {'input_tokens': 14, 'output_tokens': 3}}}},
        ]
        self.output.write_text('\n'.join(json.dumps(row) for row in records) + '\n')
        self.assertEqual(self.m.parse_usage(self.output), {
            'input_tokens': None, 'output_tokens': None,
            'cost_micros': None, 'request_count': 1})

    def test_zcode_native_result_uses_provider_tokens_and_model_request_count(self):
        self.output.write_text(json.dumps({'type': 'result', 'sessionId': 'sess_native',
            'usage': {'source': 'provider', 'inputTokens': 16286, 'outputTokens': 64,
                      'modelRequestCount': 3, 'totalTokens': 16350}}) + '\n')
        self.assertEqual(self.m.parse_usage(self.output), {
            'input_tokens': 16286, 'output_tokens': 64, 'cost_micros': None, 'request_count': 3})
        self.write_budget(max_requests=3)
        token = self.m.begin(self.project, 'review', 'zcode', 'native-leaf')
        row = self.m.finish(token, self.output, 'success', 0)
        self.assertEqual((row['input_tokens'], row['output_tokens'], row['request_count']), (16286, 64, 3))
        with self.assertRaises(self.m.BudgetExceeded):
            self.m.begin(self.project, 'worker', 'zcode', 'next-leaf')

    def test_existing_snake_case_result_usage_keeps_its_compatible_contract(self):
        self.output.write_text(json.dumps({'type': 'result', 'sessionId': 'sess_legacy',
            'usage': {'input_tokens': 8, 'output_tokens': 2}, 'total_cost_usd': 0.000006}) + '\n')
        self.assertEqual(self.m.parse_usage(self.output), {
            'input_tokens': 8, 'output_tokens': 2, 'cost_micros': 6, 'request_count': 1})

    def test_zcode_estimated_or_partial_usage_does_not_invent_tokens(self):
        for usage in ({'source': 'estimated', 'inputTokens': 10, 'outputTokens': 2},
                      {'source': 'provider', 'inputTokens': 10, 'modelRequestCount': 2}):
            self.output.write_text(json.dumps({'type': 'result', 'sessionId': 'sess_native',
                                               'usage': usage}) + '\n')
            parsed = self.m.parse_usage(self.output)
            self.assertIsNone(parsed['output_tokens'])
            self.assertIsNone(parsed['cost_micros'])
            if usage['source'] == 'estimated':
                self.assertIsNone(parsed['input_tokens'])
            else:
                self.assertEqual((parsed['input_tokens'], parsed['request_count']), (10, 2))

    def test_native_provider_usage_records_are_aggregated(self):
        records = [
            # Codex JSONL completion record (one CLI invocation, one aggregate).
            {'type': 'turn.completed', 'usage': {
                'input_tokens': 30, 'output_tokens': 7, 'cost_micros': 15}},
            # Claude print JSON has one result usage block and USD total cost.
            {'type': 'result', 'usage': {'input_tokens': 11, 'output_tokens': 4},
             'total_cost_usd': 0.000012},
            # Pi JSON emits one final assistant message per model response.
            {'type': 'message_end', 'message': {'role': 'assistant', 'usage': {
                'input': 5, 'output': 2, 'cost': {'total': 0.000003}}}},
            {'type': 'message_end', 'message': {'role': 'assistant', 'usage': {
                'input': 6, 'output': 3, 'cost': {'total': 0.000004}}}},
            # OpenCode JSON step-finish carries tokens and cost under part.
            {'type': 'message.part.updated', 'properties': {'part': {
                'id': 'part-1', 'sessionID': 'session-1', 'messageID': 'message-1',
                'type': 'step-finish', 'cost': 0.000005,
                'tokens': {'input': 8, 'output': 1}}}},
            {'type': 'message.part.updated', 'properties': {'part': {
                'id': 'part-2', 'sessionID': 'session-1', 'messageID': 'message-1',
                'type': 'step-finish', 'cost': 0.000006,
                'tokens': {'input': 9, 'output': 2}}}},
        ]
        self.output.write_text('\n'.join(json.dumps(row) for row in records) + '\n')
        parsed = self.m.parse_usage(self.output)
        self.assertEqual(parsed['input_tokens'], 69)
        self.assertEqual(parsed['output_tokens'], 19)
        self.assertEqual(parsed['cost_micros'], 45)
        # request_count is a provider response count when the stream exposes it;
        # otherwise one CLI invocation remains the conservative fallback.
        self.assertEqual(parsed['request_count'], 6)
        # An OpenCode part can be re-emitted by the event stream; count its
        # stable provider identity once rather than double charging it.
        duplicate = records[-1]
        self.output.write_text('\n'.join(json.dumps(row) for row in records + [duplicate]) + '\n')
        self.assertEqual(self.m.parse_usage(self.output), parsed)

    def test_duplicate_native_event_with_conflicting_receipt_is_unknown_not_underreported(self):
        first = {'type': 'message.part.updated', 'properties': {'part': {
            'id': 'part-1', 'sessionID': 'session-1', 'messageID': 'message-1',
            'type': 'step-finish', 'cost': 0.000005,
            'tokens': {'input': 8, 'output': 1}}}}
        changed = json.loads(json.dumps(first))
        changed['properties']['part']['cost'] = 0.000006
        self.output.write_text(json.dumps(first) + '\n' + json.dumps(changed) + '\n')
        with self.assertRaises(ValueError):
            self.m.parse_usage(self.output)

    def test_summary_reports_unknowns_separately(self):
        self.write_budget(max_requests=3, max_unknown_cost_requests=2)
        first = self.m.begin(self.project, 'worker', 'opencode', 'a', 'a')
        self.m.finish(first, self.output, 'success', 0)
        self.output.write_text('CK_USAGE_INPUT_TOKENS: 10\nCK_USAGE_OUTPUT_TOKENS: 20\nCK_USAGE_COST_MICROS: 100\n')
        second = self.m.begin(self.project, 'worker', 'opencode', 'b', 'b')
        self.m.finish(second, self.output, 'success', 0)
        summary = self.m.summary(self.project)
        self.assertEqual(summary['requests'], 2)
        self.assertEqual(summary['unknown_cost_requests'], 1)
        self.assertEqual(summary['input_tokens'], 10)
        self.assertEqual(summary['output_tokens'], 20)


if __name__ == '__main__':
    unittest.main(verbosity=2)
