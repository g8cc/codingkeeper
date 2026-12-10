#!/usr/bin/env python3
"""Offline failure injection for the optional native terminal smoke.

Never starts a real CLI or tmux server. The fake attach process still uses the
smoke's real PTY so loading, terminal queries and client exit are observable.
"""
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SMOKE = ROOT / 'tests/native-startup-smoke.py'

FAKE = r'''
import json,os,select,signal,sys,time,tty
from pathlib import Path
root=Path(FAKE_ROOT)
config=json.loads((root/'config.json').read_text())
scenario=config['scenario']
args=sys.argv[1:]
commands={'new-session','attach','capture-pane','kill-session','kill-server',
          'load-buffer','paste-buffer','delete-buffer','detach-client',
          'list-sessions','has-session','list-clients'}
command=next((a for a in args if a in commands),args[0] if args else '')
record={'tool':Path(sys.argv[0]).name,'command':command,'args':args,
        'credential_present':any(os.environ.get(k) for k in
            ('OPENAI_API_KEY','OPENAI_AUTH_TOKEN','ANTHROPIC_API_KEY','GITHUB_TOKEN'))}
fd=os.open(root/'calls.jsonl',os.O_WRONLY|os.O_APPEND|os.O_CREAT,0o600)
os.write(fd,(json.dumps(record)+'\n').encode());os.close(fd)
if Path(sys.argv[0]).name=='codex':
 if args==['--version']:print('codex-cli fake-offline');sys.exit(0)
 if args==['app-server','daemon','stop']:
  sys.exit(9 if scenario=='daemon_cleanup_failure' else 0)
 sys.exit(91)
if '-V' in args:print('tmux fake-offline');sys.exit(0)
def option(name,default='direct'):
 try:return args[args.index(name)+1].lstrip('=').split(':')[0]
 except (ValueError,IndexError):return default
mode=option('-s',option('-t'))
if command in ('capture-pane','paste-buffer') and '-t' in args:
 target=args[args.index('-t')+1]
 if target.startswith('=') and ':' not in target:
  print("can't find pane: "+target,file=sys.stderr);sys.exit(1)
client=root/(mode+'.client')
def stop_client(sig):
 try:os.kill(int(client.read_text()),sig)
 except (OSError,ValueError):pass
if command=='new-session':
 if scenario=='launch_failure':sys.exit(7)
 (root/'server').touch();sys.exit(0)
if command=='attach':
 number=root/(mode+'.attaches')
 count=int(number.read_text())+1 if number.exists() else 1
 number.write_text(str(count))
 if scenario=='attach_failure' or (scenario=='reattach_failure' and count>1):sys.exit(7)
 client.write_text(str(os.getpid()))
 def detached(*_):
  if scenario=='detach_flush':
   remaining=b'F'*262144
   while remaining:remaining=remaining[os.write(1,remaining):]
  sys.exit(0)
 signal.signal(signal.SIGUSR1,detached)
 tty.setraw(0)
 if scenario=='split_query':
  os.write(1,b'\x1b[');time.sleep(.06);os.write(1,b'6n')
 else:os.write(1,b'\x1b[6n')
 os.write(1,b'fake attached screen\r\n')
 received=b''
 while True:
  if select.select([0],[],[],.05)[0]:
   received+=os.read(0,1024)
   if b'\x1b[1;1R' in received:(root/(mode+'.query_ack')).touch()
if command=='capture-pane':
 if scenario=='fixture_model_request' and not (root/'request-sent').exists():
  import tomllib,urllib.request,urllib.error
  config=tomllib.loads((Path(os.environ['CODEX_HOME'])/'config.toml').read_text())
  url=config['model_providers']['native_smoke']['base_url']+'/responses'
  try:urllib.request.urlopen(urllib.request.Request(url,data=b'{}'),timeout=2)
  except urllib.error.HTTPError:pass
  (root/'request-sent').touch()
 if scenario=='auth_after_detach' and (root/(mode+'.attaches')).exists() and int((root/(mode+'.attaches')).read_text())>1:
  print('Sign in to Codex');sys.exit(0)
 counter=root/(mode+'.captures');count=int(counter.read_text())+1 if counter.exists() else 1;counter.write_text(str(count))
 if scenario in ('loading_forever','cancel_during_cleanup') or (scenario=='loading_then_ready' and count<3):print('OpenAI Codex\nloading');sys.exit(0)
 if scenario=='split_query' and not (root/(mode+'.query_ack')).exists():print('OpenAI Codex\nloading');sys.exit(0)
 if scenario=='auth_gate':print('Sign in to Codex');sys.exit(0)
 draft=root/(mode+'.draft')
 print('OpenAI Codex\n'+(draft.read_text() if draft.exists() else '› Ask Codex to do anything'));sys.exit(0)
if command=='load-buffer':(root/'buffer').write_text(sys.stdin.read());sys.exit(0)
if command=='paste-buffer':
 wire=(root/'buffer').read_text()
 if '-r' not in args:wire=wire.replace('\n','\r')
 if '-p' in args:wire='\x1b[200~'+wire+'\x1b[201~'
 (root/(mode+'.wire')).write_bytes(wire.encode())
 draft=wire.removeprefix('\x1b[200~').removesuffix('\x1b[201~').replace('\r','\n')
 if scenario!='draft_rejected':(root/(mode+'.draft')).write_text(draft)
 sys.exit(0)
if command=='delete-buffer':sys.exit(0)
if command=='detach-client':stop_client(signal.SIGUSR1);sys.exit(0)
if command=='kill-session':stop_client(signal.SIGTERM);sys.exit(0)
if command=='kill-server':
 if scenario=='cancel_during_cleanup':(root/'cleanup-started').touch();time.sleep(.6)
 if scenario=='server_cleanup_failure':sys.exit(8)
 (root/'server').unlink(missing_ok=True);(root/'server-stopped').touch();sys.exit(0)
if command in ('list-sessions','has-session'):
 if scenario=='verification_failure':print('permission denied',file=sys.stderr);sys.exit(2)
 if not (root/'server').exists():print('no server running',file=sys.stderr);sys.exit(1)
 print('direct: 1 windows');sys.exit(0)
if command=='list-clients':
 if client.exists():print(client.read_text())
 sys.exit(0)
sys.exit(92)
'''


