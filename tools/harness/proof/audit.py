"""Reconcile the live proof log with the retained MCP journal and EBOOT pair."""
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import contextlib

import sys

from events import LABELS, REJECTIONS, Log, encode, require
from media import digest

HERE = Path(__file__).resolve().parent
PAIR = HERE.parents[3]/'builds/helengine-psp/psp/harness/pair'
BUILDS = PAIR.parent/'iteration/native'
sys.path.insert(0, str(HERE.parent/'runtime'))
from receipts import ReplayGuest
from functools import partial
import pspsession
import record
import witness
import code_server


def rows(path):
    """<summary>Read the ordered entries without discarding duplicate or failed exchanges.</summary>"""
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def replay(folder, start):
    """<summary>Rebuild expected live records and compare the complete observations document.</summary>"""
    label = folder.name
    recorded = rows(folder/'events.jsonl')
    log = Log(None, start, label)
    for row in recorded[1:]:
        raw = row['raw']
        op = raw['operation'].split('.')[-1]
        if op == 'input':
            continue  # emitted together with result
        method = log.reject if op in REJECTIONS else {
            'step': log.step, 'pc': log.pc, 'code': log.code, 'before': log.counter,
            'counter': log.counter, 'result': log.finish, 'replay':log.rerun}[op]
        args = list(raw['args'])
        if op in ('before','counter','result'):
            args[-1] = bytes.fromhex(args[-1])
        method(*args)
    require(encode(log.rows) == encode(recorded) and
            encode(log.data) == encode(json.loads((folder/'observations.json').read_bytes())),
            f'{label} events or observations changed')
    tail = ['reject.'+k for k in REJECTIONS] if label == 'A1' else [label+'.replay']
    require([row['event']['checkId'] for row in recorded[-len(tail)-1:]] == [label+'.result',*tail],
            'missing final result or Code acknowledgements')
    return log


def wsl(file):
    """<summary>Recover the original absolute WSL path for journal request comparisons.</summary>"""
    path = file.resolve().as_posix()
    if path[1:3] == ':/':
        path = '/mnt/'+path[0].lower()+path[2:]
    return PurePosixPath(path)


