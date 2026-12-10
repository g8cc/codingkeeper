#!/usr/bin/env python3
"""Build, verify, install, and roll back self-contained CodingKeeper releases."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid

SCHEMA = 1
MANIFEST = ".codingkeeper-release.json"
MAX_FILES = 20000
MAX_TOTAL = 256 * 1024 * 1024
VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}$")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+_-]{0,159}$")
EXCLUDED_DIRS = {
    ".git", ".codingkeeper", ".workbuddy", "__pycache__", ".pytest_cache",
    ".mypy_cache", ".ruff_cache", ".venv", "venv", "node_modules", "data", "dist",
}
EXCLUDED_NAMES = {".DS_Store", "watch.log", MANIFEST}
EXCLUDED_SUFFIXES = (".pyc", ".pyo", ".log")


class ReleaseError(Exception):
    pass


def canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def file_sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_relative(name):
    path = PurePosixPath(name)
    if not name or path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise ReleaseError("unsafe archive path")
    if path.as_posix() != name or "\\" in name or "\x00" in name:
        raise ReleaseError("unsafe archive path")
    return path


def excluded(relative):
    parts = PurePosixPath(relative).parts
    if any(part in EXCLUDED_DIRS for part in parts):
        return True
    name = parts[-1] if parts else ""
    return name in EXCLUDED_NAMES or name.endswith(EXCLUDED_SUFFIXES)


def source_files(root):
    root = Path(root).resolve(strict=True)
    if not root.is_dir():
        raise ReleaseError("source must be a directory")
    found = []
    for current, dirs, names in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        kept = []
        for name in sorted(dirs):
            path = current_path / name
            rel = path.relative_to(root).as_posix()
            if excluded(rel):
                continue
            if path.is_symlink():
                raise ReleaseError("release source contains a directory symlink: " + rel)
            kept.append(name)
        dirs[:] = kept
        for name in sorted(names):
            path = current_path / name
            rel = path.relative_to(root).as_posix()
            if excluded(rel):
                continue
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode):
                raise ReleaseError("release source contains a non-regular file: " + rel)
            found.append((rel, path, info.st_mode & 0o777))
    if not found:
        raise ReleaseError("release source is empty")
    if len(found) > MAX_FILES:
        raise ReleaseError("release source contains too many files")
    return root, found


def source_revision(root):
    try:
        result = subprocess.run(["git", "-C", str(root), "rev-parse", "--short=12", "HEAD"],
                                check=True, capture_output=True, text=True, timeout=5)
        value = result.stdout.strip()
        return value if re.fullmatch(r"[0-9a-f]{7,12}", value) else "source"
    except (OSError, subprocess.SubprocessError):
        return "source"


def build(source, output_dir, version=None):
    root, files = source_files(source)
    if version is None:
        version_path = root / "VERSION"
        version = version_path.read_text(encoding="utf-8").strip() if version_path.is_file() else "0.0.0"
    if not VERSION_RE.fullmatch(version):
        raise ReleaseError("invalid release version")

    contents = []
    tree = hashlib.sha256()
    total = 0
    for relative, path, mode in files:
        data = path.read_bytes()
        total += len(data)
        if total > MAX_TOTAL:
            raise ReleaseError("release source exceeds uncompressed size limit")
        digest = sha256(data)
        contents.append((relative, data, mode, digest))
    for relative, data, mode, digest in sorted(contents, key=lambda item: item[0]):
        tree.update(relative.encode("utf-8") + b"\0" + bytes.fromhex(digest) + b"\0")
    tree_digest = tree.hexdigest()
    revision = source_revision(root)
    release_id = "%s-%s-%s" % (version, revision, tree_digest[:12])
    manifest = {
        "schema": SCHEMA,
        "product": "CodingKeeper",
        "version": version,
        "release_id": release_id,
        "source_revision": revision,
        "source_tree_sha256": tree_digest,
        "created_at": int(time.time()),
        "files": {relative: {"sha256": digest, "size": len(data), "mode": mode}
                  for relative, data, mode, digest in contents},
    }
    output_dir = Path(output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    archive = output_dir / ("codingkeeper-%s.tar.gz" % release_id)
    fd, temporary = tempfile.mkstemp(prefix=".release-", suffix=".tar.gz", dir=str(output_dir))
    os.close(fd)
    try:
        with tarfile.open(temporary, "w:gz", format=tarfile.PAX_FORMAT) as bundle:
            for relative, data, mode, _ in contents:
                info = tarfile.TarInfo("CodingKeeper/" + relative)
                info.size = len(data)
                info.mode = mode
                info.mtime = manifest["created_at"]
                import io
                bundle.addfile(info, io.BytesIO(data))
            encoded = canonical_json(manifest).encode("utf-8")
            info = tarfile.TarInfo("CodingKeeper/" + MANIFEST)
            info.size = len(encoded)
            info.mode = 0o600
            info.mtime = manifest["created_at"]
            import io
            bundle.addfile(info, io.BytesIO(encoded))
        os.chmod(temporary, 0o644)
        os.replace(temporary, archive)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    verified_manifest, verified_files = read_bundle(archive)
    if verified_manifest != manifest or len(verified_files) != len(contents):
        raise ReleaseError("built release failed its own verification")
    checksum = file_sha256(archive)
    checksum_path = Path(str(archive) + ".sha256")
    atomic_write(checksum_path, "%s  %s\n" % (checksum, archive.name), 0o644)
    return {"archive": str(archive), "sha256": checksum, "manifest": manifest}


def atomic_write(path, text, mode=0o600):
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="." + path.name + ".", dir=str(path.parent))
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_bundle(archive_path):
    raw_archive = Path(archive_path).expanduser()
    if raw_archive.is_symlink():
        raise ReleaseError("release archive cannot be a symlink")
    archive_path = raw_archive.resolve(strict=True)
    archive_info = archive_path.stat()
    if not stat.S_ISREG(archive_info.st_mode) or archive_info.st_size > MAX_TOTAL:
        raise ReleaseError("release archive is not a bounded regular file")
    sidecar = Path(str(archive_path) + ".sha256")
    if sidecar.exists():
        if sidecar.is_symlink() or not sidecar.is_file() or sidecar.stat().st_size > 512:
            raise ReleaseError("invalid SHA-256 sidecar")
        parts = sidecar.read_text(encoding="ascii").strip().split()
        if len(parts) != 2 or not re.fullmatch(r"[0-9a-f]{64}", parts[0]):
            raise ReleaseError("invalid SHA-256 sidecar")
        if parts[1] != archive_path.name or file_sha256(archive_path) != parts[0]:
            raise ReleaseError("release archive checksum mismatch")

    files = {}
    manifest = None
    total = 0
    try:
        with tarfile.open(archive_path, "r:gz") as bundle:
            members = bundle.getmembers()
            if len(members) > MAX_FILES + 2:
                raise ReleaseError("release archive contains too many entries")
            seen = set()
            for member in members:
                path = safe_relative(member.name)
                if path.parts[0] != "CodingKeeper" or len(path.parts) < 2:
                    raise ReleaseError("release archive has an unexpected root")
                if member.name in seen:
                    raise ReleaseError("release archive contains duplicate paths")
                seen.add(member.name)
                if not member.isfile() or member.issym() or member.islnk():
                    raise ReleaseError("release archive may contain regular files only")
                if member.size < 0 or member.size > MAX_TOTAL:
                    raise ReleaseError("release archive member exceeds size limit")
                total += member.size
                if total > MAX_TOTAL:
                    raise ReleaseError("release archive exceeds size limit")
                relative = "/".join(path.parts[1:])
                stream = bundle.extractfile(member)
                if stream is None:
                    raise ReleaseError("release archive member cannot be read")
                data = stream.read(member.size + 1)
                if len(data) != member.size:
                    raise ReleaseError("release archive member size mismatch")
                if relative == MANIFEST:
                    try:
                        manifest = json.loads(data)
                    except (ValueError, UnicodeError) as error:
                        raise ReleaseError("release manifest is invalid") from error
                else:
                    files[relative] = (data, member.mode & 0o777)
    except (OSError, tarfile.TarError) as error:
        raise ReleaseError("cannot read release archive") from error
    validate_manifest(manifest, files)
    return manifest, files


def validate_manifest(manifest, files):
    if not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA or manifest.get("product") != "CodingKeeper":
        raise ReleaseError("unsupported release manifest")
    release_id = manifest.get("release_id")
    version = manifest.get("version")
    if not isinstance(release_id, str) or not ID_RE.fullmatch(release_id):
        raise ReleaseError("invalid release identity")
    if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
        raise ReleaseError("invalid release version")
    entries = manifest.get("files")
    if not isinstance(entries, dict) or set(entries) != set(files):
        raise ReleaseError("release manifest file list does not match archive")
    tree = hashlib.sha256()
    for relative in sorted(entries):
        safe_relative(relative)
        entry = entries[relative]
        data, mode = files[relative]
        if (not isinstance(entry, dict) or entry.get("sha256") != sha256(data)
                or type(entry.get("size")) is not int or entry["size"] != len(data)
                or type(entry.get("mode")) is not int or (entry["mode"] & 0o777) != mode):
            raise ReleaseError("release file verification failed: " + relative)
        tree.update(relative.encode("utf-8") + b"\0" + bytes.fromhex(entry["sha256"]) + b"\0")
    if tree.hexdigest() != manifest.get("source_tree_sha256"):
        raise ReleaseError("release source tree digest mismatch")
    expected_id = "%s-%s-%s" % (version, manifest.get("source_revision"), tree.hexdigest()[:12])
    if release_id != expected_id:
        raise ReleaseError("release identity does not match manifest")


def home_paths(home=None):
    home = Path(home or os.environ.get("HOME", "~")).expanduser().resolve()
    state = home / ".codingkeeper"
    if state.is_symlink() or (state.exists() and not state.is_dir()):
        raise ReleaseError("Keeper state path must be a real directory")
    return home, state / "releases", state / "release-state.json", state / "release.lock"


def read_state(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return {"schema": SCHEMA, "history": []}
    if not stat.S_ISREG(info.st_mode):
        raise ReleaseError("release state must be a regular file")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError) as error:
        raise ReleaseError("release state is invalid") from error
    history = value.get("history") if isinstance(value, dict) else None
    if not isinstance(value, dict) or value.get("schema") != SCHEMA or not isinstance(history, list):
        raise ReleaseError("release state has an unsupported schema")
    if any(not isinstance(item, str) or not ID_RE.fullmatch(item) for item in history):
        raise ReleaseError("release state contains an invalid release identity")
    if len(history) != len(set(history)):
        raise ReleaseError("release state contains duplicate releases")
    return value


def release_dir(releases, release_id):
    if not ID_RE.fullmatch(release_id):
        raise ReleaseError("invalid release identity")
    path = releases / release_id
    if path.is_symlink() or not path.is_dir():
        raise ReleaseError("installed release is missing: " + release_id)
    manifest_path = path / MANIFEST
    try:
        if manifest_path.is_symlink() or not manifest_path.is_file():
            raise ReleaseError("installed release manifest is unsafe")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError) as error:
        raise ReleaseError("installed release manifest is missing or invalid") from error
    if not isinstance(manifest, dict) or manifest.get("release_id") != release_id:
        raise ReleaseError("installed release identity mismatch")
    files = {}
    entries = manifest.get("files")
    if not isinstance(entries, dict):
        raise ReleaseError("installed release manifest has an invalid file list")
    for relative, entry in entries.items():
        parts = safe_relative(relative).parts
        target = path
        for parent in parts[:-1]:
            target = target / parent
            try:
                parent_info = target.lstat()
            except OSError as error:
                raise ReleaseError("installed release path is missing: " + relative) from error
            if not stat.S_ISDIR(parent_info.st_mode):
                raise ReleaseError("installed release path is unsafe: " + relative)
        target = target / parts[-1]
        try:
            target_info = target.lstat()
        except OSError as error:
            raise ReleaseError("installed release file is missing: " + relative) from error
        if not stat.S_ISREG(target_info.st_mode):
            raise ReleaseError("installed release file is unsafe: " + relative)
        data = target.read_bytes()
        files[relative] = (data, target.stat().st_mode & 0o777)
    validate_manifest(manifest, files)
    return path


def extract_release(manifest, files, releases):
    release_id = manifest["release_id"]
    if releases.is_symlink():
        raise ReleaseError("release store cannot be a symlink")
    destination = releases / release_id
    if destination.is_symlink():
        raise ReleaseError("installed release destination cannot be a symlink")
    if destination.exists():
        release_dir(releases, release_id)
        return destination
    stage = releases / (".staging-" + uuid.uuid4().hex)
    stage.mkdir(mode=0o700)
    try:
        for relative, (data, mode) in files.items():
            parts = safe_relative(relative).parts
            target = stage.joinpath(*parts)
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), mode or 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(target, mode)
        encoded = canonical_json(manifest)
        (stage / MANIFEST).write_text(encoded, encoding="utf-8")
        os.chmod(stage / MANIFEST, 0o600)
        release_dir_from_stage(stage, manifest, files)
        os.replace(stage, destination)
        return destination
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def release_dir_from_stage(stage, manifest, files):
    if set(manifest["files"]) != set(files):
        raise ReleaseError("staged release is incomplete")
    for relative, (data, mode) in files.items():
        target = stage.joinpath(*safe_relative(relative).parts)
        if target.is_symlink() or target.read_bytes() != data or (target.stat().st_mode & 0o777) != mode:
            raise ReleaseError("staged release verification failed: " + relative)


def run_installer(path, home, with_tmux=False):
    installer = path / "install.sh"
    if installer.is_symlink() or not installer.is_file():
        raise ReleaseError("release has no safe install.sh")
    command = ["/bin/bash", str(installer), "--no-desktop"]
    if with_tmux:
        command.append("--with-tmux")
    result = subprocess.run(command, env=dict(os.environ, HOME=str(home)),
                            capture_output=True, text=True)
    if result.stdout:
        sys.stdout.write(result.stdout)
    if result.stderr:
        sys.stderr.write(result.stderr)
    if result.returncode:
        raise ReleaseError("release installer failed with exit code %d" % result.returncode)


def locked(lock_path):
    lock_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ReleaseError("release lock must be a regular file")
    fcntl.flock(fd, fcntl.LOCK_EX)
    return fd


def install(archive, home=None, with_tmux=False):
    home, releases, state_path, lock_path = home_paths(home)
    if releases.is_symlink():
        raise ReleaseError("release store cannot be a symlink")
    releases.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = locked(lock_path)
    try:
        old_state = read_state(state_path)
        old_history = list(old_state["history"])
        old_current = old_history[0] if old_history else None
        manifest, files = read_bundle(archive)
        new_path = extract_release(manifest, files, releases)
        try:
            run_installer(new_path, home, with_tmux)
            history = [manifest["release_id"]] + [item for item in old_history if item != manifest["release_id"]]
            atomic_write(state_path, canonical_json({"schema": SCHEMA, "history": history}), 0o600)
        except (OSError, ReleaseError) as install_error:
            if old_current:
                try:
                    run_installer(release_dir(releases, old_current), home, False)
                except (OSError, ReleaseError) as rollback_error:
                    raise ReleaseError("new release failed and previous release restoration failed: %s; %s" %
                                       (install_error, rollback_error)) from install_error
            if isinstance(install_error, ReleaseError):
                raise
            raise ReleaseError("release state could not be committed: " + str(install_error)) from install_error
        return manifest["release_id"]
    finally:
        os.close(fd)


def rollback(home=None):
    home, releases, state_path, lock_path = home_paths(home)
    if releases.is_symlink():
        raise ReleaseError("release store cannot be a symlink")
    fd = locked(lock_path)
    try:
        state = read_state(state_path)
        history = list(state["history"])
        if len(history) < 2:
            raise ReleaseError("no previous release is available for rollback")
        current, previous = history[0], history[1]
        target = release_dir(releases, previous)
        try:
            run_installer(target, home, False)
        except (OSError, ReleaseError) as rollback_error:
            try:
                run_installer(release_dir(releases, current), home, False)
            except (OSError, ReleaseError) as restore_error:
                raise ReleaseError("rollback failed and current release restoration failed: %s; %s" %
                                   (rollback_error, restore_error)) from rollback_error
            raise
        history[0], history[1] = previous, current
        try:
            atomic_write(state_path, canonical_json({"schema": SCHEMA, "history": history}), 0o600)
        except OSError as error:
            try:
                run_installer(release_dir(releases, current), home, False)
            except (OSError, ReleaseError) as restore_error:
                raise ReleaseError("rollback activated but state commit and restoration failed: %s; %s" %
                                   (error, restore_error)) from error
            raise ReleaseError("rollback state could not be committed: " + str(error)) from error
        return previous
    finally:
        os.close(fd)


def installed(home=None):
    home, releases, state_path, _ = home_paths(home)
    state = read_state(state_path)
    result = []
    for release_id in state["history"]:
        path = release_dir(releases, release_id)
        manifest = json.loads((path / MANIFEST).read_text(encoding="utf-8"))
        result.append({"release_id": release_id, "version": manifest["version"], "path": str(path)})
    return {"current": result[0]["release_id"] if result else None, "releases": result}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build_parser = commands.add_parser("build", help="build an integrity-checked source archive")
    build_parser.add_argument("--source", default=str(Path(__file__).resolve().parents[1]))
    build_parser.add_argument("--output", default="dist")
    build_parser.add_argument("--version")
    verify_parser = commands.add_parser("verify", help="verify archive structure, manifest and checksum")
    verify_parser.add_argument("archive")
    install_parser = commands.add_parser("install", help="install a release archive without touching Keeper state")
    install_parser.add_argument("archive")
    install_parser.add_argument("--with-tmux", action="store_true")
    commands.add_parser("rollback", help="reactivate the previous installed release")
    commands.add_parser("list", help="list installed releases")
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            built = build(args.source, args.output, args.version)
            result = {"archive": built["archive"], "sha256": built["sha256"],
                      "release_id": built["manifest"]["release_id"],
                      "version": built["manifest"]["version"],
                      "files": len(built["manifest"]["files"])}
        elif args.command == "verify":
            manifest, files = read_bundle(args.archive)
            result = {"release_id": manifest["release_id"], "version": manifest["version"],
                      "verified_files": len(files), "source_tree_sha256": manifest["source_tree_sha256"]}
        elif args.command == "install":
            result = {"installed": install(args.archive, with_tmux=args.with_tmux)}
        elif args.command == "rollback":
            result = {"rolled_back_to": rollback()}
        else:
            result = installed()
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
        return 0
    except (OSError, ReleaseError, ValueError, KeyError, TypeError, tarfile.TarError) as error:
        print("release: " + str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
