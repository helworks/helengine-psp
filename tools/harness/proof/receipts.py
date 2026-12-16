"""Offline replay of the exact PSP MCP receipts. This module never starts a process."""
from hashlib import sha256
from io import BytesIO
from pathlib import PurePosixPath
import re

from PIL import Image

from events import encode, require
import pspsession
import presentation


def decode_frame(png, receipt, frame):
    """<summary>Authenticate the original PNG and RGB independently against the frozen observation.</summary>"""
    with Image.open(BytesIO(png),formats=['PNG']) as image:
        require(image.mode=='RGB' and image.size==(480,272) and image.n_frames==1,'native RGB PNG')
        rgb=presentation.Frame(image.tobytes())
    proof=dict(frame=frame,format='png',width=480,height=272,byte_len=len(png),
               sha256=sha256(png).hexdigest(),rgb=sha256(rgb).hexdigest())
    require(encode(proof)==encode(receipt),'wrong screenshot provenance')
    rgb.png=png
    return rgb


class ReplayGuest(pspsession.Guest):
    """<summary>Consume only the exchanges expected by the recorder and the unmodified PSP witness.</summary>"""
    def __init__(self,entries,disc,wrapper,folder,start):
        """<summary>Bind boot, launch plan, debugger, staged EBOOT and private GLES presentation.</summary>"""
        self.entries=iter(entries)
        self.index=2
        self.end=0
        self.folder=folder
        self.first=start['firstFrame']
        self.count=len(start['inputs'])
        self.frames=[]
        self.cpu='main'
        self.call('bootstrap')
        params=dict(system='psp',content_path=str(disc))
        plan=self.call('launch_plan',params)['preferred_launcher']
        args=dict(params,name='psp_session')
        require(plan['tool']=='launch' and plan['args']==args,'unexpected launcher')
        launch=self.call('launch',dict(args,start_frozen=True,display=False,sound=False))
        self.runtime=launch['runtime_instance']
        self.pid=launch['pid']
        self.generation=launch['launch_id']
        self.first_frame=self.frame=0
        boot=launch['launch_start']
        require(boot['controlled'] is True and boot['requested_frozen'] is True
                and boot['entry_boundary_active'] is True
                and boot['boundary']==boot['current_boundary']=='pre_first_instruction'
                and boot['real_time_clock']['mode']=='fixed'
                and boot['real_time_clock']['base_seconds']==1583280000,'wrong boot boundary')
        port=launch['port']
        ws=launch['ws_port']
        require(re.fullmatch('launch-[a-z0-9]+',self.generation)
                and launch['connected'] and launch['ready'] and launch['state']=='frozen'
                and launch['display'] is False and launch['adapter']=='ppsspp'
                and self.runtime['content']==str(disc) and self.runtime['launch_id']==self.generation
                and self.runtime['emulator_pid']==launch['ppsspp_pid']==self.pid>0
                and self.runtime['bridge_pid']==launch['bridge_pid']>0
                and self.runtime['adapter']=='ppsspp' and self.runtime['system']=='psp'
                and self.runtime['build']=='d1d301c-dirty' and self.runtime['start_frozen'] is True
                and self.runtime['port']==port and self.runtime['backend_endpoint']==f'127.0.0.1:{ws}',
                'unexpected PSP generation')
        base=PurePosixPath(wrapper['binary']).parent
        require(wrapper['binary']==str(base/'PPSSPPHeadless') and wrapper['sha256']==pspsession.HOST
                and launch['binary']==str(base/'candidate-wrapper.py')
                and launch['bridge']==str(base/'emucap-ppsspp-bridge')
                and wrapper['arguments']==[f'--debugger={ws}','--graphics=gles',str(disc)]
                and wrapper['environment']==dict(DISPLAY=':91',EMUCAP_HEADLESS_PRESENT='1',
                    EMUCAP_HEADLESS_PRESENT_FROZEN='1',EMUCAP_HEADLESS_FROZEN_GATE=None,
                    SDL_VIDEO_FORCE_EGL='1',LD_LIBRARY_PATH=str(base/'deps')),'wrong PSP wrapper')
        s=self.status()
        self.revision=self.call('debug',dict(operation='describe'))['capability_revision']
        require(s['capability_revision']==self.revision and s['debugger'] is True,'PSP debugger')
        self.view=presentation.Presentation(self)

    def call(self,name,args=None,*,frame=None):
        """<summary>Consume a single request in order and verify timing, identity, buttons and pixels.</summary>"""
        row=next(self.entries,None)
        args=args or {}
        require(row and row['index']==self.index and row['method']==name
                and encode(row['params'])==encode(args) and self.end<=row['startNs'] and 0<row['startNs']<=row['endNs'],f'expected {self.index} {name}')
        self.index+=1
        self.end=row['endNs']
        r=row['response']
        if name=='status':
            self.identity(r['runtime_instance'])
            require(r['system']=='psp' and r['adapter']=='ppsspp-rust-ws' and r['connected']
                    and r['server_build']==self.runtime['build'] and r['state']=='frozen'
                    and r['emulator_build']=='925b8b4-dirty','unexpected PSP status')
        if name=='debug' and args['operation']=='set_input':
            require(r['buttons']==args['arguments']['buttons'],'wrong buttons')
        if name=='screenshot':
            n=min(len(self.frames)+1,self.count)
            require(frame==self.frame==self.first+n and len(self.frames)<=self.count,'capture boundary')
            path=self.folder/'frames'/f'{n:04}.png'
            require(path.is_file() and not path.is_symlink(),'missing native PNG')
            rgb=decode_frame(path.read_bytes(),r,frame)
            self.frames.append((path,r['sha256'],r['rgb']))
            return rgb
        return r

    def identity(self,runtime):
        """<summary>Reject changes in either process or its managed generation.</summary>"""
        for k in ('system','adapter','launch_id','emulator_pid','bridge_pid','build','content','port',
                  'backend_endpoint','start_frozen'):
            require(runtime[k]==self.runtime[k],f'changed runtime {k}')

    def stop(self):
        """<summary>Verify both exit receipts and a duplicate final frame without adding it to the video.</summary>"""
        r=self.call('stop',dict(launch_id=self.generation))
        self.identity(r['runtime_instance'])
        require(r['stopped'] is True and r['launch_id']==self.generation and r['processes']['completed']
                and next(self.entries,None) is None,'incomplete stop')
        for process in ('bridge','emulator'):
            end=r['processes'][process]
            require(end['after']=='exited' and end['pid']==self.runtime[process+'_pid'],'wrong exit')
        require(len(self.frames)==self.count+1 and self.frames[-2]==self.frames[-1]
                and len(list((self.folder/'frames').iterdir()))==self.count,'missing or extra frames')
        self.frames.pop()
