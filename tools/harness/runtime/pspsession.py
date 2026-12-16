"""PSP Demo Disc, isolated Linux EmuCap stdio sessions and frozen observations."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import queue
import socket
import subprocess
import threading
import time

MCP = '71a52083f6186a5a9d7d8b3c48563105e4ddd104e35c6066058762ce30f162ac'
HOST = '9e695280534cc02770477923d3631bfcf9ec55c037680d9388d6607f9665c403'
BRIDGE = '6d5643121f5116dc06fdf453f2324fd8bce11fb4bb4cdf31ef58d18ab785813b'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def encode(obj):
    return json.dumps(obj,separators=(',',':'),sort_keys=True,allow_nan=False).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def private_display():
    display = os.environ['DISPLAY']
    pid = int(os.environ['HELWORKS_XVFB_PID'])
    cmd = Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')
    require(display.startswith(':') and display[1:].isdigit() and display.encode() in cmd
            and any(p.endswith(b'/Xvfb') or p==b'Xvfb' for p in cmd)
            and b'-nolisten' in cmd and b'tcp' in cmd
            and not os.getenv('WAYLAND_DISPLAY') and not os.getenv('PULSE_SERVER')
            and os.getenv('SDL_AUDIODRIVER')=='dummy','expected a private muted Xvfb display')
    return display


class Client:
    """Issue one request at a time, retaining original receipts. Bulk reads retain only hashes."""
    def __init__(self, proc, stream, checkpoint=False):
        self.checkpoint = checkpoint
        self.proc, self.log, self.count = proc,stream,0
        self.inbox = queue.Queue()
        threading.Thread(target=self._reader,daemon=True).start()
        self.rpc('initialize',dict(protocolVersion='2025-06-18',capabilities={},
                                    clientInfo=dict(name='helworks-psp-code',version='1')))
        self.send(dict(jsonrpc='2.0',method='notifications/initialized',params={}))

    def _reader(self):
        try:
            for line in self.proc.stdout:
                self.inbox.put(json.loads(line))
        finally:
            self.inbox.put(None)

    def send(self, item):
        self.proc.stdin.write(encode(item)+b'\n')
        self.proc.stdin.flush()

    def rpc(self, method, params):
        self.count += 1
        self.send(dict(jsonrpc='2.0',id=self.count,method=method,params=params))
        while True:
            reply = self.inbox.get(timeout=150)
            require(reply is not None,'MCP disconnected')
            if 'id' in reply:
                break
        require(reply.get('id')==self.count and reply.get('jsonrpc')=='2.0','MCP response mismatch')
        require('result' in reply,str(reply.get('error'))[:500])
        return reply['result']

    def call(self, name, args=None, *, frame=None):
        require(name in ('bootstrap','launch_plan','launch','status','get_state','debug','step',
                         'read_memory_batch','stop','set_breakpoint','clear_breakpoint',
                         'resume','poll_events','read_memory','screenshot') or
                (self.checkpoint and name in ('save_state','load_state','write_memory')),'unapproved method')
        args = args or {}
        start = time.monotonic_ns()
        result = self.rpc('tools/call',dict(name=name,arguments=args))
        end = time.monotonic_ns()
        require(not result.get('isError'),f'{name}: {str(result.get("content"))[:550]}')
        if name=='screenshot':
            from presentation import capture
            pixels,proof = capture(result,frame)
            self.log.write(encode(dict(index=self.count,method=name,params=args,startNs=start,endNs=end,
                                       response=proof))+b'\n')
            return pixels
        data = result.get('structuredContent')
        if data is None:
            data = json.loads(result['content'][0]['text'])
        stored = data
        if name == 'launch' and data.get('launch_id'):
            self.launch_id = data['launch_id']
        if name == 'read_memory_batch':
            stored = dict(data,reads=[{**{k:v for k,v in part.items() if k!='hex'},
                                       'sha256':sha(bytes.fromhex(part['hex']))} for part in data['reads']])
        self.log.write(encode(dict(index=self.count,method=name,params=args,startNs=start,endNs=end,
                                   response=stored))+b'\n')
        return data


class Guest:
    """Require one frozen, independently identifiable PPSSPP generation."""
    def __init__(self,call,game,expected,host):
        self.call = call
        require(game.is_absolute() and game.name=='EBOOT.PBP' and digest(game)==expected,'wrong PBP')
        call('bootstrap')
        plan = call('launch_plan',dict(system='psp',content_path=str(game)))
        args = plan['preferred_launcher']['args']
        require(args['system']=='psp' and args['content_path']==str(game),'changed game')
        launch = call('launch',dict(args,start_frozen=True,display=False,sound=False))
        s = call('status')
        runtime = s['runtime_instance']
        self.pid = runtime['emulator_pid']
        self.generation = runtime['launch_id']
        self.frame = self.first_frame = s['frame']
        self.cpu = 'main'
        start = s['launch_start']
        require(self.frame==0 and start['controlled'] is True and start['entry_boundary_active'] is True
                and start['boundary']=='pre_first_instruction' and start['real_time_clock']['mode']=='fixed',
                'uncontrolled PPSSPP entry')
        require(self.generation==launch['launch_id'] and digest(f'/proc/{self.pid}/exe')==host
                and runtime['start_frozen'] and s['state']=='frozen' and digest(runtime['content'])==expected,
                'wrong PSP launch')
        require(os.environ['ALSA_CONFIG_PATH']=='/dev/null' and not any(Path('/dev/snd').glob('*')),
                'sound devices not isolated')
        self.revision = call('debug',dict(operation='describe'))['capability_revision']

    def status(self):
        status = self.call('status')
        require(status['runtime_instance']['launch_id']==self.generation and status['state']=='frozen'
                and status['frame']==self.frame,'wrong PSP boundary')
        return status

    def step(self,n):
        require(type(n) is int and n>0,'step count')
        result = self.call('step',dict(unit='frames',count=n,cpu='main'))
        require(result['status']=='completed' and result['state']=='frozen'
                and result['completed']==result['requested']==n and result['start_vblank']==self.frame
                and result['end_vblank']==self.frame+n,'wrong vblank')
        self.frame += n
        return result

    def input(self,buttons):
        return self.call('debug',dict(operation='set_input',known_capability_revision=self.revision,
                                      arguments=dict(buttons=buttons)))

    def registers(self):
        return self.call('get_state',dict(cpu=self.cpu))

    def read(self,address,length):
        require(type(length) is int and 0<length<=65536,'bad read length')
        require(type(address) is int and address>=0x08800000,'expected PSP virtual address')
        part = self.call('read_memory',dict(memory_type='main',address=address-0x08800000,length=length))
        data = bytes.fromhex(part['hex'])
        require(len(data)==length,'short RAM read')
        return data


@contextmanager
def cold(disc,expected,output,*,preview=False,checkpoint=False,host_sha=HOST):
    private_display()
    binary = Path(os.environ['EMUCAP_MCP_BIN'])
    require(digest(os.environ['EMUCAP_PSP_BRIDGE_BIN'])==BRIDGE and digest(binary)==MCP,'unexpected PSP host')
    require(os.environ['HELWORKS_PSP_HOST_SHA']==host_sha,'unexpected PPSSPP digest')
    home = Path.home()
    require(Path(os.environ['HELWORKS_SWEET_TEMP']) in home.parents and Path('/tmp').samefile(home/'tmp'),
            'expected private mount')
    output.mkdir(parents=True)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port = sock.getsockname()[1]
    workspace = Path('/tmp')/f'emu-{port}'
    workspace.mkdir(mode=0o700)
    env = dict(os.environ,EMUCAP_PORT=str(port),EMUCAP_EMU_HOME=str(workspace),
               PSP_CAPTURE_ARGUMENT_LOG=str(output/'arguments.json'))
    with (output/'mcp.log').open('xb') as log, (output/'journal.jsonl').open('xb') as journal:
        proc = subprocess.Popen([binary],cwd=output,env=env,stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE,stderr=log)
        try:
            client = Client(proc,journal,checkpoint)
            try:
                guest = Guest(client.call,disc,expected,host_sha)
                if preview:
                    client.call('debug',dict(operation='execution_speed',known_capability_revision=guest.revision,
                                             arguments=dict(mode='unlimited')))
                    require(guest.status()['execution_speed']['mode']=='unlimited','limited execution')
                from presentation import Presentation
                guest.view = Presentation(guest)
                try:
                    yield guest
                finally:
                    guest.view.close()
            finally:
                if hasattr(client,'launch_id'):
                    result = client.call('stop',dict(launch_id=client.launch_id))
                    require(result['stopped'] is True and result['launch_id']==client.launch_id,'stop failed')
        except Exception:
            for f in (Path('/tmp')/f'emu-{port}').rglob('*.log'):
                print(f.name,f.read_text(errors='replace')[-900:],file=__import__('sys').stderr)
            raise
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
            finally:
                proc.stdout.close()
    require(digest(disc)==expected,'PBP changed')
