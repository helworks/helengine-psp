"""Calculate the independent PSP criteria before collecting any proof."""
from hashlib import sha256
import json

from audit import PAIR, BUILDS, executable, code_server, record
from events import LABELS, PHASES, REJECTIONS, encode, require
from media import digest


def criteria():
    """<summary>Define the expected four runs, eight CPU witnesses and four refusal cases.</summary>"""
    checks=[]
    identities=[]
    for label in LABELS:
        checks.append(label+'.menu.start')
        for name in PHASES:
            phase=label+'.'+name
            identity={k:phase+'.'+k for k in ['code','pc','counter']}
            checks.extend(identity.values())
            identities.append(dict(phase=phase,**identity))
        checks.extend([label+'.input',label+'.result'])
        checks.extend(['reject.'+key for key in REJECTIONS] if label=='A1' else [label+'.replay'])
    return dict(platform='psp',feature='codeRerun',id='psp-code-menu/1',requiredChecks=checks,identity=identities)


def pins():
    """<summary>Derive media and route hashes from the input pair without consulting measured results.</summary>"""
    require(type(record.FIRST_FRAME) is int and record.WINDOW[0]-1<=record.FIRST_FRAME<=record.WINDOW[1],
            'review the first menu frame in record.py')
    values=dict(criteria(),firstFrame=record.FIRST_FRAME,armMenu=record.WINDOW[0],
                armScene=record.SCENE_WINDOW[0],pairSha256=digest(PAIR/'pair.json'),
                routeSha256=sha256(encode(record.INPUTS)).hexdigest(),products={})
    present=set()
    for version,disc in code_server.media(BUILDS).items():
        elf=executable(disc,version)
        code=record.read_code(version)
        require(code['menu'][1] and code['scene'][1],'missing code')
        present.add(code['present'][1])
        receipt=disc.with_name('receipt.json')
        info=json.loads(receipt.read_bytes())
        sources=PAIR/version/'assets/codebase/Harness'
        generated=PAIR/version/'generated-core'
        for key,path,names in [
            ('inputs',sources,['HarnessSceneComponent.cs','HarnessState.cs']),
            ('generated',generated,[base+ext for base in ['HarnessSceneComponent','HarnessState']
                                    for ext in ['.hpp','.cpp']])]:
            require(info[key]=={name:digest(path/name) for name in names},'unmatched PSP '+key)
        values['products'][version]={elf.name:digest(elf),receipt.name:digest(receipt)}
        values['contentSha256' if version=='A' else 'contentBSha256']=digest(disc)
    require(len(present)==2 and values['contentSha256']!=values['contentBSha256'],'identical builds')
    return values


if __name__=='__main__':
    print(json.dumps(pins(),indent=2))