def verify_code(root, start, logs, generations):
    """<summary>Check all Code requests, rejected calls, stable guest replies and replay differences.</summary>"""
    recording = code_server.recording(start, logs['A1'].data)
    require(recording == (root/'recording.json').read_bytes(), 'recording mismatch')
    rid = sha256(recording).hexdigest()
    target = len(start['inputs'])
    requests = code_server.requests(wsl(root), wsl(BUILDS), rid, target)
    for req, pair in zip(requests, rows(root/'code.jsonl'), strict=True):
        i = req['id']
        if i == 1:
            result = dict(protocolVersion=code_server.PROTOCOL, capabilities=dict(tools={}),
                          serverInfo=dict(name='helworks-psp-code',version='1'))
        elif i == 2:
            result = dict(tools=code_server.TOOLS)
        elif i in (5,7,9,11):
            kind = code_server.REASONS[(i-5)//2]
            result = dict(isError=True,content=[dict(type='text',text=kind)])
            require(logs['A1'].rows[-4+(i-5)//2]['raw']['args'][-2:] == [req,pair['response']],
                    'wrong logged rejection')
        else:
            label = 'A1' if i <= 12 else LABELS[(i-11)//2]
            log = logs[label]
            value = dict(recording_id=rid,generation=generations[label],frame=target,state='frozen',
                         label=label,image=log.frames[-1]['pngSha256'],result=log.data['result']['value'],
                         content=start['contentSha256' if label[0]=='A' else 'contentBSha256'],qualification=False)
            if i in (13,15,17):
                value['firstImage'] = next((a['frame'] for a,b in zip(logs['A1'].frames,log.frames,strict=True)
                                            if a!=b),None)
                require(log.rows[-1]['raw']['args'][-2:] == [req,pair['response']], 'wrong logged replay')
            result = code_server.success(value)
        expected = dict(request=req,response=dict(jsonrpc='2.0',id=i,result=result))
        require(encode(pair) == encode(expected), f'Code RPC mismatch at {i}')


def capture(guest, n, repeat=False):
    """<summary>Require each intended image at the exact position in the continuous journal.</summary>"""
    require((n==len(guest.frames) if repeat else n==len(guest.frames)+1)
            and guest.frame==guest.first+n,'wrong relative capture')
    guest.view.rgb()
    source,png,rgb=guest.frames[-1]
    return dict(png=png,rgb=rgb)


def verify_run(folder,start,disc,log,code):
    """<summary>Replay the CPU witness over recorded RPCs, consuming every PNG and final memory check.</summary>"""
    label=log.label
    guest=ReplayGuest(rows(folder/'journal.jsonl'),wsl(disc),json.loads((folder/'arguments.json').read_bytes()),
                      folder,start)
    derived=Log(None,start,label)
    with contextlib.redirect_stdout(None):
        record.drive(guest,start,label[0],derived,code,partial(capture,guest))
    count=4 if label=='A1' else 1
    require(encode(derived.rows)==encode(log.rows[:-count])
            and encode(derived.data)==encode(log.data),'witness differs from events')
    result=derived.data['result']
    raw=bytes.fromhex(result['raw'])
    for _ in range(6 if label=='A1' else 2):
        guest.status()
        require(guest.frame==start['firstFrame']+result['frame']
                and guest.read(result['address'],len(raw))==raw,'final status changed')
    guest.stop()
    return guest


def assets(folder):
    """<summary>Bind the externally loaded cooked scene, menu and fonts to the staged pair.</summary>"""
    paths=[folder/'cooked',*(folder/'cooked').rglob('*')]
    require(all(not path.is_symlink() for path in paths),'linked cooked assets')
    table={path.relative_to(folder).as_posix():digest(path) for path in paths if path.is_file()}
    require(table,'missing cooked assets')
    return dict(files=len(table),sha256=sha256(json.dumps(table,sort_keys=True).encode()).hexdigest())


def executable(disc,version):
    """<summary>Bind the MIPS witness to the actual DATA.PSP section of each launch.</summary>"""
    elf=disc.with_name('helengine_psp.elf')
    require(elf.is_file() and not elf.is_symlink() and not disc.is_symlink(),'invalid PSP media')
    require(witness.embedded(disc.read_bytes())==elf.read_bytes(),'PBP differs from linked ELF')
    witness.verify_layout(elf.read_bytes())
    receipt=json.loads(disc.with_name('receipt.json').read_bytes())
    pair=json.loads((PAIR/'pair.json').read_bytes())
    require(assets(disc.parent)==pair['variants'][version]['staged-content']
            ==pair['variants']['A']['staged-content'],'changed external PSP assets')
    require(receipt['variant']==version and receipt['pbp_sha256']==digest(disc)
            and receipt['products'][elf.name]==digest(elf),'incompatible native receipt')
    witness.validate_gain(elf,3 if version=='A' else 5)
    return elf


def identical_replays(logs):
    """<summary>Compare every guest screenshot from the first menu stop through the result.</summary>"""
    for version in 'AB':
        first, second = logs[version+'1'].frames, logs[version+'2'].frames
        for a,b in zip(first,second,strict=True):
            require(a == b, f"{version} replay image mismatch at frame {a['frame']}")
    require(logs['A1'].frames != logs['B1'].frames, 'no visual change between discs')


def audit(root, policy):
    """<summary>Apply the external build and input policy to four complete cold boots.</summary>"""
    start = json.loads((root/'manifest.json').read_bytes())
    require(re.fullmatch('[a-z0-9._-]{1,80}',start['runId']) and
            re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z',start['recordedUtc']), 'run identity')
    require(all(type(start[k]) is int and start[k] == policy[k] for k in ('firstFrame','armMenu','armScene'))
            and start['firstFrame'] >= start['armMenu']-1 >= 0 and 1 < start['armScene'] < len(start['inputs']), 'wrong initial frame')
    require(start['fps'] == 60 and start['serverSha256'] == pspsession.MCP
            and start['emulatorSha256'] == pspsession.HOST, 'unexpected host or timing')
    require(start['contentSha256'] != start['contentBSha256'] and
            all(start[k] == policy[k] for k in ('contentSha256','contentBSha256')) and
            policy['pairSha256'] == digest(PAIR/'pair.json') and
            policy['routeSha256'] == sha256(encode(start['inputs'])).hexdigest(), 'wrong disc pair or input route')
    route = start['inputs']
    require(any(route) and route[0]==[] and all(isinstance(keys,list) and keys in ([],['a'])
                               for keys in route), 'unexpected route')
    frames, events, values, generations, logs = [], [], {}, {}, {}
    evidence = {'manifest.json':digest(root/'manifest.json'), 'pairSha256':digest(PAIR/'pair.json')}
    for label in LABELS:
        folder = root/label
        version = label[0]
        disc = code_server.media(BUILDS)[version]
        elf=executable(disc,version)
        require(digest(disc) == start['contentSha256' if version=='A' else 'contentBSha256'], 'changed PBP')
        require(policy['products'][version][elf.name]==digest(elf)
                and policy['products'][version]['receipt.json']==digest(disc.with_name('receipt.json')),
                'modified MIPS binary or build receipt')
        evidence[f'{version}/{elf.name}']=digest(elf)
        evidence[f'{version}/receipt.json']=digest(disc.with_name('receipt.json'))
        evidence[f'{version}/cooked']=assets(disc.parent)['sha256']
        for name in ('journal.jsonl','arguments.json','observations.json','events.jsonl'):
            evidence[f'{label}/{name}'] = digest(folder/name)
        log = replay(folder,start)
        functions=record.read_code(version)
        guest=verify_run(folder,start,disc,log,functions)
        generations[label]=guest.generation
        logs[label]=log
        evidence[version+'PresentSha256']=sha256(functions['present'][1]).hexdigest()
        values[label]=log.data['result']['value']
        events.extend(row['event'] for row in log.rows)
        frames.extend(guest.frames)
    identical_replays(logs)
    require(len(set(generations.values()))==4 and values['A1']==values['A2']!=values['B1']==values['B2']
            and evidence['APresentSha256'] != evidence['BPresentSha256'], 'rerun mismatch')
    verify_code(root, start, logs, generations)
    for name in ('recording.json','code.jsonl'):
        evidence[name] = digest(root/name)
    checks = [e['checkId'] for e in events if e['type']=='check']
    require(sorted(checks) == sorted(policy['requiredChecks']), 'incomplete or duplicate checks')
    return start, frames, sorted(events,key=lambda e:e['t']), values, evidence
