#!/usr/bin/env python3
"""Create and reap only process groups launched by this runner's private registry."""
import errno
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import traceback


TERM_GRACE_SECONDS = 2.0


if sys.platform == 'darwin':
    import ctypes
    import struct
    # <sys/proc_info.h> proc_bsdinfo, including its two 64-bit start fields.
    # Use the kernel snapshot directly. A busy Mac can stall *every* fork of ps.
    _BSD = struct.Struct('=12I16s32s6I2Q')
    _pidinfo = ctypes.CDLL('/usr/lib/libproc.dylib', use_errno=True).proc_pidinfo
    _pidinfo.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint64, ctypes.c_void_p, ctypes.c_int]
    _pidinfo.restype = ctypes.c_int


def birth(pid):
    """Return the existing lstart/proc identity without polling argv or spawning ps on macOS."""
    if type(pid) is not int or pid <= 1 or pid > 2147483647:
        raise ValueError('invalid process identity')
    if sys.platform == 'darwin':
        data = ctypes.create_string_buffer(_BSD.size)
        ctypes.set_errno(0)
        size = _pidinfo(pid, 3, 0, data, len(data))  # PROC_PIDTBSDINFO
        if size != len(data):
            error = ctypes.get_errno() or errno.EIO
            raise OSError(error, os.strerror(error))
        fields = _BSD.unpack(data.raw)
        if fields[3] != pid or fields[1] == 5:  # SZOMB
            raise ProcessLookupError(pid)
        return time.ctime(fields[-2])
    statfile = Path('/proc') / str(pid) / 'stat'
    if sys.platform.startswith('linux') or statfile.exists():
        try:
            fields = statfile.read_text().rsplit(')', 1)[1].split()
        except FileNotFoundError:
            raise ProcessLookupError(pid) from None
        if fields[0] == 'Z':
            raise ProcessLookupError(pid)
        return fields[19]
    result = subprocess.run(['ps', '-p', str(pid), '-o', 'lstart=', '-o', 'stat='],
                            env=dict(os.environ, LC_ALL='C'), capture_output=True, text=True, timeout=3)
    parts = result.stdout.split()
    if result.returncode or len(parts) < 6:
        os.kill(pid, 0)  # ESRCH is conclusive. An unavailable ps is not.
        raise OSError(errno.EIO, 'cannot query process start time')
    if parts[-1].startswith('Z'):
        raise ProcessLookupError(pid)
    return ' '.join(parts[:-1])


def identity(pid):
    # Session and usage records historically collapsed whitespace in ps output.
    return ' '.join(birth(pid).split())


def live_group(pgid):
    result = subprocess.run(['ps', '-axo', 'pgid=,stat='], capture_output=True,
                            text=True, timeout=3, check=True)
    for row in result.stdout.splitlines():
        parts = row.split()
        if len(parts) == 2 and parts[0] == str(pgid) and not parts[1].startswith('Z'):
            return True
    return False


def cleanup(directory, token, selected):
    for path in Path(directory).glob('*.json'):
        if selected and path.name != selected + '.json':
            continue
        record = json.loads(path.read_text())
        pgid = record.get('pgid')
        if record.get('token') != token or not isinstance(pgid, int) or pgid <= 1 or pgid == os.getpgrp():
            raise ValueError('invalid owned review group')
        # The private registry is made for this invocation and never reused on
        # restart. A surviving leader must still be the session/group leader.
        try:
            # Darwin may deny getsid() across sessions. The launcher already
            # created the session; group identity plus birth protects PID reuse.
            if os.getpgid(pgid) != pgid:
                raise ValueError('review process identity changed')
            if birth(pgid) != record.get('birth'):
                raise ValueError('review process PID was reused')
        except ProcessLookupError:
            pass  # Its orphan children remain in the explicitly owned group.
        try:
            os.killpg(pgid, signal.SIGTERM)
            # The adapter still has usage-ledger and TemporaryDirectory cleanup
            # after TERM. Wait for the whole owned group, including descendants
            # whose supervisor already exited, before escalating to KILL.
            deadline = time.monotonic() + TERM_GRACE_SECONDS
            while live_group(pgid):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    os.killpg(pgid, signal.SIGKILL)
                    break
                time.sleep(min(.02, remaining))
        except ProcessLookupError:
            pass
        except PermissionError:
            # On Darwin a group consisting only of terminated/zombie processes
            # can reject KILL with EPERM after TERM. Confirm there is no live
            # member instead of converting an already-finished review to error.
            if live_group(pgid):
                raise
        path.unlink(missing_ok=True)


def main():
    operation, directory, token = sys.argv[1:4]
    if operation == 'launch':
        os.setsid()
        pid = os.getpid()
        owner = int(os.environ.get('CK_PROCESS_OWNER_PID', os.getppid()))
        if owner <= 1:
            raise ValueError('managed process requires a live runner owner')
        owner_birth = birth(owner)
        path = Path(directory) / (str(pid) + '.json')
        fd, temporary = tempfile.mkstemp(prefix='.group-', dir=directory)
        try:
            with os.fdopen(fd, 'w') as out:
                json.dump({'pgid': pid, 'token': token, 'birth': birth(pid),
                           'owner': owner, 'owner_birth': owner_birth}, out)
                out.flush()
                os.fsync(out.fileno())
            # Publish only complete records; cleanup may run during launch.
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        command = sys.argv[4:]
        child = subprocess.Popen(command)
        next_check = 0
        while child.poll() is None:
            if time.monotonic() >= next_check:
                try:
                    same_owner = birth(owner) == owner_birth
                except ProcessLookupError:
                    same_owner = False
                except (OSError, subprocess.SubprocessError):
                    # Retry an inconclusive query without killing a live group.
                    # The owning runner still enforces its deadline and cleanup.
                    next_check = time.monotonic() + 1
                    continue
                if not same_owner:
                    # SIGKILL cannot run the runner's EXIT trap or our finally
                    # blocks. Retire only this supervisor's registration before
                    # killing the group; siblings may still have a live owner.
                    try:
                        path.unlink(missing_ok=True)
                        try:
                            path.parent.rmdir()
                        except OSError as error:
                            if error.errno not in (errno.ENOENT, errno.ENOTEMPTY, errno.EEXIST):
                                raise
                    except OSError as error:
                        print('owned process registration cleanup deferred: ' + str(error),
                              file=sys.stderr, flush=True)
                    finally:
                        os.killpg(pid, signal.SIGKILL)
                next_check = time.monotonic() + 1
            time.sleep(.05)
        rc = child.wait()
        raise SystemExit(rc if rc >= 0 else 128 - rc)
    elif operation == 'cleanup':
        cleanup(directory, token, sys.argv[4] if len(sys.argv) > 4 else '')
    else:
        raise ValueError('unknown operation')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        location = traceback.extract_tb(error.__traceback__)[-1].lineno
        print('review process group ' + sys.argv[1] + f' (line {location}): ' + str(error), file=sys.stderr)
        sys.exit(1)
