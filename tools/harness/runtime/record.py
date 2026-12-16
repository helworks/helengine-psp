"""Record the PSP Demo Disc Code route or measure a private timing probe."""
import argparse
from datetime import datetime, timezone
from functools import partial
import os
from pathlib import Path
import re
import struct
import sys

from pspsession import cold, digest, require, HOST, MCP
from presentation import image
from witness import Witness, function, gain as linked_gain, MENU, SCENE, PRESENT, validate_gain
from witness import embedded, verify_layout, TICK
from code_server import collect, media
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'proof'))
from events import Log, LABELS, encode

ROOT = Path(__file__).resolve().parents[4]/'builds/helengine-psp/psp/harness'
PAIR = ROOT/'iteration/native'
WINDOW = (1, 180)
FIRST_FRAME = 47
# PPSSPP displays tick 103 at the final vblank. The frozen HUD in RAM holds tick 104.
SCENE_WINDOW = (20, 140)
PRESSES = ('a:6:10', 'a:24:28')
ELAPSED = 448


def route(window, presses):
    """Convert inclusive button intervals into the input submitted before each step."""
    require(4 < window[0] < window[1] <= 10000, 'invalid scene window')
    inputs = [[] for _ in range(window[-1])]
    for press in presses:
        button, first, last = press.split(':')
        first, last = int(first), int(last)
        require(button in ('a','b','x','y','start','select','up','down',
                           'left','right','l','r')
                and 2 <= first <= last <= len(inputs), 'invalid press')
        for frame in range(first-1, last):
            require(button not in inputs[frame], 'duplicate press')
            inputs[frame].append(button)
    return inputs


INPUTS = route(SCENE_WINDOW, PRESSES)


def capture_this(objects, label, guest, phase, registers):
    """Capture the MIPS receiver at entry to Update."""
    objects[phase] = registers['cpu.a0']
    print(label, guest.frame, phase, hex(objects[phase]), flush=True)


def read_code(version):
    """Resolve each linked range separately for the selected build."""
    package = media(PAIR)[version]
    path = package.with_name('helengine_psp.elf')
    data = path.read_bytes()
    require(embedded(package.read_bytes()) == data, 'DATA.PSP differs from linked ELF')
    verify_layout(data)
    word = validate_gain(path, 3 if version == 'A' else 5)
    return {"gain": word, **{k:function(path, sym) for k, sym in [('menu', MENU), ('scene', SCENE),
                                                 ('present', PRESENT)]}}


def observe(w, objects, phase):
    """Read a counter through a fresh pointer at each sample."""
    if phase == 'menu':
        value = w.elapsed(w.u32(objects[phase]+8)+ELAPSED)
        print(w.g.frame, 'elapsed', value, flush=True)
    else:
        scene = objects[phase]
        require(w.u32(scene+40) == 6, 'wrong scenario')
        value = w.tick(scene)
        print(w.g.frame, 'tick', value, flush=True)
    return value


def finish(w, objects, code, tick, version):
    """Bind the output to private guest reads, including the exact displayed string."""
    scene = objects['scene']
    pointer, word = code['gain']
    require(w.read(pointer, len(word)) == word, 'wrong CodeGain in guest')
    address, active = code['present']
    require(w.read(address, len(active)) == active, 'wrong arithmetic in guest')
    address, raw = w.result(scene)
    value = int(raw[7:-1])
    gain = linked_gain(active)
    require(gain == (3 if version == 'A' else 5), 'wrong linked gain')
    require(w.hud(scene) == (f'REV 1  GAIN {gain}', f'RESULT {value}'), 'wrong code HUD')
    require(value == tick*gain+1, 'wrong code result')
    return value, address, raw


def frame_png(g, frames, n, repeat=False):
    """Capture the frozen frame, keeping the repeat only in the journal."""
    return image(*g.view.rgb(), None if repeat else frames/f'{n:04d}.png')


