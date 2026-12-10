#!/usr/bin/env python3
"""Release archive integrity, isolated installation, upgrade and rollback tests."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("ck_release", ROOT / "packaging/release.py")
RELEASE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RELEASE)


class ReleaseAudit(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="ck-release-audit-")
        self.root = Path(self.temporary.name)
        self.output = self.root / "artifacts"
        self.home = self.root / "home"
        self.home.mkdir()

    def tearDown(self):
        self.temporary.cleanup()

    def source(self, name, fail=False, fail_marker=False):
        root = self.root / name
        root.mkdir()
        (root / "VERSION").write_text("2.1.0\n")
        (root / "version.txt").write_text(name + "\n")
        guide = root / "docs" / "guide"
        guide.mkdir(parents=True)
        (guide / "topic.md").write_text("nested payload\n")
        installer = root / "install.sh"
        installer.write_text("""#!/bin/bash
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$HOME/.codex/bin" "$HOME/.codingkeeper"
ln -sfn "$HERE/version.txt" "$HOME/.codex/bin/ck"
""" + ("[ ! -f \"$HOME/.codingkeeper/fail-%s\" ] || exit 17\n" % name if fail_marker else "")
             + ("exit 17\n" if fail else "") )
        installer.chmod(0o755)
        local_state = root / ".codingkeeper"
        local_state.mkdir()
        (local_state / "queue.md").write_text("must not ship\n")
        data = root / "data"
        data.mkdir()
        (data / "credential-like.db").write_text("must not ship\n")
        dist = root / "dist"
        dist.mkdir()
        (dist / "previous-release.tar.gz").write_text("must not recurse\n")
        return root

    def build(self, source):
        result = RELEASE.build(source, self.output)
        return Path(result["archive"]), result["manifest"]

    def test_build_verify_hashes_all_payload_and_excludes_local_runtime_state(self):
        source = self.source("source-a")
        (source / "bin-tool").write_text("executable\n")
        (source / "bin-tool").chmod(0o755)
        archive, manifest = self.build(source)
        verified, files = RELEASE.read_bundle(archive)
        self.assertEqual(verified["release_id"], manifest["release_id"])
        self.assertEqual(files["bin-tool"][0], b"executable\n")
        self.assertEqual(files["bin-tool"][1] & 0o111, 0o111)
        self.assertEqual(files["docs/guide/topic.md"][0], b"nested payload\n")
        self.assertNotIn(".codingkeeper/queue.md", files)
        self.assertFalse(any(path.startswith("data/") for path in files))
        self.assertFalse(any(path.startswith("dist/") for path in files))
        self.assertTrue(Path(str(archive) + ".sha256").is_file())

    def test_checksum_sidecar_rejects_tampered_archive_before_install(self):
        archive, _ = self.build(self.source("source-a"))
        with archive.open("ab") as stream:
            stream.write(b"tamper")
        with self.assertRaisesRegex(RELEASE.ReleaseError, "checksum mismatch"):
            RELEASE.read_bundle(archive)
        self.assertFalse((self.home / ".codingkeeper/release-state.json").exists())

    def test_internal_manifest_rejects_payload_tampering_even_with_recomputed_sidecar(self):
        archive, _ = self.build(self.source("source-a"))
        tampered = self.output / "tampered.tar.gz"
        with tarfile.open(archive, "r:gz") as reader, tarfile.open(tampered, "w:gz") as writer:
            for member in reader.getmembers():
                data = reader.extractfile(member).read() if member.isfile() else b""
                if member.name == "CodingKeeper/version.txt":
                    data = b"replaced\n"
                member.size = len(data)
                import io
                writer.addfile(member, io.BytesIO(data))
        Path(str(tampered) + ".sha256").write_text(
            "%s  %s\n" % (hashlib.sha256(tampered.read_bytes()).hexdigest(), tampered.name))
        with self.assertRaisesRegex(RELEASE.ReleaseError, "file verification failed"):
            RELEASE.read_bundle(tampered)

    def test_archive_rejects_path_traversal_and_links(self):
        archive = self.output / "unsafe.tar.gz"
        self.output.mkdir(exist_ok=True)
        with tarfile.open(archive, "w:gz") as writer:
            import io
            member = tarfile.TarInfo("CodingKeeper/../escape")
            member.size = 1
            writer.addfile(member, io.BytesIO(b"x"))
        with self.assertRaisesRegex(RELEASE.ReleaseError, "unsafe archive path"):
            RELEASE.read_bundle(archive)

    def test_clean_install_upgrade_rollback_preserves_keeper_state(self):
        first, _ = self.build(self.source("release-a"))
        second, _ = self.build(self.source("release-b"))
        state_dir = self.home / ".codingkeeper"
        state_dir.mkdir()
        protected = state_dir / "queue.md"
        protected.write_text("user task state\n")

        first_id = RELEASE.install(first, self.home)
        active_link = self.home / ".codex/bin/ck"
        self.assertEqual(active_link.resolve().read_text(), "release-a\n")
        second_id = RELEASE.install(second, self.home)
        self.assertNotEqual(first_id, second_id)
        self.assertEqual(active_link.resolve().read_text(), "release-b\n")
        state = json.loads((state_dir / "release-state.json").read_text())
        self.assertEqual(state["history"][:2], [second_id, first_id])

        rolled_back = RELEASE.rollback(self.home)
        self.assertEqual(rolled_back, first_id)
        self.assertEqual(active_link.resolve().read_text(), "release-a\n")
        state = json.loads((state_dir / "release-state.json").read_text())
        self.assertEqual(state["history"][:2], [first_id, second_id])
        self.assertEqual(protected.read_text(), "user task state\n")
        self.assertEqual((self.home / ".codingkeeper/releases" / first_id / "version.txt").read_text(),
                         "release-a\n")

    def test_failed_upgrade_restores_previous_installed_release_and_state(self):
        stable, _ = self.build(self.source("release-good"))
        broken, _ = self.build(self.source("release-broken", fail=True))
        stable_id = RELEASE.install(stable, self.home)
        state_file = self.home / ".codingkeeper/release-state.json"
        before = state_file.read_bytes()
        with self.assertRaisesRegex(RELEASE.ReleaseError, "installer failed"):
            RELEASE.install(broken, self.home)
        link = self.home / ".codex/bin/ck"
        self.assertEqual(link.resolve().read_text(), "release-good\n")
        self.assertEqual(state_file.read_bytes(), before)
        self.assertEqual(RELEASE.installed(self.home)["current"], stable_id)


    def test_failed_rollback_restores_current_release_and_history(self):
        first, _ = self.build(self.source("release-old", fail_marker=True))
        second, _ = self.build(self.source("release-current"))
        first_id = RELEASE.install(first, self.home)
        second_id = RELEASE.install(second, self.home)
        state_file = self.home / ".codingkeeper/release-state.json"
        before = state_file.read_bytes()
        (self.home / ".codingkeeper/fail-release-old").write_text("fail rollback\n")

        with self.assertRaisesRegex(RELEASE.ReleaseError, "installer failed"):
            RELEASE.rollback(self.home)
        self.assertEqual((self.home / ".codex/bin/ck").resolve().read_text(), "release-current\n")
        self.assertEqual(state_file.read_bytes(), before)
        self.assertEqual(RELEASE.installed(self.home)["current"], second_id)
        self.assertNotEqual(first_id, second_id)

    def test_no_previous_release_means_rollback_fails_without_mutation(self):
        with self.assertRaisesRegex(RELEASE.ReleaseError, "no previous release"):
            RELEASE.rollback(self.home)
        self.assertFalse((self.home / ".codingkeeper/release-state.json").exists())

    def test_corrupt_installed_release_is_not_reactivated(self):
        archive, _ = self.build(self.source("release-a"))
        release_id = RELEASE.install(archive, self.home)
        installed_file = self.home / ".codingkeeper/releases" / release_id / "version.txt"
        installed_file.write_text("modified\n")
        with self.assertRaisesRegex(RELEASE.ReleaseError, "verification failed"):
            RELEASE.release_dir(self.home / ".codingkeeper/releases", release_id)


if __name__ == "__main__":
    unittest.main(verbosity=2)