class NativeStartupAudit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='ck-native-audit-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        source = '#!' + sys.executable + '\nFAKE_ROOT=' + repr(str(self.root)) + '\n' + FAKE
        for name in ('tmux', 'codex'):
            path = self.bin / name
            path.write_text(source)
            path.chmod(0o755)
        self.artifacts = []

    def tearDown(self):
        for path in self.root.glob('*.client'):
            try:
                pid = int(path.read_text())
                args = subprocess.run(['ps', '-p', str(pid), '-o', 'command='],
                                      capture_output=True, text=True).stdout
                if str(self.bin / 'tmux') in args:
                    os.kill(pid, signal.SIGTERM)
            except (OSError, ValueError):
                pass
        for path in self.artifacts:
            wrapper = path / 'bin/tmux'
            if (path.name.startswith('ck-native-tty-') and wrapper.is_file()
                    and str(self.bin / 'tmux') in wrapper.read_text()):
                shutil.rmtree(path)

    def run_smoke(self, scenario='ready', *options, interrupt=False, repeat_interrupt=False):
        (self.root / 'config.json').write_text(json.dumps({'scenario': scenario}))
        env = dict(os.environ, PATH=str(self.bin) + ':' + os.environ['PATH'],
                   OPENAI_API_KEY='offline-sentinel-not-a-real-key')
        process = subprocess.Popen([sys.executable, str(SMOKE), '--timeout', '0.8',
                                    '--mode', 'direct', *options], cwd=ROOT, env=env,
                                   text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   start_new_session=True)
        try:
            if interrupt:
                import time
                deadline = time.monotonic() + 6
                while time.monotonic() < deadline:
                    if any(x['command'] == 'capture-pane' for x in self.calls()):
                        os.kill(process.pid, signal.SIGTERM)
                        break
                    if process.poll() is not None:
                        self.fail('Smoke exited before interruption could be exercised')
                    time.sleep(.01)
                else:
                    self.fail('Smoke did not reach terminal verification')
            if repeat_interrupt:
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline and not (self.root / 'cleanup-started').exists():
                    time.sleep(.01)
                self.assertTrue((self.root / 'cleanup-started').exists(), 'Cleanup did not start')
                os.kill(process.pid, signal.SIGTERM)
            stdout, stderr = process.communicate(timeout=15)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGTERM)
            stdout, stderr = process.communicate(timeout=3)
            self.fail('Smoke timed out: ' + stdout + stderr)
        result = subprocess.CompletedProcess(process.args, process.returncode, stdout, stderr)
        match = re.search(r'^Artifacts:\s*(.+)$', stdout, re.M)
        self.artifacts.append(Path(match[1])) if match else None
        return result

    def calls(self):
        path = self.root / 'calls.jsonl'
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def report(self):
        self.assertTrue(self.artifacts, 'No artifact directory reported')
        return json.loads((self.artifacts[-1] / 'report.json').read_text())

    def test_exact_pane_target_uses_session_window_and_pane(self):
        result = self.run_smoke('ready', '--exercise-input')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        pane_calls = [x for x in self.calls() if x['command'] in ('capture-pane', 'paste-buffer')]
        self.assertTrue(pane_calls)
        self.assertTrue(all(x['args'][x['args'].index('-t') + 1] == '=direct:0.0' for x in pane_calls))

    def test_loading_title_waits_until_usable_ui(self):
        result = self.run_smoke('loading_then_ready')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        captures = [x for x in self.calls() if x['command'] == 'capture-pane']
        self.assertGreaterEqual(len(captures), 3)

    def test_launch_failure_still_stops_private_server(self):
        result = self.run_smoke('launch_failure')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('kill-server', [x['command'] for x in self.calls()])

    def test_attach_exit_is_not_visible_success(self):
        result = self.run_smoke('attach_failure')
        self.assertNotEqual(result.returncode, 0, result.stdout)

    def test_daemon_cleanup_failure_cannot_pass(self):
        result = self.run_smoke('daemon_cleanup_failure', '--mode', 'daemon')
        self.assertNotEqual(result.returncode, 0, result.stdout)

    def test_environment_credentials_do_not_reach_native_children(self):
        result = self.run_smoke()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(self.calls())
        self.assertFalse(any(x['credential_present'] for x in self.calls()))


    def test_loading_without_editor_times_out_and_cleans_up(self):
        result = self.run_smoke('loading_forever')
        self.assertNotEqual(result.returncode, 0)
        report = self.report()
        self.assertEqual(report['status'], 'failed')
        self.assertTrue(report['cleanup_complete'])
        self.assertIn('timed out', report['results'][0]['error'])

    def test_split_terminal_query_is_answered(self):
        result = self.run_smoke('split_query')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.root / 'direct.query_ack').exists())

    def test_unsubmitted_multiline_draft_survives_reattach(self):
        result = self.run_smoke('ready', '--exercise-input')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = self.report()
        steps = report['results'][0]['steps']
        self.assertEqual(steps['draft']['status'], 'pass')
        self.assertTrue(steps['draft']['multiline'])
        self.assertFalse(steps['draft']['submitted'])
        self.assertTrue(steps['reattach']['draft_preserved'])
        self.assertEqual(int((self.root / 'direct.attaches').read_text()), 2)
        self.assertTrue(any(x['command'] == 'paste-buffer' and '-r' in x['args'] for x in self.calls()))
        self.assertFalse(any(x['command'] == 'send-keys' or 'Enter' in x['args'] for x in self.calls()))
        self.assertTrue(report['cleanup_complete'])

    def test_detach_drains_pending_terminal_output_before_waiting(self):
        result = self.run_smoke('detach_flush', '--exercise-input')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(self.report()['results'][0]['steps']['reattach']['draft_preserved'])
        self.assertTrue(self.report()['cleanup_complete'])

    def test_draft_wire_is_bracketed_and_contains_no_return(self):
        result = self.run_smoke('ready', '--exercise-input')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        wire = (self.root / 'direct.wire').read_bytes()
        self.assertTrue(wire.startswith(b'\x1b[200~') and wire.endswith(b'\x1b[201~'))
        self.assertNotIn(b'\r', wire)
        self.assertIn(b'CK_NATIVE_DRAFT_A\nCK_NATIVE_DRAFT_B', wire)

    def test_authentication_gate_is_not_automatically_confirmed(self):
        result = self.run_smoke('auth_gate', '--exercise-input')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('authentication/trust', self.report()['results'][0]['error'])
        self.assertFalse(any(x['command'] in ('paste-buffer', 'load-buffer', 'detach-client') for x in self.calls()))

    def test_unrendered_draft_cannot_pass_or_reattach(self):
        result = self.run_smoke('draft_rejected', '--exercise-input')
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('draft', self.report()['results'][0]['steps'])
        self.assertFalse(any(x['command'] == 'detach-client' for x in self.calls()))

    def test_reattach_failure_is_reported_and_cleaned(self):
        result = self.run_smoke('reattach_failure', '--exercise-input')
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('reattach', self.report()['results'][0]['steps'])
        self.assertTrue(self.report()['cleanup_complete'])

    def test_server_cleanup_failure_cannot_pass(self):
        result = self.run_smoke('server_cleanup_failure')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.report()['cleanup_complete'])

    def test_cleanup_verification_error_is_not_server_absence(self):
        result = self.run_smoke('verification_failure')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.report()['cleanup_complete'])

    def test_authentication_after_detach_is_an_explicit_boundary(self):
        result = self.run_smoke('auth_after_detach', '--exercise-input')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('authentication/trust gate appeared', self.report()['results'][0]['error'])
        self.assertNotIn('reattach', self.report()['results'][0]['steps'])

    def test_local_fixture_allows_ui_checks_without_model_requests(self):
        result = self.run_smoke('ready', '--exercise-input', '--local-fixture')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(self.report()['local_fixture']['enabled'])
        self.assertEqual(self.report()['local_fixture']['blocked_model_requests'], 0)
        self.assertTrue(self.report()['cleanup_complete'])

    def test_attempted_model_request_is_refused_and_fails_smoke(self):
        result = self.run_smoke('fixture_model_request', '--local-fixture')
        self.assertNotEqual(result.returncode, 0)
        report = self.report()
        self.assertEqual(report['local_fixture']['blocked_model_requests'], 1)
        self.assertIn('model request attempted', report['error'])
        self.assertTrue(report['cleanup_complete'])

    def test_repeated_sigterm_does_not_interrupt_final_cleanup(self):
        result = self.run_smoke('cancel_during_cleanup', interrupt=True, repeat_interrupt=True)
        self.assertEqual(result.returncode, 143, result.stdout + result.stderr)
        report = self.report()
        self.assertEqual(report['status'], 'cancelled')
        self.assertTrue(report['cleanup_complete'])
        self.assertTrue((self.root / 'server-stopped').exists())

    def test_sigterm_records_cancellation_and_stops_private_server(self):
        result = self.run_smoke('loading_forever', interrupt=True)
        self.assertEqual(result.returncode, 143, result.stdout + result.stderr)
        report = self.report()
        self.assertEqual(report['status'], 'cancelled')
        self.assertTrue(report['cleanup_complete'])
        self.assertTrue((self.root / 'server-stopped').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