def drive(g, manifest, version, log, code, capture, *, probe=False, deadline=WINDOW[1], samples=()):
    """Drive the same observations on a live guest and an independent journal reader."""
    inputs = manifest['inputs']
    require(g.frame == 0 and inputs[0] == [], 'expected a neutral cold launch')
    objects = {}
    w = Witness(g, log, partial(capture_this, objects, log.label, g), relative_menu=True)
    g.input([])
    while g.frame < manifest['armMenu']-1:
        g.step(min(300, manifest['armMenu']-1-g.frame))
    w.arm('menu', *code['menu'])
    while g.frame < deadline and w.armed is not None:
        w.step()
    if probe and w.armed is not None:
        address, expected = code['menu']
        print('menu miss', g.frame, hex(g.registers()['state']['cpu.pc']),
              'mapped', w.read(address, len(expected)) == expected, flush=True)
        capture(0)
    w.close()
    first = w.frame_base
    if first == g.frame:
        g.step(1)
    require(first is not None and g.frame == first+1, 'missing first menu frame')
    if probe:
        print('firstFrame', first, flush=True)
        elapsed_address = w.u32(objects['menu']+8)+ELAPSED
    else:
        require(first == manifest['firstFrame'], 'menu frame changed')
    tick = scene_sample = previous = None
    for n, buttons in enumerate(inputs, 1):
        if n == manifest['armScene']:
            w.arm('scene', *code['scene'])
        if n > 1:
            if inputs[n-2] != buttons:
                g.input(buttons)
            if w.step():
                scene_sample = n + 4
                require(probe or scene_sample < len(inputs), 'scene hit too late')
        require(g.frame == first+n, 'image outside logical frame')
        if probe:
            seconds, = struct.unpack('<d', w.read(elapsed_address, 8))
            if seconds != previous or n == len(inputs):
                if 'scene' in objects:
                    scene = objects['scene']
                    require(w.u32(scene+40) == 6, 'wrong scenario')
                    tick = w.u32(w.state_address(scene)+TICK)
                print('probe', n, g.frame, seconds, buttons, tick, flush=True)
                previous = seconds
            if not samples or n in samples or n == len(inputs):
                print('image', n, capture(n)['rgb'][:12], flush=True)
            continue
        pic = capture(n)
        log.step(n, buttons, pic['png'])
        if n in (1, 4):
            observe(w, objects, 'menu')
        if n == len(inputs):
            w.close()
        if n == scene_sample or n == len(inputs):
            tick = observe(w, objects, 'scene')
    if probe:
        w.close()
        print('result', finish(w, objects, code, tick, version)[0], flush=True)
        return
    require(capture(n, repeat=True)['rgb'] == pic['rgb']
            and g.status()['frame'] == first+len(inputs), 'unstable endpoint')
    value, address, raw = finish(w, objects, code, tick, version)
    log.finish(len(inputs), value, tick*(3 if version == 'A' else 5)+1, address, raw)


def run(root, manifest, label, probe, live=None, deadline=WINDOW[1], samples=()):
    """Keep one frozen endpoint alive until the client issues the next request."""
    version = label[0]
    expected = manifest['contentSha256' if version == 'A' else 'contentBSha256']
    code = read_code(version)
    out = root/label
    with cold(media(PAIR)[version], expected, out) as g:
        log = Log(None if probe else root, manifest, label)
        frames = out/'frames'
        frames.mkdir()
        drive(g, manifest, version, log, code, partial(frame_png, g, frames),
              probe=probe, deadline=deadline, samples=samples)
        if live:
            live.finish(g, label, log)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run')
    parser.add_argument('--probe', action='store_true')
    parser.add_argument('--window', nargs=2, type=int, help='absolute first and last step to seek menu')
    parser.add_argument('--press', action='append', help='button:first:last relative to hit, inclusive')
    parser.add_argument('--scene', nargs=2, type=int, help='scene arm frame and endpoint relative to hit')
    parser.add_argument('--sample', nargs='+', type=int, help='relative probe images to capture')
    args = parser.parse_args()
    require(re.fullmatch('[a-z0-9-]+', args.run), 'invalid name')
    require(args.probe or not (args.window or args.press or args.sample or args.scene), 'probe-only options')
    start, deadline = args.window or WINDOW
    require(1 <= start < deadline <= 10000, 'invalid menu window')
    scene = tuple(args.scene or SCENE_WINDOW)
    inputs = route(scene, args.press if args.press is not None else PRESSES)
    samples = args.sample or []
    require(all(0 < n <= len(inputs) for n in samples), 'invalid sample frame')
    root = Path(os.environ['HELWORKS_SWEET_TEMP'])/args.run if args.probe else ROOT/'proof'
    manifest = dict(runId=args.run, recordedUtc=datetime.now(timezone.utc).isoformat().replace('+00:00','Z'),
                    emulatorSha256=HOST, serverSha256=MCP, contentSha256=digest(media(PAIR)['A']),
                    fps=60, inputs=inputs, firstFrame=FIRST_FRAME, armMenu=start, armScene=scene[0])
    if args.probe:
        manifest.update(probe=True, window=[start, deadline], samples=samples)
    else:
        manifest.update(contentBSha256=digest(media(PAIR)['B']))
        require(manifest['contentSha256'] != manifest['contentBSha256'], 'same media')
    root.mkdir()
    (root/'manifest.json').write_bytes(encode(manifest))
    if args.probe:
        run(root, manifest, LABELS[0], True, deadline=deadline, samples=samples)
    else:
        collect(root, manifest, PAIR)
