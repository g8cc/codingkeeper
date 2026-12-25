#!/usr/bin/env python3
"""Catch duplicate literal dictionary keys in controller and regression code."""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def duplicate_literal_keys(tree, label='<memory>'):
    findings = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Dict):
            continue
        seen = {}
        for key in node.keys:
            if key is None:  # **mapping unpacking is not statically knowable.
                continue
            try:
                value = ast.literal_eval(key)
                hash(value)
            except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
                continue
            if value in seen:
                findings.append(f'{label}:{key.lineno}: duplicate dictionary key {value!r}')
            else:
                seen[value] = key.lineno
    return findings


def source_files():
    return sorted((
        ROOT / 'codexc-review-leaf',
        *ROOT.glob('*.py'),
        *ROOT.joinpath('packaging').rglob('*.py'),
        *ROOT.joinpath('tests').rglob('*.py'),
    ))


class PythonStaticAudit(unittest.TestCase):
    def test_python_entry_point_without_extension_is_checked(self):
        self.assertIn(ROOT / 'codexc-review-leaf', source_files())

    def test_detector_catches_duplicate_keys(self):
        tree = ast.parse("value = {'same': 1, 'same': 2}\n")
        self.assertEqual(duplicate_literal_keys(tree), ['<memory>:1: duplicate dictionary key \'same\''])

    def test_controller_and_test_sources_have_no_duplicate_keys(self):
        findings = []
        for path in source_files():
            findings.extend(duplicate_literal_keys(ast.parse(path.read_text(encoding='utf-8'), filename=str(path)), path))
        self.assertEqual(findings, [], '\n'.join(findings))


if __name__ == '__main__':
    unittest.main(verbosity=2)
