"""Synthetic PSP proof. No game, emulator or display is needed."""
from contextlib import ExitStack, redirect_stdout
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

import audit
import pins
import psp_proof
from events import LABELS, Log, encode
from media import digest
from receipts import decode_frame


def code_for(version):
    """<summary>Make small MIPS witnesses with a real gain instruction sequence.</summary>"""
    shift=1 if version=='A' else 2
    body=bytes(40)+struct.pack('<6I',0x8c420044,0x8c430004,0x00601025,
                                0x00021000|shift<<6,0x00431021,0x24420001)
    return dict(menu=(0x08801000,b'ABCD'),scene=(0x08802000,b'EFGH'),
                present=(0x08803000,body),gain=(0x08804000,struct.pack('<I',1+(1<<shift))))


class Fixture(audit.pspsession.Guest):
    """<summary>Generate compatible replies for the real witness from synthetic RAM.</summary>"""
    def __init__(self,root,label,start):
        """<summary>Simulate a cold pre-instruction launch with one debugger.</summary>"""
        self.base=root/label
        self.base.mkdir()
        (self.base/'frames').mkdir()
        self.label=label
        self.frame=0
        self.cpu='main'
        self.revision='revision'
        self.generation='launch-'+label.lower()
        self.pc=None
        self.items=[]
        self.code=code_for(label[0])
        self.receiver=0x08810000
        address=str(audit.wsl(audit.code_server.media(root)[label[0]]))
        self.runtime=dict(system='psp',adapter='ppsspp',start_frozen=True,build='d1d301c-dirty',
                          launch_id=self.generation,content=address,port=3333,backend_endpoint='127.0.0.1:4444',
                          emulator_pid=12,bridge_pid=13)
        self.add('bootstrap',{}, {})
        plan=dict(content_path=address,system='psp')
        args=dict(plan,name='psp_session')
        self.add('launch_plan',plan,dict(preferred_launcher=dict(tool='launch',args=args)))
        boot=dict(controlled=True,requested_frozen=True,entry_boundary_active=True,
                  boundary='pre_first_instruction',current_boundary='pre_first_instruction',
                  real_time_clock=dict(mode='fixed',base_seconds=1583280000))
        self.add('launch',dict(args,start_frozen=True,display=False,sound=False),
                 dict(launch_start=boot,adapter='ppsspp',connected=True,ready=True,state='frozen',display=False,
                      pid=12,ppsspp_pid=12,bridge_pid=13,port=3333,ws_port=4444,launch_id=self.generation,
                      binary='/psp/candidate-wrapper.py',bridge='/psp/emucap-ppsspp-bridge',runtime_instance=self.runtime))
        wrapper=dict(binary='/psp/PPSSPPHeadless',sha256=audit.pspsession.HOST,
                     arguments=['--debugger=4444','--graphics=gles',address],
                     environment=dict(DISPLAY=':91',EMUCAP_HEADLESS_PRESENT='1',EMUCAP_HEADLESS_PRESENT_FROZEN='1',
                                      EMUCAP_HEADLESS_FROZEN_GATE=None,SDL_VIDEO_FORCE_EGL='1',LD_LIBRARY_PATH='/psp/deps'))
        (self.base/'arguments.json').write_bytes(encode(wrapper))
        self.status()
        self.add('debug',dict(operation='describe'),dict(capability_revision=self.revision))
        self.log=Log(root,start,label)
        with redirect_stdout(None):
            audit.record.drive(self,start,label[0],self.log,self.code,self.capture)
        for _ in range(6 if label=='A1' else 2):
            self.status()
            self.read(0x08817000,len(self.text()))
        self.add('stop',dict(launch_id=self.generation),dict(stopped=True,launch_id=self.generation,
                 runtime_instance=self.runtime,processes=dict(completed=True,bridge=dict(after='exited',pid=13),
                                                              emulator=dict(after='exited',pid=12))))
        (self.base/'journal.jsonl').write_bytes(b''.join(map(encode,self.items)))

    def add(self,name,args,r):
        """<summary>Number exchanges consecutively from MCP call two.</summary>"""
        i=len(self.items)+2
        self.items.append(dict(index=i,method=name,params=args,response=r,startNs=2*i,endNs=2*i+1))
        return r

    def capture(self,n,repeat=False):
        """<summary>Provide native deterministic samples which differ between versions.</summary>"""
        image=Image.new('RGB',(480,272),'blue' if self.label.startswith('A') else 'red')
        image.putpixel((n,32),(255,255,255))
        buf=BytesIO()
        image.save(buf,format='PNG')
        png=buf.getvalue()
        if not repeat:
            (self.base/'frames'/f'{n:04}.png').write_bytes(png)
        r=dict(frame=self.frame,width=480,height=272,format='png',byte_len=len(png),
               sha256=sha256(png).hexdigest(),rgb=sha256(image.tobytes()).hexdigest())
        self.add('screenshot',{},r)
        return dict(png=r['sha256'],rgb=r['rgb'])

    def text(self):
        """<summary>Compute the result for a synthetic final tick.</summary>"""
        return f"RESULT {self.frame*self.code['gain'][1][0]+1}\0".encode()

    def memory(self,address):
        """<summary>Represent the observed receiver, state, counters and C++ strings.</summary>"""
        obj=self.receiver
        data=dict(self.code.values())
        for offset,value in {8:obj+0x1000,40:6,68:obj+0x2000,80:obj+0x3000,84:obj+0x4000,
                             0x2004:self.frame}.items():
            data[obj+offset]=struct.pack('<I',value)
        data[obj+0x1000+audit.record.ELAPSED]=struct.pack('<d',self.frame/60)
        for i,raw in enumerate([f"REV 1  GAIN {self.code['gain'][1][0]}\0".encode(),self.text()]):
            pointer=obj+0x6000+i*0x1000
            data[obj+0x3040+i*0x1000]=struct.pack('<II17x',pointer,len(raw)-1)
            data[pointer]=raw
        return data[address]

    def call(self,name,args=None):
        """<summary>Model one native breakpoint hit with zero elapsed frames.</summary>"""
        args=args or {}
        regs={'cpu.a0':self.receiver,'cpu.pc':self.pc}
        if name=='status':
            r=dict(frame=self.frame,state='frozen',runtime_instance=self.runtime,system='psp',
                   adapter='ppsspp-rust-ws',connected=True,debugger=True,capability_revision=self.revision,
                   server_build='d1d301c-dirty',emulator_build='925b8b4-dirty')
        elif name=='debug':
            r=dict(buttons=args['arguments']['buttons'])
        elif name=='poll_events':
            r=dict(dropped=0,events=[] if self.pc is None else [dict(type='breakpoint_hit',kind='exec',
                   reason='cpu.breakpoint',address=self.pc,breakpoint_id=1,pc=self.pc,regs=regs)])
        elif name=='get_state':
            r=dict(state=regs)
        elif name=='read_memory':
            r=dict(hex=self.memory(0x08800000+args['address']).hex())
        elif name=='set_breakpoint':
            self.pc=args['start']
            r=dict(id=1,kind='exec',address=self.pc)
        elif name=='clear_breakpoint':
            self.pc=None
            r=dict(cleared=1)
        elif name=='step':
            done=args['count'] if self.pc is None else 0
            r=dict(start_vblank=self.frame,end_vblank=self.frame+done,requested=args['count'],completed=done,
                   state='frozen',status='completed' if done else 'interrupted',reason='native_halt')
        else:
            raise ValueError(name)
        return self.add(name,args,r)


