#!/usr/bin/env python3
"""Provider handoff through private fake CLIs and tmux; never calls a model."""
import json
import os
import importlib.util
from pathlib import Path
import pty
import select
import shlex
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import closing
from unittest.mock import patch

from fixture_processes import live_processes, wait_watchers_exited

ROOT = Path(__file__).resolve().parents[1]
SUPERVISOR = ROOT / 'ck-tool-supervisor.py'
SESSION = '21a1e211-6de4-7b12-a07f-217fd0c2cef4'
SECRET = 'PROVIDER_TEST_SECRET_DO_NOT_LOG'
ORIGINAL_PROMPT = 'original task must not be replayed'


class ProviderSupervisorTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(SUPERVISOR.is_file(), 'provider supervisor is missing')
        self.temporary = tempfile.TemporaryDirectory(prefix='ck-provider-supervisor-')
        self.addCleanup(self.temporary.cleanup)
        self.world = Path(self.temporary.name).resolve()
        self.project = self.world / 'project'
        self.home = self.world / 'home'
        self.bin = self.world / 'bin'
        for directory in (self.project, self.home, self.bin, self.project / '.codingkeeper'):
            directory.mkdir(parents=True, exist_ok=True)
        self.owner = str(os.getpid())
        self.generation = 'a' * 32
        self.environment = {k: v for k, v in os.environ.items()
                            if not k.startswith(('CODEX', 'CODEXC', 'CK_PROVIDER', 'TMUX',
                                                 'ANTHROPIC', 'OPENAI', 'OPENCODE', 'PI_',
                                                 'CLAUDE', 'DSH', 'ZCODE', 'XDG_'))}
        self.environment.update(HOME=str(self.home), CODEX_HOME=str(self.home / '.codex'),
                                CLAUDE_CONFIG_DIR=str(self.home / '.claude'),
                                PI_DIR=str(self.home / '.pi/agent'),
                                PI_CODING_AGENT_DIR=str(self.home / '.pi/agent'),
                                OPENCODE_DATA_DIR=str(self.home / '.opencode'),
                                XDG_CONFIG_HOME=str(self.home / '.config'),
                                PATH=str(self.bin) + ':' + os.environ['PATH'],
                                CK_PROVIDER_GENERATION=self.generation,
                                CODEXC_PROVIDER_POLL='0.05', CODEXC_PROVIDER_MAX_RESTARTS='2',
                                CODEXC_PROVIDER_RECOVERY='1',
                                CODEXC_NOTIFY='0', CODEXC_LOG_DIR=str(self.world / 'logs'),
                                AUDIT_WORLD=str(self.world), AUDIT_PROJECT=str(self.project),
                                AUDIT_OWNER=self.owner, AUDIT_TOOL='codex')
        self.process = None
        self.output = None
        self.mock_tmux()
        self.mock_cli()

    def tearDown(self):
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=5)
            # Only PIDs published by our own fake CLI can be cleaned up here.
            for row in self.records():
                if row.get('kind') == 'start':
                    for key in ('pid', 'child'):
                        try:
                            os.kill(row[key], signal.SIGKILL)
                        except ProcessLookupError:
                            pass
            if self.output is not None:
                self.output.close()
            if self.process.stdin is not None:
                self.process.stdin.close()

    def mock_tmux(self):
        path = self.bin / 'tmux'
        path.write_text(r'''#!/usr/bin/env python3
import os,sys
from pathlib import Path
a=sys.argv[1:]; w=Path(os.environ['AUDIT_WORLD'])
if a[0] in ('show-option','show-options'):
 key=a[-1]
 values={'@codexc_owner':os.environ['AUDIT_OWNER'],'@codexc_tool':os.environ['AUDIT_TOOL'],
         '@codexc_project':os.environ['AUDIT_PROJECT']}
 if (w/'wrong-owner').exists(): values['@codexc_owner']='999999999'
 print(values.get(key,''))
elif a[0]=='display-message':
 if 'cursor_flag' in a[-1]:
  owner=os.environ['AUDIT_OWNER']
  print('\t'.join(['%17',owner,'wrong' if (w/'wrong-owner').exists() else owner,'codex',os.environ['AUDIT_PROJECT'],'0','2','0','1']))
 else:print(os.environ['AUDIT_PROJECT'] if 'pane_current_path' in a[-1] else '%17')
elif a[0]=='capture-pane':
 if (w/'fixture-screen').exists():print((w/'fixture-screen').read_text())
 else:print('esc to interrupt' if (w/'busy').exists() else 'Ask Codex to do anything\nctrl+p commands')
elif a[0]=='send-keys':
 with (w/'keys').open('a') as f: f.write(repr(a)+'\n')
''')
        path.chmod(0o755)

    def mock_cli(self):
        (self.world / 'child.py').write_text(r'''import os,signal,time
from pathlib import Path
p=Path(os.environ['AUDIT_WORLD'])/'child-stopped'
def stop(s,f):
 with p.open('a') as o:o.write(str(os.getpid())+'\n')
 raise SystemExit(0)
signal.signal(signal.SIGTERM,stop)
signal.signal(signal.SIGINT,stop)
signal.signal(signal.SIGHUP,stop)
(p.parent/('child-ready-'+str(os.getpid()))).touch()
while True:time.sleep(.05)
''')
        code = r'''#!PYTHON
import json,os,signal,socket,sqlite3,subprocess,sys,time
from contextlib import closing
from pathlib import Path
w=Path(os.environ['AUDIT_WORLD'])
def record(row):
 with (w/'processes.jsonl').open('a') as f: f.write(json.dumps(row)+'\n')
if '--help' in sys.argv:
 record({'kind':'probe','argv':sys.argv[1:]})
 print('--no-daemon --standalone --resume --session --session-id --continue --param --data' + (' --remote' if os.environ.get('AUDIT_NATIVE_TRANSPORT') else ''));sys.exit(0)
# Keep a real correlated WebSocket exchange alive. A byte probe followed
# by EOF is a disconnected pane and must never authorize a provider swap.
def receive_until(connection, marker):
 data=b''
 while marker not in data:
  part=connection.recv(4096)
  if not part or len(data)>8192:raise ValueError('incomplete native handshake')
  data+=part
 return data
if sys.argv[1:2] == ['app-server']:
 path=sys.argv[sys.argv.index('--listen')+1].removeprefix('unix://')
 settings=(Path(os.environ['CODEX_HOME'])/'config.toml').read_text()
 version='new' if 'https://new.invalid' in settings else 'old'
 record({'kind':'native-start','pid':os.getpid(),'backend':version,'socket':path})
 if (w/'fail-native-restart').exists():sys.exit(9)
 server=socket.socket(socket.AF_UNIX);server.bind(path);server.listen(5);server.settimeout(.05)
 stopped=False
 def native_stop(*args):
  global stopped
  stopped=True
 for sig in (signal.SIGTERM,signal.SIGINT,signal.SIGHUP):signal.signal(sig,native_stop)
 try:
  while not stopped:
   try:connection,_=server.accept()
   except socket.timeout:continue
   with connection:
    connection.settimeout(3)
    receive_until(connection,b'\r\n\r\n')
    path_id=os.environ['AUDIT_SESSION_SOURCE']
    thread=dict(id=json.loads(Path(path_id).read_text().splitlines()[0])['payload']['id'],
                source='cli',cwd=os.getcwd(),path=path_id)
    reply=json.dumps(dict(id=1,result=dict(thread=thread))).encode()
    connection.sendall(b'HTTP/1.1 101 Switching Protocols\r\nX-Test: '+version.encode()+
                       b'\r\n\r\n\x81\x7e'+len(reply).to_bytes(2,'big')+reply)
    connection.settimeout(.05)
    while not stopped and not (w/'disconnect').exists():
     try:
      if not connection.recv(4096):break
     except socket.timeout:pass
 finally:
  server.close();Path(path).unlink(missing_ok=True)
  record({'kind':'native-stop','pid':os.getpid()})
 sys.exit(0)
backend=None
if '--remote' in sys.argv:
 path=sys.argv[sys.argv.index('--remote')+1].removeprefix('unix://')
 connection=socket.socket(socket.AF_UNIX)
 connection.settimeout(3);connection.connect(path)
 request=json.dumps(dict(id=1,method='thread/start',params={})).encode()
 mask=b'abcd'
 connection.sendall(b'GET / HTTP/1.1\r\nUpgrade: websocket\r\n\r\n'+bytes([0x81,128+len(request)])+
                    mask+bytes(x^mask[i%4] for i,x in enumerate(request)))
 backend=receive_until(connection,b'\r\n\r\n').split(b'X-Test: ')[1].split(b'\r\n')[0].decode()
if len(sys.argv)>1 and sys.argv[1]=='api':
 if '/openapi.json' in sys.argv:
  print(json.dumps({'paths':{'/api/session/{sessionID}/model':{'post':{'operationId':'session.switchModel'}}}}))
  sys.exit(0)
 if 'session.switchModel' in sys.argv:
  sid=sys.argv[sys.argv.index('--param')+1].split('=',1)[1]
  model=json.loads(sys.argv[sys.argv.index('--data')+1])['model']
  if os.environ.get('AUDIT_BLOCK_MODEL_SWITCH') == '1':
   marker=w/'model-switch-entered'; marker.touch()
   deadline=time.monotonic()+5
   while not (w/'model-switch-release').exists() and time.monotonic()<deadline: time.sleep(.01)
  directory=Path(os.environ.get('OPENCODE_DATA_DIR') or str(Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')/'opencode'))
  if not os.environ.get('AUDIT_API_NO_WRITE'):
   with closing(sqlite3.connect(directory/'opencode.db')) as db, db:
    db.execute('UPDATE session_v2 SET model=? WHERE id=?',(json.dumps(model),sid))
  record({'kind':'model-switch','session':sid,'model':model})
  sys.exit(0)
 sys.exit(2)
child=subprocess.Popen([sys.executable,str(w/'child.py')])
session_source=os.environ.get('AUDIT_SESSION_SOURCE')
session_handle=open(session_source,'rb') if session_source else None
def stop(signum,frame):
 record({'kind':'stop','pid':os.getpid(),'signal':signum})
 if os.environ.get('AUDIT_EXIT_OUTPUT'):
  data=b'x'*262144
  while data:data=data[os.write(1,data):]
  record({'kind':'terminal-exit-drained','pid':os.getpid()})
 raise SystemExit(0)
signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
record({'kind':'start','pid':os.getpid(),'child':child.pid,'argv':sys.argv[1:],'backend':backend})
print('Ask Codex to do anything\nctrl+p commands',flush=True)
while True:
 if (w/'expect-reconnect').exists():
  import tty,select
  tty.setraw(0)
  (w/'listening').touch()
  if select.select([0],[],[],.04)[0]:
   keys=os.read(0,1024)
   with (w/'native-keys').open('ab') as f:f.write(keys)
   if keys==b'\x12':
    connection.close()
    connection=socket.socket(socket.AF_UNIX);connection.settimeout(3);connection.connect(path)
    req=json.dumps(dict(id=1,method='thread/resume',params={'threadId':json.loads(Path(session_source).read_text().splitlines()[0])['payload']['id']})).encode()
    connection.sendall(b'GET / HTTP/1.1\r\nUpgrade: websocket\r\n\r\n'+bytes([0x81,128+len(req)])+mask+bytes(x^mask[i%4] for i,x in enumerate(req)))
    receive_until(connection,b'\r\n\r\n')
    (w/'fixture-screen').write_text('» Ask Codex to do anything\n\n  model · /work\n  ? for shortcuts')
 if (w/'exit-cli').exists():
  child.terminate();child.wait(timeout=2);sys.exit(23)
 time.sleep(.025)
'''.replace('PYTHON', sys.executable)
        for tool in ('codex', 'claude', 'pi', 'opencode'):
            path = self.bin / tool
            path.write_text(code)
            path.chmod(0o755)

    def records(self):
        path = self.world / 'processes.jsonl'
        if not path.exists():
            return []
        rows = []
        for line in path.read_text().splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass  # the fake process may still be appending its last line
        return rows

    def starts(self):
        return [row for row in self.records() if row.get('kind') == 'start']

    def wait_for(self, condition, explanation, timeout=7):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            if condition():
                return
            if self.process is not None and self.process.poll() is not None:
                break
            time.sleep(.025)
        log = self.world / 'supervisor.log'
        self.fail(explanation + '\n' + (log.read_text() if log.exists() else '') +
                  '\nprocesses=' + repr(self.records()))

    def configure(self, tool='codex', endpoint='old'):
        self.tool = tool
        self.environment['AUDIT_TOOL'] = tool
        if tool == 'codex':
            path = self.home / '.codex/config.toml'
            text = ('model_provider="custom"\nmodel="test-model"\n'
                    '[model_providers.custom]\nname="custom"\nwire_api="responses"\n'
                    f'base_url="https://{endpoint}.invalid/v1"\nexperimental_bearer_token="{SECRET}"\n'
                    '[model_providers.pinned]\nname="pinned"\nwire_api="responses"\n'
                    'base_url="https://pinned.invalid/v1"\n')
        elif tool == 'claude':
            path = self.home / '.claude/settings.json'
            text = json.dumps({'model': 'test-model', 'env': {
                'ANTHROPIC_BASE_URL': f'https://{endpoint}.invalid', 'ANTHROPIC_AUTH_TOKEN': SECRET}})
        elif tool == 'pi':
            path = self.home / '.pi/agent/models.json'
            path.parent.mkdir(parents=True, exist_ok=True)
            (path.parent / 'settings.json').write_text(json.dumps({'defaultProvider': 'custom', 'defaultModel': 'test-model'}))
            text = json.dumps({'providers': {'custom': {'baseUrl': f'https://{endpoint}.invalid',
                               'apiKey': SECRET, 'models': [{'id': 'test-model'}]}}})
        else:
            path = self.home / '.config/opencode/opencode.json'
            text = json.dumps({'model': 'custom/test-model', 'provider': {'custom': {
                'options': {'baseURL': f'https://{endpoint}.invalid', 'apiKey': SECRET}}}})
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + '.new')
        temporary.write_text(text)
        temporary.replace(path)
        self.config = path
        return path

    def opencode_directory(self):
        return Path(self.environment.get('OPENCODE_DATA_DIR') or
                    str(Path(self.environment.get('XDG_DATA_HOME') or self.home / '.local/share') / 'opencode'))

    def source(self, tool='codex', project=None, child=False):
        project = project or self.project
        if tool == 'codex':
            path = self.home / '.codex/sessions/2026/11/16' / f'rollout-{SESSION}.jsonl'
            row = {'type': 'session_meta', 'payload': {'id': SESSION, 'cwd': str(project),
                   'source': {'subagent': {}} if child else 'cli'}}
        elif tool == 'claude':
            munged = str(project).replace('/', '-').replace('.', '-')
            path = self.home / '.claude/projects' / munged / 'session.jsonl'
            row = {'type': 'user', 'cwd': str(project), 'sessionId': SESSION,
                   'isSidechain': child, 'message': {'role': 'user', 'content': 'task'}}
        elif tool == 'pi':
            munged = '-' + str(project).replace('/', '-') + '-'
            path = self.home / '.pi/agent/sessions' / munged / 'session.jsonl'
            row = {'type': 'session', 'id': SESSION, 'cwd': str(project)}
        else:
            path = self.opencode_directory() / 'opencode.db'
            path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(path)) as conn, conn:
                conn.execute('CREATE TABLE IF NOT EXISTS session_v2 (id TEXT,directory TEXT,time_updated INTEGER,model TEXT)')
                conn.execute('CREATE TABLE IF NOT EXISTS session_message (session_id TEXT,type TEXT,seq INTEGER,data TEXT)')
                conn.execute('INSERT INTO session_v2 VALUES (?,?,?,?)',
                             (SESSION, str(project), 1, json.dumps({'providerID': 'persisted-old', 'id': 'old-model'})))
            self.session_source = SESSION
            self.environment['AUDIT_SESSION_SOURCE'] = str(path)
            return SESSION
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(row) + '\n')
        self.session_source = str(path)
        self.environment['AUDIT_SESSION_SOURCE'] = str(path)
        return str(path)

    def start(self, tool='codex', args=(), pin_opencode=True, pin_native_session=True):
        self.configure(tool)
        self.source(tool)
        if tool == 'opencode' and pin_opencode and not any(
                value in ('--session', '-s') or value.startswith(('--session=', '-s=')) for value in args):
            args = ('--session', SESSION, *args)
        if tool in ('claude', 'pi') and pin_native_session and not any(
                value in ('--session-id', '--session', '--resume', '-r', '--continue', '-c') or
                value.startswith(('--session-id=', '--session=', '--resume=')) for value in args):
            args = ('--session-id', SESSION, *args)
        self.output = (self.world / 'supervisor.log').open('w')
        self.process = subprocess.Popen([sys.executable, str(getattr(self, 'supervisor_entry', SUPERVISOR)), tool, '%17', self.owner,
                                         '--', str(self.bin / tool), *args, ORIGINAL_PROMPT],
                                        cwd=self.project, env=self.environment, stdout=self.output,
                                        stderr=subprocess.STDOUT, stdin=subprocess.PIPE, start_new_session=True)
        self.wait_for(lambda: len(self.starts()) == 1, 'initial CLI did not start')
        child_ready = self.world / ('child-ready-' + str(self.starts()[0]['child']))
        self.wait_for(child_ready.exists, 'CLI descendant did not install its signal handlers')
        if self.environment.get('AUDIT_NATIVE_TRANSPORT'):
            binding = self.project / '.codingkeeper/session-17.json'
            self.wait_for(lambda: json.loads(binding.read_text()).get('source') == self.session_source,
                          'fixture never confirmed its native conversation')

    def event(self, text='usage limit exhausted', source=None, token='event-1', state='error', **env):
        args = [sys.executable, str(SUPERVISOR), 'record', self.tool, '%17', self.owner,
                str(source or self.session_source), token, state]
        result = subprocess.run(args, cwd=self.project, env=dict(self.environment, **env), input=text,
                                text=True, capture_output=True, timeout=5)
        self.assertIn(result.returncode, (0, 75), result.stdout + result.stderr)
        return result

    def unchanged(self, count=1):
        time.sleep(.4)
        self.assertEqual(len(self.starts()), count, self.records())
        self.assertIsNone(self.process.poll(), (self.world / 'supervisor.log').read_text())

    def exercise_recovery(self, tool):
        # Bind these fixture sessions explicitly; separate allocator tests below
        # cover fresh managed panes and ambiguous --continue invocations.
        args = ('--session-id', SESSION) if tool in ('claude', 'pi') else ()
        self.start(tool, args=args)
        previous = self.starts()[0]
        self.event()
        self.unchanged()
        self.configure(tool, 'new')
        self.wait_for(lambda: len(self.starts()) == 2, tool + ' was not resumed on the new provider')
        args = self.starts()[1]['argv']
        self.assertIn(SESSION if tool != 'pi' else self.session_source, args)
        self.assertNotIn('--last', args)
        self.assertNotIn(ORIGINAL_PROMPT, args)
        self.assertIn('continue', args)
        if tool == 'codex':
            self.assertIn('--no-daemon', args)
        if tool == 'opencode':
            self.assertIn('--standalone', args)
            switched = [row for row in self.records() if row.get('kind') == 'model-switch']
            self.assertEqual(len(switched), 1)
            self.assertEqual(switched[0]['session'], SESSION)
            self.assertEqual(switched[0]['model'], {'providerID': 'custom', 'id': 'test-model'})
        self.wait_for(lambda: any(row.get('kind') == 'stop' and row['pid'] == previous['pid']
                                 for row in self.records()), 'old owned CLI was not stopped')
        stopped = self.world / 'child-stopped'
        self.wait_for(lambda: stopped.exists() and str(previous['child']) in stopped.read_text().splitlines(),
                      'old CLI descendant survived the provider handoff')
        self.unchanged(2)
        state = self.project / '.codingkeeper/provider-17.json'
        evidence = (self.world / 'supervisor.log').read_text() + (state.read_text() if state.exists() else '')
        self.assertNotIn(SECRET, evidence)

    def test_provider_replacement_drains_owned_cli_terminal_exit_output(self):
        self.environment['AUDIT_EXIT_OUTPUT'] = '1'
        self.start('pi')
        previous = self.starts()[0]['pid']
        self.event()
        self.configure('pi', 'new')
        self.wait_for(lambda: len(self.starts()) == 2, 'PTY exit output blocked provider replacement')
        self.assertTrue(any(row.get('kind') == 'terminal-exit-drained' and row.get('pid') == previous
                            for row in self.records()), 'old CLI exit output was killed before being drained')

    def test_supervisor_shutdown_drains_owned_cli_terminal_exit_output(self):
        self.environment['AUDIT_EXIT_OUTPUT'] = '1'
        self.start('pi')
        previous = self.starts()[0]['pid']
        self.process.terminate()
        self.process.wait(timeout=6)
        self.assertEqual(self.process.returncode, 143, (self.world / 'supervisor.log').read_text()[-800:])
        self.assertTrue(any(row.get('kind') == 'terminal-exit-drained' and row.get('pid') == previous
                            for row in self.records()), 'shutdown left native terminal output undrained')
        self.assertFalse((self.project / '.codingkeeper/provider-supervisor-17.json').exists())

    def test_owned_cli_reaping_is_bounded_when_kernel_never_reports_exit(self):
        spec = importlib.util.spec_from_file_location('ck_supervisor_bounded_stop', SUPERVISOR)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        def unreaped(pid, options):
            self.assertEqual(pid, 424242)
            self.assertEqual(options, os.WNOHANG, 'stopping an owned CLI must never block in waitpid')
            return 0, 0
        with patch.object(module.os, 'killpg'), patch.object(module.os, 'waitpid', side_effect=unreaped), \
                patch.object(module.time, 'sleep'), patch.object(module.time, 'monotonic', side_effect=[0, 4, 4, 8]):
            with self.assertRaises(subprocess.TimeoutExpired):
                module.stop(424242)

    def test_stop_failure_still_removes_owned_supervisor_state(self):
        launcher = self.world / 'supervisor-stop-failure.py'
        launcher.write_text(
            'import importlib.util,subprocess,sys\n'
            f'spec=importlib.util.spec_from_file_location("ck_stop_failure",{str(SUPERVISOR)!r})\n'
            'm=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)\n'
            'real_stop=m.stop\n'
            'def stop(child, master=None):\n'
            ' real_stop(child, master)\n'
            ' raise subprocess.TimeoutExpired("owned CLI did not reap",3)\n'
            'm.stop=stop\n'
            'sys.exit(m.main())\n')
        self.supervisor_entry = launcher
        self.start()
        (self.world / 'exit-cli').touch()
        self.wait_for(lambda: self.process.poll() is not None, 'stop failure left supervisor alive')
        self.assertNotEqual(self.process.returncode, 0)
        self.assertFalse((self.project / '.codingkeeper/provider-17.json').exists(),
                         'failed stop must still remove this supervisor event')
        self.assertFalse((self.project / '.codingkeeper/provider-supervisor-17.json').exists(),
                         'failed stop must still remove this supervisor control')

    def test_codex_exact_resume_and_owned_tree_replacement(self):
        self.exercise_recovery('codex')

    def test_dead_relay_is_replaced_in_place_even_when_paused_and_provider_recovery_off(self):
        self.environment.update(AUDIT_NATIVE_TRANSPORT='1', CODEXC_PROVIDER_RECOVERY='0',
                                CODEXC_PROVIDER_POLL='60')
        halt = self.project / '.codingkeeper/loop.halt'
        halt.write_text('operator pause')
        self.start(args=('--no-daemon',))
        state = self.project / '.codingkeeper/session-17.json'
        control = state.with_name('provider-supervisor-17.json')
        old = json.loads(state.read_text())
        os.kill(old['observer'], signal.SIGKILL)
        self.wait_for(lambda: json.loads(state.read_text()).get('observer') not in (None, old['observer']),
                      'observer was not reaped and replaced', timeout=5)
        self.wait_for(lambda: json.loads(control.read_text()).get('phase') == 'waiting_transport',
                      'missing native thread confirmation must not report active')
        self.assertNotEqual(old['attempt'], json.loads(state.read_text())['attempt'])
        self.assertEqual(halt.read_text(), 'operator pause')
        self.assertEqual(len([r for r in self.records() if r.get('kind') == 'native-start']), 1)
        self.assertFalse((self.world / 'keys').exists())
        self.unchanged()

    def test_heal_dead_observer_reconnects_same_cli_after_user_guards(self):
        self.environment.update(AUDIT_NATIVE_TRANSPORT='1', CODEXC_PROVIDER_RECOVERY='0')
        (self.world / 'expect-reconnect').touch()
        self.start(args=('--no-daemon',))
        self.wait_for((self.world / 'listening').exists, 'fake PTY not ready')
        screen = self.world / 'fixture-screen'
        empty = '» Ask Codex to do anything\n\n  model · /work\n  ⌃r reconnect · ⌃c quit'
        screen.write_text(empty.replace('Ask Codex to do anything', 'draft'))
        state = self.project / '.codingkeeper/session-17.json'
        first = json.loads(state.read_text())
        os.kill(first['observer'], signal.SIGKILL)
        self.wait_for(lambda: json.loads(state.read_text()).get('observer') not in (None, first['observer']), 'no replacement')
        keys = self.world / 'native-keys'
        time.sleep(3.2)
        self.assertFalse(keys.exists())
        halt = state.with_name('loop.halt')
        self.assertFalse(halt.exists())
        halt.write_text('operator pause')
        screen.write_text(empty)
        time.sleep(.6)
        self.assertFalse(keys.exists())
        self.assertEqual(halt.read_text(), 'operator pause')
        (self.world / 'wrong-owner').touch()
        halt.unlink()
        time.sleep(.6)
        self.assertFalse(keys.exists())
        (self.world / 'wrong-owner').unlink()
        self.wait_for(lambda: json.loads(state.read_text()).get('recovered'), 'did not reconnect', timeout=12)
        recovered = json.loads(state.read_text())
        self.assertEqual(keys.read_bytes(), b'\x12')
        self.assertEqual(recovered['source'], first['source'])
        self.assertEqual(recovered['thread_id'], first['thread_id'])
        self.assertFalse(recovered.get('disconnect'))
        self.assertFalse(halt.exists())
        self.unchanged()

    def test_disconnected_native_pane_never_restarts_for_provider_update(self):
        self.environment['AUDIT_NATIVE_TRANSPORT'] = '1'
        self.start(args=('--no-daemon',))
        (self.world / 'disconnect').touch()
        control = self.project / '.codingkeeper/provider-supervisor-17.json'
        self.wait_for(lambda: json.loads(control.read_text()).get('phase') == 'waiting_transport',
                      'socket EOF did not block automation')
        state = self.project / '.codingkeeper'
        halt = state / 'loop.halt'
        self.assertFalse(halt.exists(), 'a recoverable disconnect must keep the worker reservation')
        binding = state / 'session-17.json'
        self.wait_for(lambda: json.loads(binding.read_text()).get('recovered') or
                      json.loads(binding.read_text()).get('disconnect'),
                      'transport loss was neither retained nor recovered', timeout=8)
        self.event()
        self.configure(endpoint='new')
        self.unchanged()
        self.assertEqual(json.loads(control.read_text())['phase'], 'waiting_transport' if
                         json.loads(binding.read_text()).get('disconnect') else 'active')
        self.assertFalse((self.world / 'keys').exists())

    def test_native_provider_recovery_refreshes_backend_only_after_user_guards(self):
        self.environment['AUDIT_NATIVE_TRANSPORT'] = '1'
        self.start(args=('--no-daemon',))
        first = self.starts()[0]
        binding = self.project / '.codingkeeper/session-17.json'
        old_attempt = json.loads(binding.read_text())['attempt']
        native_starts = lambda: [row for row in self.records() if row.get('kind') == 'native-start']
        self.assertEqual(first['backend'], 'old')
        (self.world / 'busy').touch()
        self.event()
        self.configure(endpoint='new')
        self.unchanged()
        self.assertEqual(len(native_starts()), 1, 'busy panes must keep their current native server')
        halt = self.project / '.codingkeeper/loop.halt'
        halt.write_text('manual stop')
        (self.world / 'busy').unlink()
        self.unchanged()
        self.assertEqual(len(native_starts()), 1, 'a manual halt must not restart the native backend')
        halt.unlink()
        self.wait_for(lambda: len(self.starts()) == 2, 'native exact-session resume never started')
        resumed = self.starts()[1]
        self.assertEqual(resumed['backend'], 'new', 'resume reconnected to cached provider settings')
        self.assertIn(SESSION, resumed['argv'])
        self.assertIn('continue', resumed['argv'])
        self.assertNotIn(ORIGINAL_PROMPT, resumed['argv'])
        self.assertNotEqual(old_attempt, json.loads(binding.read_text())['attempt'])
        self.assertEqual(len(native_starts()), 2)
        old_native = native_starts()[0]
        self.wait_for(lambda: not live_processes({old_native['pid'], first['pid'], first['child']}),
                      'old native server or CLI tree survived recovery')
        self.assertFalse(Path(old_native['socket']).exists())
        self.unchanged(2)

    def test_native_recovery_start_failure_cleans_up_without_spawning_a_stale_resume(self):
        self.environment['AUDIT_NATIVE_TRANSPORT'] = '1'
        self.start(args=('--no-daemon',))
        self.event()
        (self.world / 'fail-native-restart').touch()
        self.configure(endpoint='new')
        self.wait_for(lambda: self.process.poll() is not None,
                      'failed replacement backend did not terminate boundedly')
        self.assertEqual(self.process.returncode, 1)
        self.assertEqual(len(self.starts()), 1, 'a stale backend must not launch another TUI')
        native = [row for row in self.records() if row.get('kind') == 'native-start']
        self.assertEqual(len(native), 2)
        self.assertFalse(live_processes({row['pid'] for row in native}))
        self.assertTrue(all(not Path(row['socket']).exists() for row in native))
        self.assertFalse((self.project / '.codingkeeper/provider-supervisor-17.json').exists())
        self.assertFalse((self.project / '.codingkeeper/provider-17.json').exists())
        log = (self.world / 'supervisor.log').read_text()
        self.assertNotIn('Bad file descriptor', log)
        self.assertNotIn(SECRET, log)

    def test_claude_exact_resume_and_owned_tree_replacement(self):
        self.exercise_recovery('claude')

    def test_pi_exact_resume_and_owned_tree_replacement(self):
        self.exercise_recovery('pi')

    def test_opencode_exact_resume_and_owned_tree_replacement(self):
        self.exercise_recovery('opencode')

    def test_unchanged_quota_and_unrelated_failure_never_restart(self):
        self.start()
        self.event()
        self.unchanged()
        self.event('compiler error in application source', token='event-2')
        self.configure(endpoint='new')
        self.unchanged()

    def test_invalid_config_preserves_live_cli_until_fixed(self):
        self.start()
        self.event()
        self.config.write_text('model_provider = [ invalid')
        self.unchanged()
        self.configure(endpoint='fixed')
        self.wait_for(lambda: len(self.starts()) == 2, 'valid new provider was not retried after a partial write')

    def test_explicit_provider_override_neither_restarts_nor_suppresses_continue(self):
        self.start(args=('-c', 'model_provider="pinned"'))
        self.configure(endpoint='new')
        result = self.event()
        self.assertEqual(result.returncode, 0, 'pinned provider incorrectly suppressed the existing watcher')
        self.unchanged()

    def test_explicit_model_still_allows_endpoint_recovery(self):
        self.start(args=('-m', 'chosen-model'))
        self.event()
        self.configure(endpoint='new')
        self.wait_for(lambda: len(self.starts()) == 2, 'a fixed model incorrectly pinned the old endpoint')
        args = self.starts()[1]['argv']
        self.assertIn('chosen-model', args)
        self.assertIn(SESSION, args)

    def test_malformed_session_header_keeps_original_cli_alive(self):
        self.start()
        Path(self.session_source).write_text(json.dumps({'type': 'session_meta', 'payload': []}) + '\n')
        self.event()
        self.configure(endpoint='new')
        self.unchanged()

    def test_corrupt_opencode_session_database_keeps_original_cli_alive(self):
        self.start('opencode')
        (self.opencode_directory() / 'opencode.db').write_text('not a sqlite database')
        self.event()
        self.configure('opencode', 'new')
        self.unchanged()

    def test_codex_subagent_cannot_replace_original_conversation(self):
        self.start()
        self.source(child=True)
        self.event()
        self.configure(endpoint='new')
        self.unchanged()

    def test_busy_pane_and_manual_halt_defer_handoff(self):
        self.start()
        (self.world / 'busy').touch()
        self.event()
        self.configure(endpoint='new')
        self.unchanged()
        halt = self.project / '.codingkeeper/loop.halt'
        halt.write_text('manual stop')
        (self.world / 'busy').unlink()
        self.unchanged()
        halt.unlink()
        self.wait_for(lambda: len(self.starts()) == 2, 'idle authorized pane did not resume after manual hold cleared')

    def test_manual_halt_during_resume_preparation_cancels_handoff(self):
        self.environment['AUDIT_BLOCK_MODEL_SWITCH'] = '1'
        self.start('opencode')
        self.event()
        self.configure('opencode', 'new')
        entered = self.world / 'model-switch-entered'
        self.wait_for(entered.exists, 'resume preparation did not reach the controlled pause')
        (self.project / '.codingkeeper/loop.halt').write_text('manual stop')
        (self.world / 'model-switch-release').touch()
        time.sleep(1)
        self.unchanged()

    def test_wrong_owner_generation_and_cross_project_are_rejected(self):
        self.start()
        self.configure(endpoint='new')
        self.event(CK_PROVIDER_GENERATION='b' * 32)
        self.unchanged()
        other = self.world / 'other-project'
        other.mkdir()
        self.event(source=self.source(project=other), token='event-2')
        self.unchanged()
        self.source()
        (self.world / 'wrong-owner').touch()
        self.event(token='event-3')
        self.unchanged()
        (self.world / 'wrong-owner').unlink()
        self.event(token='event-4')
        self.wait_for(lambda: len(self.starts()) == 2, 'valid owner/session handoff was not accepted')

    def test_restart_budget_and_consumed_event_prevent_ping_pong(self):
        self.environment['CODEXC_PROVIDER_MAX_RESTARTS'] = '1'
        self.start()
        self.event()
        self.configure(endpoint='second')
        self.wait_for(lambda: len(self.starts()) == 2, 'first changed provider was not resumed')
        self.configure(endpoint='third')
        self.unchanged(2)
        self.event('connection refused', token='event-2')
        self.unchanged(2)

    def test_unsent_draft_and_later_input_preserve_user_control(self):
        self.start()
        self.process.stdin.write(b'draft that must survive')
        self.process.stdin.flush()
        time.sleep(.1)
        self.event()
        self.configure(endpoint='new')
        self.unchanged()
        self.process.stdin.write(b'\x15')  # clear the unsent draft in the TUI
        self.process.stdin.flush()
        self.unchanged()  # typing after an error makes that error obsolete
        self.event(token='event-2')
        self.wait_for(lambda: len(self.starts()) == 2, 'a fresh error on an empty composer did not recover')

    def test_duplicate_error_cannot_overwrite_later_submitted_user_input(self):
        self.start()
        self.event()
        path = self.project / '.codingkeeper/provider-17.json'
        observed = json.loads(path.read_text())['observed_at']
        self.process.stdin.write(b'a new user task\r')
        self.process.stdin.flush()
        time.sleep(.1)
        self.configure(endpoint='new')
        self.event()  # the old watcher's cooldown republishes the same event
        self.assertEqual(json.loads(path.read_text())['observed_at'], observed)
        self.unchanged()
        self.event(token='event-2')
        self.wait_for(lambda: len(self.starts()) == 2, 'a new error after user input did not recover')

    def test_opencode_api_success_without_persisted_selection_keeps_original_cli(self):
        self.environment['AUDIT_API_NO_WRITE'] = '1'
        self.start('opencode')
        self.event()
        self.configure('opencode', 'new')
        attempts = lambda: [row for row in self.records() if row.get('kind') == 'model-switch']
        self.wait_for(lambda: len(attempts()) == 1, 'OpenCode did not attempt its native model switch')
        self.unchanged()
        self.assertEqual(len(attempts()), 1, 'failed native preflight repeated without a new event or configuration')
        self.event(token='event-2')
        self.wait_for(lambda: len(attempts()) == 2, 'a new provider error could not retry the local preflight')
        self.unchanged()
        self.assertEqual(len(attempts()), 2, 'fresh event caused unbounded local preflight retries')

    def test_natural_exit_returns_cli_status_without_restart(self):
        self.start()
        (self.world / 'exit-cli').touch()
        self.assertEqual(self.process.wait(timeout=5), 23)
        self.assertEqual(len(self.starts()), 1)

    def test_opencode_new_tui_gets_a_pane_owned_id_before_launch(self):
        self.start('opencode', pin_opencode=False)
        first = self.starts()[0]
        args = first['argv']
        self.assertIn('--session', args)
        session_id = args[args.index('--session') + 1]
        self.assertRegex(session_id, r'^ses_[A-Za-z0-9_-]{16,}$')
        control = json.loads((self.project / '.codingkeeper/provider-supervisor-17.json').read_text())
        self.assertEqual(control.get('session_id'), session_id)
        event_path = self.project / '.codingkeeper/provider-17.json'
        before = event_path.read_bytes()
        self.event('provider event from a different project session', source='ses_wrong_session')
        self.assertEqual(event_path.read_bytes(), before,
                         'a non-bound OpenCode session must not change pane event state')

    def test_claude_and_pi_noninteractive_commands_do_not_allocate_tui_sessions(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('ck_native_session_probe', SUPERVISOR)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for tool in ('claude', 'pi'):
            with self.subTest(tool=tool):
                self.assertEqual(module.native_session(tool, [tool, '--print', 'one shot'], str(self.project)), ('', False))

    def test_claude_fresh_managed_tui_gets_a_supervisor_owned_session_id(self):
        self.start('claude', pin_native_session=False)
        args = self.starts()[0]['argv']
        self.assertIn('--session-id', args)
        session_id = args[args.index('--session-id') + 1]
        self.assertRegex(session_id, r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
        control = json.loads((self.project / '.codingkeeper/provider-supervisor-17.json').read_text())
        self.assertEqual(control.get('session_id'), session_id)
        self.assertTrue(control.get('session_pending'))

    def test_pi_fresh_managed_tui_gets_a_supervisor_owned_session_id(self):
        self.start('pi', pin_native_session=False)
        args = self.starts()[0]['argv']
        self.assertIn('--session-id', args)
        session_id = args[args.index('--session-id') + 1]
        self.assertRegex(session_id, r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
        control = json.loads((self.project / '.codingkeeper/provider-supervisor-17.json').read_text())
        self.assertEqual(control.get('session_id'), session_id)
        self.assertTrue(control.get('session_pending'))

    def assert_ambiguous_continue_unbound(self, tool):
        self.start(tool, args=('--continue',), pin_native_session=False)
        control = json.loads((self.project / '.codingkeeper/provider-supervisor-17.json').read_text())
        self.assertNotIn('session_id', control)
        event_path = self.project / '.codingkeeper/provider-17.json'
        before = event_path.read_bytes()
        self.event('ambiguous continued session must remain unbound')
        self.assertEqual(event_path.read_bytes(), before)

    def assert_native_event_is_bound(self, tool, *, native_directory=False):
        self.start(tool)
        control = json.loads((self.project / '.codingkeeper/provider-supervisor-17.json').read_text())
        session_id = control['session_id']
        if tool == 'claude':
            directory = self.home / '.claude/projects' / str(self.project).replace('/', '-').replace('.', '-')
            row = {'type': 'user', 'sessionId': session_id, 'cwd': str(self.project),
                   'message': {'role': 'user', 'content': 'task'}}
            mismatch = dict(row, sessionId='wrong-native-session')
        else:
            suffix = '--' if native_directory else '-'
            directory = self.home / '.pi/agent/sessions' / ('-' + str(self.project).replace('/', '-') + suffix)
            row = {'type': 'session', 'id': session_id, 'cwd': str(self.project)}
            mismatch = dict(row, id='wrong-native-session')
        directory.mkdir(parents=True, exist_ok=True)
        source = directory / (session_id + '.jsonl')
        source.write_text(json.dumps(row) + '\n')
        wrong = directory / 'wrong-session.jsonl'
        wrong.write_text(json.dumps(mismatch) + '\n')
        import importlib.util
        spec = importlib.util.spec_from_file_location('ck_supervisor_event_probe', SUPERVISOR)
        supervisor_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(supervisor_module)
        with patch.dict(os.environ, self.environment):
            self.assertEqual(supervisor_module._native_session_file_id(tool, str(source), str(self.project)), session_id)
            self.assertNotEqual(supervisor_module._native_session_file_id(tool, str(wrong), str(self.project)), session_id)
        event_path = self.project / '.codingkeeper/provider-17.json'
        before = event_path.read_bytes()
        self.event('wrong session must not mutate the bound pane event', source=str(wrong))
        self.assertEqual(event_path.read_bytes(), before)
        self.event('usage limit exhausted on the exact bound session', source=str(source), token='exact-event')
        self.configure(tool, 'new')
        self.wait_for(lambda: len(self.starts()) == 2,
                      tool + ' exact bound session was not resumed; event=' +
                      (event_path.read_text() if event_path.exists() else '<missing>') +
                      '; control=' + (self.project / '.codingkeeper/provider-supervisor-17.json').read_text())
        resumed = self.starts()[1]['argv']
        if tool == 'pi':
            self.assertTrue(any(session_id in value for value in resumed), resumed)
        else:
            self.assertIn(session_id, resumed)
        self.assertIn('continue', resumed)

    def test_claude_provider_events_require_the_bound_session_id(self):
        self.assert_native_event_is_bound('claude')

    def test_pi_provider_events_require_the_bound_session_id(self):
        self.assert_native_event_is_bound('pi')

    def test_pi_native_directory_provider_event_recovers_the_bound_session(self):
        self.assert_native_event_is_bound('pi', native_directory=True)

    def test_pi_native_event_path_rejects_sibling_projects_and_directory_escapes(self):
        spec = importlib.util.spec_from_file_location('ck_native_pi_path_probe', SUPERVISOR)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        root = self.home / '.pi/agent/sessions'
        project = str(self.project)
        native = root / ('--' + project.lstrip('/').replace('/', '-') + '--')
        legacy = root / ('-' + project.replace('/', '-') + '-')
        sibling = root / ('--' + project.lstrip('/').replace('/', '-') + '-sibling--')
        row = dict(type='session', id=SESSION, cwd=project)
        for directory in (native, legacy, sibling):
            directory.mkdir(parents=True)
            (directory / 'owned.jsonl').write_text(json.dumps(row) + '\n')
        outside = self.world / 'outside'
        outside.mkdir()
        (outside / 'owned.jsonl').write_text(json.dumps(row) + '\n')
        with patch.dict(os.environ, self.environment):
            for directory in (native, legacy):
                with self.subTest(directory=directory.name):
                    self.assertEqual(module._native_session_file_id('pi', str(directory / 'owned.jsonl'), project), SESSION)
            self.assertEqual(module._native_session_file_id('pi', str(sibling / 'owned.jsonl'), project), '')
            bad = native / 'wrong-project.jsonl'
            bad.write_text(json.dumps(dict(row, cwd=str(self.project / 'other'))) + '\n')
            self.assertEqual(module._native_session_file_id('pi', str(bad), project), '')
            linked = native / 'linked.jsonl'
            linked.symlink_to(outside / 'owned.jsonl')
            self.assertEqual(module._native_session_file_id('pi', str(linked), project), '')
            for entry in native.iterdir():
                entry.unlink()
            native.rmdir()
            native.symlink_to(outside, target_is_directory=True)
            self.assertEqual(module._native_session_file_id('pi', str(native / 'owned.jsonl'), project), '')

    def test_ambiguous_claude_continue_cannot_publish_a_session_event(self):
        self.assert_ambiguous_continue_unbound('claude')

    def test_ambiguous_pi_continue_cannot_publish_a_session_event(self):
        self.assert_ambiguous_continue_unbound('pi')

    def test_opencode_session_allocator_skips_non_tui_commands_and_ambiguous_continue(self):
        spec = importlib.util.spec_from_file_location('ck_opencode_session_probe', SUPERVISOR)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(module.opencode_session(['opencode', 'session', 'list']), ('', False))
        self.assertEqual(module.opencode_session(['opencode', '--help']), ('', False))
        self.assertEqual(module.opencode_session(['opencode', '--continue']), ('', False))
        self.assertEqual(module.opencode_session(['opencode', '--session', 'ses_explicit']),
                         ('ses_explicit', False))
        session_id, created = module.opencode_session(['opencode'])
        self.assertTrue(created)
        self.assertRegex(session_id, r'^ses_[0-9a-f]{32}$')

    def test_opencode_continue_without_exact_id_fails_closed(self):
        self.start('opencode', args=('--continue',), pin_opencode=False)
        args = self.starts()[0]['argv']
        self.assertIn('--continue', args)
        self.assertNotIn('--session', args)
        control = json.loads((self.project / '.codingkeeper/provider-supervisor-17.json').read_text())
        self.assertNotIn('session_id', control)
        event_path = self.project / '.codingkeeper/provider-17.json'
        before = event_path.read_bytes()
        self.event('cannot attribute this event to the exact continued session')
        self.assertEqual(event_path.read_bytes(), before)

    def test_sigterm_reaps_owned_cli_and_descendant(self):
        self.start()
        first = self.starts()[0]
        self.process.terminate()
        self.process.wait(timeout=5)
        stopped = self.world / 'child-stopped'
        self.assertTrue(stopped.exists(), 'supervisor left its CLI child alive')
        self.assertIn(str(first['child']), stopped.read_text().splitlines())
        self.assert_owned_processes_stopped(first)

    def test_sigint_reaps_owned_cli_and_descendant(self):
        self.start()
        first = self.starts()[0]
        self.process.send_signal(signal.SIGINT)
        self.process.wait(timeout=5)
        stopped = self.world / 'child-stopped'
        self.assertTrue(stopped.exists(), 'interrupted supervisor left its CLI child alive')
        self.assertIn(str(first['child']), stopped.read_text().splitlines())
        self.assert_owned_processes_stopped(first)

    def assert_owned_processes_stopped(self, first):
        self.assertEqual(live_processes({first['pid'], first['child']}), {},
                         'owned CLI or descendant is still running')

    def test_owned_exit_check_rejects_ps_errors(self):
        first = {'pid': os.getpid(), 'child': os.getpid()}
        for returncode, diagnostic in ((2, ''), (1, 'cannot inspect processes'),
                                       (0, 'incomplete process listing'), (-signal.SIGKILL, '')):
            with self.subTest(returncode=returncode, diagnostic=diagnostic):
                result = subprocess.CompletedProcess(['ps'], returncode, 'Z\n', diagnostic)
                with patch('subprocess.run', return_value=result):
                    with self.assertRaises((AssertionError, RuntimeError)):
                        self.assert_owned_processes_stopped(first)

    def test_owned_exit_check_accepts_absence_and_rejects_live_process(self):
        first = {'pid': os.getpid(), 'child': os.getpid()}
        with self.assertRaises(AssertionError):
            self.assert_owned_processes_stopped(first)
        result = subprocess.CompletedProcess(['ps'], 1, '', '')
        with patch('subprocess.run', return_value=result):
            self.assert_owned_processes_stopped(first)

    def test_waiting_requires_current_live_owner_source_and_fresh_heartbeat(self):
        self.start()
        self.event()
        control_path = self.project / '.codingkeeper/provider-supervisor-17.json'
        def query(source=None, **env):
            return subprocess.run([sys.executable, str(SUPERVISOR), 'waiting', self.tool, '%17',
                                   self.owner, source or self.session_source], cwd=self.project,
                                  env=dict(self.environment, **env), text=True,
                                  capture_output=True, timeout=5).returncode
        self.wait_for(lambda: query() == 0, 'live provider wait was not exposed to the delivery loop')
        self.assertEqual(query(source='/other/session.jsonl'), 1)
        self.assertEqual(query(CK_PROVIDER_GENERATION='b' * 32), 1)
        os.kill(self.process.pid, signal.SIGSTOP)
        try:
            original = json.loads(control_path.read_text())
            for changes in ({'heartbeat': time.time() - 60}, {'generation': 'b' * 32},
                            {'pid': 999999999}, {'phase': 'active'}):
                control_path.write_text(json.dumps(dict(original, **changes)))
                self.assertEqual(query(), 1, changes)
            control_path.write_text(json.dumps(original))
            (self.world / 'wrong-owner').touch()
            self.assertEqual(query(), 1)
        finally:
            (self.world / 'wrong-owner').unlink(missing_ok=True)
            os.kill(self.process.pid, signal.SIGCONT)

    def test_sigint_reaps_slow_starting_owned_descendant(self):
        child = self.world / 'child.py'
        child.write_text('import time\ntime.sleep(1)\n' + child.read_text())
        self.test_sigint_reaps_owned_cli_and_descendant()

    def test_sigterm_reaps_slow_starting_owned_descendant(self):
        child = self.world / 'child.py'
        child.write_text('import time\ntime.sleep(1)\n' + child.read_text())
        self.test_sigterm_reaps_owned_cli_and_descendant()

    def append_terminal(self, tool, clean=False):
        if tool == 'codex':
            payload = {'type': 'task_complete'}
            payload.update({'last_agent_message': 'recovered task completed'} if clean else
                           {'error': {'message': 'usage limit exhausted'}})
            row = {'type': 'event_msg', 'payload': payload}
        elif tool == 'claude':
            row = {'type': 'assistant', 'sessionId': SESSION, 'cwd': str(self.project),
                   'message': {'stop_reason': 'end_turn', 'content': [{'type': 'text',
                               'text': 'recovered task completed' if clean else 'usage limit exhausted'}]}}
            if not clean:
                row.update(isApiErrorMessage=True, apiErrorStatus=429)
        elif tool == 'pi':
            row = {'type': 'message', 'message': {'role': 'assistant',
                   'stopReason': 'stop' if clean else 'error',
                   'errorMessage': '' if clean else 'usage limit exhausted',
                   'content': [{'type': 'text', 'text': 'recovered task completed' if clean else ''}]}}
        else:
            row = {'finish': 'stop', 'content': [{'type': 'text', 'text': 'recovered task completed'}]} if clean else {
                'error': {'message': 'usage limit exhausted'}}
            with closing(sqlite3.connect(self.opencode_directory() / 'opencode.db')) as conn, conn:
                conn.execute('INSERT INTO session_message VALUES (?,?,?,?)',
                             (self.session_source, 'assistant', 2 if clean else 1, json.dumps(row)))
            return
        with Path(self.session_source).open('a') as output:
            output.write(json.dumps(row) + '\n')

    def opencode_snapshot_diagnostic(self):
        directory = self.opencode_directory()
        database = directory / 'opencode.db'
        rows = []
        try:
            with closing(sqlite3.connect(database)) as conn:
                rows = conn.execute(
                    'SELECT type,seq,data FROM session_message WHERE session_id=? ORDER BY seq',
                    (self.session_source,)).fetchall()
        except sqlite3.Error as error:
            rows = ['sqlite error: ' + str(error)]
        command = '. "$1/ck-watch-tools.sh"; OPENCODE_DIR="$2"; ck_tool_snapshot opencode "$3"'
        try:
            result = subprocess.run(['/bin/bash', '-c', command, 'provider-audit', str(ROOT),
                                     str(directory), self.session_source], env=self.environment,
                                    text=True, capture_output=True, timeout=5)
            snapshot = {'returncode': result.returncode, 'stdout': result.stdout.strip(),
                        'stderr': result.stderr.strip()}
        except (OSError, subprocess.SubprocessError) as error:
            snapshot = {'error': str(error)}
        return {'opencode_data_dir': str(directory), 'database': str(database),
                'database_exists': database.is_file(), 'session_messages': rows,
                'watcher_snapshot': snapshot}

    def opencode_error_row(self):
        database = self.opencode_directory() / 'opencode.db'
        try:
            with closing(sqlite3.connect(database)) as conn:
                return conn.execute(
                    'SELECT type,seq,data FROM session_message WHERE session_id=? AND type=\'assistant\' ORDER BY seq DESC LIMIT 1',
                    (self.session_source,)).fetchone()
        except sqlite3.Error as error:
            return ('sqlite error', str(error))

    def install_watcher_environment_probe(self):
        real_python = shutil.which('python3')
        self.assertTrue(real_python, 'python3 is required for the watcher environment probe')
        marker = self.world / 'watcher-environment.json'
        wrapper = self.bin / 'python3'
        wrapper.write_text(
            f'#!{sys.executable}\n'
            'import json,os,sys\n'
            f'real_python={real_python!r}\n'
            'if len(sys.argv) > 1 and sys.argv[1].endswith("ck-watcher.py"):\n'
            '    with open(os.environ["AUDIT_WATCHER_ENV_PATH"], "w") as output:\n'
            '        json.dump({key:os.environ.get(key) for key in ("OPENCODE_DATA_DIR", "XDG_DATA_HOME", "CK_PROVIDER_GENERATION")}, output)\n'
            'os.execv(real_python, [real_python, *sys.argv[1:]])\n')
        wrapper.chmod(0o755)
        self.environment['AUDIT_WATCHER_ENV_PATH'] = str(marker)
        return marker

    def watcher_environment_diagnostic(self):
        marker = Path(self.environment.get('AUDIT_WATCHER_ENV_PATH', ''))
        try:
            return json.loads(marker.read_text())
        except (OSError, ValueError):
            return {'marker': str(marker), 'missing_or_invalid': True}

    def install_initial_snapshot_gate(self, tool, entered, release):
        real_python = shutil.which('python3')
        self.assertTrue(real_python, 'python3 is required for the snapshot race fixture')
        wrapper = self.bin / 'python3'
        self.assertFalse(wrapper.exists(), 'snapshot gate would overwrite another Python fixture')
        wrapper.write_text(
            f'#!{sys.executable}\n'
            'import os,sys,time\n'
            'from pathlib import Path\n'
            f'entered=Path({str(entered)!r}); release=Path({str(release)!r})\n'
            f'expected_source = (sys.argv[3].startswith("ses_") if {tool!r} == "opencode" and len(sys.argv) == 5 '
            f'else len(sys.argv) == 5 and sys.argv[1:4] == ["-", {tool!r}, {self.session_source!r}])\n'
            f'if (expected_source and len(sys.argv)==5 and sys.argv[1:2]==["-"] and sys.argv[2]=={tool!r}\n'
            '        and not entered.exists()):\n'
            '    entered.touch()\n'
            '    deadline=time.monotonic()+15\n'
            '    while not release.exists() and time.monotonic()<deadline: time.sleep(.005)\n'
            '    if not release.exists(): sys.exit("initial snapshot gate was not released")\n'
            f'os.execv({real_python!r}, [{real_python!r}, *sys.argv[1:]])\n')
        wrapper.chmod(0o755)

    def exercise_private_tmux(self, tool, alternate_home=False, loop_wait=False, watermark_race=False,
                              probe_xdg_directory=False, snapshot_race=False):
        real_tmux = shutil.which('tmux')
        if not real_tmux:
            self.skipTest('tmux unavailable')
        if alternate_home and tool == 'pi':
            self.environment.pop('PI_DIR', None)
        if alternate_home and tool == 'opencode':
            self.environment.pop('OPENCODE_DATA_DIR', None)
            self.environment['XDG_DATA_HOME'] = str(self.home / '.xdg-data')
        if probe_xdg_directory and tool == 'opencode':
            self.install_watcher_environment_probe()
        self.configure(tool)
        self.source(tool)
        socket_directory = tempfile.TemporaryDirectory(prefix='ck-provider-tmux-', dir='/private/tmp')
        self.addCleanup(socket_directory.cleanup)
        socket = str(Path(socket_directory.name) / 's')
        # This wrapper can only contact the newly-created private server.
        wrapper = self.bin / 'tmux'
        wrapper.write_text('#!/bin/bash\nexec ' + shlex.quote(real_tmux) + ' -S ' + shlex.quote(socket) + ' "$@"\n')
        wrapper.chmod(0o755)
        self.environment.update(TERM='xterm-256color', CODEXC_AUTO_YES='0', CODEXC_POLL='1',
                                CODEXC_COOLDOWN='0', CODEXC_NIGHT_IDLE='0', CODEXC_ACTIVE_WINDOW='')
        if loop_wait:
            self.environment.update(CODEXC_LOOP_STALL='5', CODEXC_LOOP_POLL='1', CODEXC_LOOP_IDLE='0',
                                    CODEXC_REQUIRE_GATE='0', CODEXC_LOOP_NOTIFY='0', CODEXC_TURN_TIMEOUT='10')
            (self.project / '.gitignore').write_text('.codingkeeper/\n')
            (self.project / 'base.txt').write_text('fixture baseline\n')
            git_env = dict(self.environment, GIT_AUTHOR_NAME='Provider Test', GIT_AUTHOR_EMAIL='test@example.invalid',
                           GIT_COMMITTER_NAME='Provider Test', GIT_COMMITTER_EMAIL='test@example.invalid')
            for args in (('init', '-q'), ('add', '.gitignore', 'base.txt'), ('commit', '-qm', 'fixture baseline')):
                result = subprocess.run(['git', *args], cwd=self.project, env=git_env,
                                        text=True, capture_output=True, timeout=8)
                self.assertEqual(result.returncode, 0, result.stderr)
            (self.project / '.codingkeeper/queue.md').write_text('## ready\n- [ ] preserve this queued task\n\n## done\n')
        for name in ('TMUX', 'TMUX_PANE'):
            self.environment.pop(name, None)
        def tmux(*args):
            return subprocess.run([str(wrapper), *args], env=self.environment, text=True,
                                  capture_output=True, timeout=8)
        def wait_watchers():
            self.assertEqual(wait_watchers_exited(self.project), {},
                             'private watcher processes survived tmux shutdown')
        self.addCleanup(wait_watchers)
        self.addCleanup(lambda: tmux('kill-server'))
        watermark_entered = self.world / 'rollout-watermark-entered'
        watermark_release = self.world / 'rollout-watermark-release'
        snapshot_entered = self.world / 'initial-snapshot-entered'
        snapshot_release = self.world / 'initial-snapshot-release'
        if snapshot_race:
            self.install_initial_snapshot_gate(tool, snapshot_entered, snapshot_release)
        if watermark_race:
            real_stat = shutil.which('stat')
            self.assertTrue(real_stat, 'stat is required for the watermark race fixture')
            self.environment['AUDIT_ROLLOUT_STAT_PATH'] = self.session_source
            self.environment['AUDIT_ROLLOUT_STAT_ENTERED'] = str(watermark_entered)
            self.environment['AUDIT_ROLLOUT_STAT_RELEASE'] = str(watermark_release)
            stat_wrapper = self.bin / 'stat'
            stat_wrapper.write_text(
                f'#!{sys.executable}\n'
                'import os,sys,time\n'
                'from pathlib import Path\n'
                'args=sys.argv[1:]\n'
                'if (len(args)==3 and args[:2]==["-f","%z"] and\n'
                '        args[2]==os.environ.get("AUDIT_ROLLOUT_STAT_PATH")):\n'
                '    Path(os.environ["AUDIT_ROLLOUT_STAT_ENTERED"]).touch()\n'
                '    deadline=time.monotonic()+15\n'
                '    while (not Path(os.environ["AUDIT_ROLLOUT_STAT_RELEASE"]).exists() and\n'
                '           time.monotonic()<deadline):\n'
                '        time.sleep(.005)\n'
                f'os.execv({real_stat!r}, [{real_stat!r}, *args])\n')
            stat_wrapper.chmod(0o755)
        bootstrap = tmux('-f', '/dev/null', 'new-session', '-d', '-s', 'anchor', 'sleep 60')
        self.assertEqual(bootstrap.returncode, 0, bootstrap.stderr)
        master, slave = pty.openpty()
        self.output = (self.world / 'supervisor.log').open('w')
        bound_args = ['--session-id', SESSION] if tool in ('claude', 'pi') else []
        self.process = subprocess.Popen([str(ROOT / 'codexc'), '-n', 'provider-audit', '-T', tool,
                                         *(['loop'] if loop_wait else ['--no-loop', *bound_args, ORIGINAL_PROMPT])], cwd=self.project,
                                        env=self.environment, stdin=slave, stdout=slave,
                                        stderr=slave, start_new_session=True)
        os.close(slave)
        pane = ''
        try:
            # Cold tmux + launcher + supervisor startup precedes any worker
            # turn. Give only this fixture bootstrap its own wall-clock budget.
            self.wait_for(lambda: len(self.starts()) == 1, 'codexc did not start its private fake ' + tool,
                          timeout=20)
            pane = tmux('display-message', '-p', '-t', '=provider-audit:', '#{pane_id}').stdout.strip()
            owner = tmux('show-option', '-p', '-v', '-t', pane, '@codexc_owner').stdout.strip()
            self.assertTrue(pane.startswith('%'), pane)
            if tool == 'opencode':
                control_path = self.project / '.codingkeeper' / ('provider-supervisor-' + pane[1:] + '.json')
                def bound_opencode_id():
                    try:
                        return json.loads(control_path.read_text()).get('session_id', '')
                    except (OSError, ValueError):
                        return ''
                self.wait_for(bound_opencode_id, 'OpenCode supervisor did not publish its exact session identity')
                self.session_source = bound_opencode_id()
                self.environment['AUDIT_SESSION_SOURCE'] = self.session_source
                with closing(sqlite3.connect(self.opencode_directory() / 'opencode.db')) as conn, conn:
                    conn.execute('INSERT INTO session_v2 VALUES (?,?,?,?)',
                                 (self.session_source, str(self.project), 2,
                                  json.dumps({'providerID': 'persisted-old', 'id': 'old-model'})))
            watchlog = self.world / 'logs/codexc-watch.log'
            armed = ('main rollout' if tool == 'codex' else
                     f'watcher-{tool}: watcher armed on pane {pane} (historical events skipped)')
            ready = lambda: watchlog.exists() and armed in watchlog.read_text()
            if watermark_race:
                self.wait_for(watermark_entered.exists,
                              'Codex watcher did not reach the initial rollout watermark')
                if ready():
                    # Before the fix, readiness was logged before the watermark.
                    # Append inside that window so the old ordering misses it.
                    self.configure(tool, 'new')
                    self.append_terminal(tool)
                    watermark_release.touch()
                else:
                    # After the fix, publish readiness only after the watermark.
                    watermark_release.touch()
                    self.wait_for(ready, 'Codex watcher did not publish post-watermark readiness')
                    self.configure(tool, 'new')
                    self.append_terminal(tool)
            elif snapshot_race:
                self.wait_for(snapshot_entered.exists,
                              tool + ' watcher did not reach the initial historical snapshot')
                if ready():
                    # A launcher log is too early: this event becomes historical.
                    self.configure(tool, 'new')
                    self.append_terminal(tool)
                    snapshot_release.touch()
                else:
                    snapshot_release.touch()
                    self.wait_for(ready, tool + ' watcher did not publish post-snapshot readiness')
                    self.configure(tool, 'new')
                    self.append_terminal(tool)
            else:
                self.wait_for(ready,
                              'real watcher did not bind its main ' + tool + ' session')
            if probe_xdg_directory and tool == 'opencode':
                expected = str((Path(self.environment['XDG_DATA_HOME']) / 'opencode').resolve())
                actual = self.watcher_environment_diagnostic().get('OPENCODE_DATA_DIR')
                self.assertEqual(actual, expected,
                                 'OpenCode watcher did not receive the XDG-resolved data directory: ' +
                                 json.dumps(self.watcher_environment_diagnostic(), ensure_ascii=False))
                control_path = self.project / '.codingkeeper' / ('provider-supervisor-' + pane[1:] + '.json')
                expected_generation = json.loads(control_path.read_text())['generation']
                self.assertEqual(self.watcher_environment_diagnostic().get('CK_PROVIDER_GENERATION'),
                                 expected_generation,
                                 'detached watcher must use the pane generation, not legacy discovery')
            if loop_wait:
                self.wait_for(lambda: 'task fed:' in watchlog.read_text(), 'delivery loop did not feed its queued task')
            elif not (watermark_race or snapshot_race):
                self.configure(tool, 'new')
            if not (watermark_race or snapshot_race):
                self.append_terminal(tool)
                if probe_xdg_directory and tool == 'opencode':
                    expected = (Path(self.environment['XDG_DATA_HOME']) / 'opencode'
                                if alternate_home else Path(self.environment['OPENCODE_DATA_DIR']))
                    self.assertEqual(self.opencode_directory().resolve(), expected.resolve(),
                                     'OpenCode fixture did not resolve to the expected data directory')
                    error_row = self.opencode_error_row()
                    self.assertIsNotNone(error_row, 'OpenCode fixture did not persist the expected assistant error')
                    self.assertEqual(error_row[0:2], ('assistant', 1), error_row)
                    self.assertIn('usage limit exhausted', error_row[2], error_row)
            if loop_wait:
                state_path = self.project / '.codingkeeper/status.json'
                def waiting_status():
                    try:
                        return json.loads(state_path.read_text()).get('phase') == 'waiting_provider'
                    except (OSError, ValueError):
                        return False
                self.wait_for(waiting_status, 'delivery loop did not enter provider waiting')
                time.sleep(12)
                self.assertFalse((self.project / '.codingkeeper/loop.halt').exists(),
                                 'provider waiting incorrectly exhausted the stall or turn deadline')
                self.configure(tool, 'new')
            self.wait_for(lambda: len(self.starts()) == 2,
                          'watcher did not request automatic ' + tool + ' provider handoff', timeout=12)
            args = self.starts()[1]['argv']
            expected_session = self.session_source if tool in ('pi', 'opencode') else SESSION
            self.assertIn(expected_session, args)
            self.assertIn('continue', args)
            self.assertNotIn(ORIGINAL_PROMPT, args)
            self.assertEqual(tmux('display-message', '-p', '-t', '=provider-audit:', '#{pane_id}').stdout.strip(), pane)
            self.assertEqual(tmux('show-option', '-p', '-v', '-t', pane, '@codexc_owner').stdout.strip(), owner)
            if tool == 'opencode':
                switched = [row for row in self.records() if row.get('kind') == 'model-switch']
                self.assertEqual(len(switched), 1)
                self.assertEqual(switched[0]['session'], self.session_source)
                self.assertEqual(switched[0]['model'], {'providerID': 'custom', 'id': 'test-model'})
            if loop_wait:
                self.assertFalse((self.project / '.codingkeeper/loop.halt').exists())
                self.assertIn('- [ ] preserve this queued task', (self.project / '.codingkeeper/queue.md').read_text())
                return
            self.append_terminal(tool, clean=True)
            self.wait_for(lambda: '新 provider 完成回合' in tmux('capture-pane', '-p', '-t', pane).stdout,
                          'restored ' + tool + ' completion was not confirmed in the same user pane', timeout=10)
        except AssertionError as error:
            screen = tmux('capture-pane', '-p', '-t', '=provider-audit:')
            watcher_log = self.world / 'logs/codexc-watch.log'
            diagnostic = []
            pane_number = pane[1:] if pane.startswith('%') else pane
            for label, path in (('watcher', watcher_log),
                                ('provider event', self.project / ('.codingkeeper/provider-' + pane_number + '.json')),
                                ('supervisor control', self.project / ('.codingkeeper/provider-supervisor-' + pane_number + '.json'))):
                diagnostic.append(label + '=' + (path.read_text(errors='replace') if path.exists() else '<missing>'))
            if tool == 'opencode' and probe_xdg_directory:
                diagnostic.append('watcher environment=' + json.dumps(self.watcher_environment_diagnostic(),
                                                                       ensure_ascii=False, default=str))
            if tool == 'opencode':
                diagnostic.append('opencode diagnostic=' + json.dumps(self.opencode_snapshot_diagnostic(),
                                                                       ensure_ascii=False, default=str))
            rollout = Path(self.session_source) if tool == 'codex' and self.session_source else None
            if rollout and rollout.exists():
                diagnostic.append('rollout tail=' + '\n'.join(rollout.read_text(errors='replace').splitlines()[-5:]))
            output = b''
            while select.select([master], [], [], 0)[0]:
                try:
                    part = os.read(master, 65536)
                except OSError:
                    break
                if not part:
                    break
                output += part
            raise AssertionError(str(error) + '\ntmux=' + screen.stdout + screen.stderr +
                                 '\nclient=' + output.decode('utf-8', 'replace') +
                                 '\n' + '\n'.join(diagnostic)) from error
        finally:
            watermark_release.touch()
            snapshot_release.touch()
            tmux('kill-server')
            os.close(master)
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=5)
            wait_watchers()

    def test_private_codex_watcher_handoff_and_recovery_confirmation(self):
        self.exercise_private_tmux('codex', watermark_race=True)

    def test_private_claude_watcher_handoff_and_recovery_confirmation(self):
        self.exercise_private_tmux('claude', snapshot_race=True)

    def test_private_pi_watcher_handoff_and_recovery_confirmation(self):
        self.exercise_private_tmux('pi', snapshot_race=True)

    def test_private_opencode_watcher_handoff_and_recovery_confirmation(self):
        self.exercise_private_tmux('opencode', snapshot_race=True)

    def test_private_pi_native_agent_directory_handoff(self):
        self.exercise_private_tmux('pi', alternate_home=True)

    def test_private_opencode_xdg_data_directory_handoff(self):
        self.exercise_private_tmux('opencode', alternate_home=True, probe_xdg_directory=True)

    def test_private_handoff_waits_for_detached_status_writer(self):
        marker = self.world / 'status-writer.pid'
        wrapper = self.bin / 'python3'
        wrapper.write_text('#!' + sys.executable + '\n' + r'''
import os, signal, sys, time
from pathlib import Path
if len(sys.argv) > 3 and sys.argv[1] == '-' and sys.argv[3] == 'recovered task completed':
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    (Path(os.environ['AUDIT_WORLD']) / 'status-writer.pid').write_text(str(os.getpid()))
    time.sleep(2)
os.execv(sys.executable, [sys.executable, *sys.argv[1:]])
''')
        wrapper.chmod(0o755)
        original_wait = self.wait_for

        def wait_for(condition, explanation, timeout=7):
            original_wait(condition, explanation, timeout)
            if explanation.startswith('restored opencode completion'):
                original_wait(marker.exists, 'delayed status writer did not start')

        self.wait_for = wait_for
        try:
            self.exercise_private_tmux('opencode', alternate_home=True)
            self.assertTrue(marker.exists())
            self.assertEqual(live_processes({int(marker.read_text())}), {},
                             'fixture returned while its detached status writer was still running')
        finally:
            if marker.exists():
                for process_id in live_processes({int(marker.read_text())}):
                    try:
                        os.kill(process_id, signal.SIGKILL)
                    except ProcessLookupError:
                        pass

    def test_private_delivery_loop_waits_past_stall_and_turn_deadline_then_resumes_same_task(self):
        self.exercise_private_tmux('codex', loop_wait=True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