def exchanges(root, start, logs):
    """<summary>Bind the simulated launches to a complete Code request and response sequence.</summary>"""
    code = audit.code_server
    recording = code.recording(start,logs['A1'].data)
    (root/'recording.json').write_bytes(recording)
    rid = sha256(recording).hexdigest()
    count = len(start['inputs'])
    reqs = list(code.requests(audit.wsl(root),audit.wsl(root),rid,count))
    output = BytesIO()
    service = code.Service(root,start,root,BytesIO(b''.join(map(encode,reqs[:2]))),output)
    service.receive()
    for req in reqs[2:]:
        i = req['id']
        if i in (5,7,9,11):
            kind = code.REASONS[(i-5)//2]
            response = service.reply(req,dict(isError=True,content=[dict(type='text',text=kind)]))
            logs['A1'].reject(kind,count,req,response)
        else:
            label = 'A1' if i<=12 else LABELS[(i-11)//2]
            log = logs[label]
            value = dict(recording_id=rid,generation='launch-'+label.lower(),frame=count,state='frozen',label=label,
                         image=log.frames[-1]['pngSha256'],result=log.data['result']['value'],
                         content=digest(service.paths[label[0]]),qualification=False)
            if i in (13,15,17):
                value['firstImage'] = 1 if label.startswith('B') else None
            response = service.reply(req,code.success(value))
            if 'firstImage' in value:
                log.rerun(count,req,response)
    (root/'code.jsonl').write_bytes(b''.join(encode(dict(request=req,response=json.loads(line)))
                                            for req,line in zip(reqs,output.getvalue().splitlines(),strict=True)))


class ProofTest(unittest.TestCase):
    """<summary>Exercise the actual journal replay, encoders and site validation offline.</summary>"""
    def setUp(self):
        """<summary>Build A/B in the verified lease and patch only the artificial ELF source.</summary>"""
        stack=ExitStack()
        self.addCleanup(stack.close)
        lease=Path(os.environ['HELWORKS_SWEET_TEMP'])
        self.assertEqual(lease.parent,Path('C:/sweet-temp'))
        self.assertEqual(lease.resolve(strict=True),lease)
        self.root=root=Path(stack.enter_context(TemporaryDirectory(dir=lease)))
        stack.enter_context(patch.object(audit,'PAIR',root))
        stack.enter_context(patch.object(audit,'BUILDS',root))
        stack.enter_context(patch.object(audit.record,'read_code',code_for))
        stack.enter_context(patch.object(audit.witness,'embedded',bytes))
        stack.enter_context(patch.object(audit.witness,'verify_layout'))
        stack.enter_context(patch.object(audit.witness,'validate_gain'))
        stack.enter_context(patch.object(psp_proof,'POLICY',root/'policy.json'))
        (root/'cooked').mkdir()
        (root/'cooked/menu').write_bytes(b'MENU')
        variants={v:{'staged-content':audit.assets(root)} for v in 'AB'}
        (root/'pair.json').write_bytes(encode(dict(variants=variants)))
        products={}
        for v,f in audit.code_server.media(root).items():
            f.parent.mkdir()
            (f.parent/'cooked').mkdir()
            (f.parent/'cooked/menu').write_bytes(b'MENU')
            f.write_bytes(v.encode())
            elf=f.with_name('helengine_psp.elf')
            elf.write_bytes(v.encode())
            products[v]={elf.name:digest(elf)}
            f.with_name('receipt.json').write_bytes(encode(dict(variant=v,pbp_sha256=digest(f),products=products[v])))
            products[v]['receipt.json']=digest(f.with_name('receipt.json'))
        route=[['a'] if i==4 else [] for i in range(12)]
        start=dict(runId='synthetic',recordedUtc='2026-12-16T00:00:00Z',inputs=route,
                   firstFrame=3,armMenu=4,armScene=6,fps=60,serverSha256=audit.pspsession.MCP,
                   emulatorSha256=audit.pspsession.HOST,contentSha256=digest(root/'00/EBOOT.PBP'),
                   contentBSha256=digest(root/'01/EBOOT.PBP'))
        (root/'manifest.json').write_bytes(encode(start))
        self.policy=dict(pins.criteria(),products=products,pairSha256=digest(root/'pair.json'),
                         routeSha256=sha256(encode(route)).hexdigest(),
                         **{k:start[k] for k in ['firstFrame','armScene','armMenu','contentSha256','contentBSha256']})
        (root/'policy.json').write_bytes(encode(self.policy))
        logs={k:Fixture(root,k,start).log for k in LABELS}
        exchanges(root,start,logs)

    def test_package(self):
        """<summary>Project the full synthetic case and detect a modified public document.</summary>"""
        public=self.root/'public'
        result=psp_proof.package(self.root,public,False)
        self.assertEqual(result['checks'],43)
        self.assertEqual(psp_proof.package(self.root,public,True),result)
        notes=self.root/'notes.json'
        rows={label:dict(pngSha256=digest(self.root/label/'frames/0012.png'),
                         updates=14,result=43 if label.startswith('A') else 71) for label in LABELS}
        notes.write_bytes(encode(dict(runId='synthetic',frame=12,images=rows)))
        annotated=psp_proof.package(self.root,public,False,notes)
        self.assertEqual(psp_proof.package(self.root,public,True,notes),annotated)
        self.assertIn('image shows update 14',json.loads((public/'receipt.json').read_bytes())['summaryEn'])
        (public/'receipt.json').write_bytes(b'{}')
        with self.assertRaises(ValueError):
            psp_proof.package(self.root,public,True,notes)

    def test_journal(self):
        """<summary>Reject changed boot, generation, memory, inputs, sequencing, capture and exit.</summary>"""
        path=self.root/'A1/journal.jsonl'
        original=path.read_bytes()
        for name,key,bad in [('launch','ready',False),('status','frame',7),('set_breakpoint','address',0),
                              ('read_memory','hex','deadbeef'),('step','completed',0),
                              ('screenshot','frame',1),('screenshot','rgb','0'*64),('stop','stopped',False)]:
            with self.subTest(method=name,field=key):
                rows=list(map(json.loads,original.splitlines()))
                next(r for r in rows if r['method']==name)['response'][key]=bad
                path.write_bytes(b''.join(map(encode,rows)))
                with self.assertRaises(ValueError):
                    audit.audit(self.root,self.policy)
        path.write_bytes(original+original)
        with self.assertRaises(ValueError):
            audit.audit(self.root,self.policy)

    def test_changed_assets(self):
        """<summary>Reject a changed menu even if both MIPS binaries and their receipts still match.</summary>"""
        (self.root/'00/cooked/menu').write_bytes(b'OTHER')
        with self.assertRaisesRegex(ValueError,'external PSP assets'):
            audit.audit(self.root,self.policy)

    def test_missing_sample(self):
        """<summary>Show that an extra frame or substituted native PNG cannot be projected.</summary>"""
        path=self.root/'A1/frames/0001.png'
        path.write_bytes((path.parent/'0002.png').read_bytes())
        with self.assertRaisesRegex(ValueError,'provenance'):
            audit.audit(self.root,self.policy)


if __name__=='__main__':
    unittest.main()
