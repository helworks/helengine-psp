"""Verify a PSP Update instruction stop against the ELF loaded from DATA.PSP."""
from pathlib import Path
import re
import struct

from pspsession import require, sha

MENU = '_ZN13MenuComponent6UpdateEv'
SCENE = '_ZN21HarnessSceneComponent6UpdateEv'
PRESENT = '_ZN21HarnessSceneComponent11PresentCodeEv'
GAIN = '_ZN21HarnessSceneComponent8CodeGainE'
TICK = 4
RAM = 0x08800000
LIMIT = RAM + 0x01800000


def psp_address(address, length):
    """Check an absolute user address before the transport converts it to a main offset."""
    require(type(address) is int and type(length) is int and RAM <= address < address + length <= LIMIT,
            'outside PSP user RAM')
    return address


def embedded(pbp):
    """Select DATA.PSP from a plaintext, ordered PBP directory."""
    require(len(pbp) >= 40 and pbp[:4] == b'\x00PBP', 'expected PBP')
    offsets = struct.unpack_from('<8I', pbp, 8)
    require(40 <= offsets[0] and list(offsets) == sorted(offsets) and offsets[-1] <= len(pbp),
            'bad PBP offsets')
    elf = pbp[offsets[6]:offsets[7]]
    require(elf.startswith(b'\x7fELF'), 'expected plaintext DATA.PSP')
    return elf


def function(elf, symbol):
    """Return the absolute PC and every linked instruction for the named function."""
    return _extract(Path(elf).read_bytes(), symbol)


def gain_word(elf):
    """Return the address and four bytes read by the gain label formatter."""
    address, word = _extract(Path(elf).read_bytes(), GAIN, 1)
    require(len(word) == 4, 'invalid gain size')
    return address, word


def validate_gain(elf, gain):
    """Check both the label constant and the MIPS Tick * (2**shift + 1) + 1 sequence."""
    data = Path(elf).read_bytes()
    verify_layout(data)
    address, word = _extract(data, GAIN, 1)
    require(gain in (3, 5) and word == struct.pack('<I', gain), 'wrong CodeGain')
    return address, word


def gain(code):
    """Recover the gameplay multiplier from the reviewed MIPS arithmetic."""
    return _arithmetic(code)


def _arithmetic(body):
    require(len(body) >= 64 and len(body) % 4 == 0, 'invalid PresentCode')
    shift = (struct.unpack_from('<I', body, 52)[0] >> 6) & 31
    require(shift in (1, 2), 'unexpected gain shift')
    # lw state; lw tick; move; sll; addu tick; addiu 1.
    expected = (0x8c420044, 0x8c430004, 0x00601025, 0x00021000 | shift << 6, 0x00431021, 0x24420001)
    require(struct.unpack_from('<6I', body, 40) == expected, 'wrong gain arithmetic')
    return (1 << shift) + 1


def verify_layout(data):
    """Bind the field offsets to the actual getter instructions of an unstripped build."""
    # The Code kit optimizes the common engine getters. Replay retained stack frames.
    for symbol, *forms in (
        ('_ZN9Component13get_OwnerCoreEv', (20, '0800428c'), (0, '0800e0030800828c')),
        ('_ZN4Core23get_TotalElapsedSecondsEv', (20, 'c401438cc001428c'), (0, 'c001828c0800e003c401838c')),
        ('_ZN21HarnessSceneComponent12get_ScenarioEv', (20, '2800428c')),
        ('_ZN21HarnessSceneComponent9get_StateEv', (20, '4400428c')),
        ('_ZN12HarnessState8get_TickEv', (20, '0400428c')),
        ('_ZN13TextComponent8get_TextB5cxx11Ev', (28, '40004224'), (4, '4000a524')),
    ):
        _, code = _extract(data, symbol)
        require(any(code.startswith(bytes.fromhex(words), offset) for offset, words in forms),
                'layout changed: ' + symbol)
    _, present = _extract(data, PRESENT)
    _, word = _extract(data, GAIN, 1)
    require(struct.pack('<I', gain(present)) == word, 'CodeGain disagrees with instructions')
    words = struct.unpack(f'<{len(present)//4}I', present)
    require(0x8c420050 in words and 0x8c420054 in words, 'changed text field loads')


def _extract(data, symbol, kind=2):
    """Require a unique symbol in a file-backed section and its exact load mapping."""
    require(len(data) >= 52 and data[:7] == b'\x7fELF\x01\x01\x01' and
            struct.unpack_from('<HHI', data, 16) == (2, 8, 1), 'expected MIPS ELF32 LE executable')
    ph, sh = struct.unpack_from('<II', data, 28)
    header, phsize, nph, shsize, nsh = struct.unpack_from('<5H', data, 40)
    require((header, phsize, shsize) == (52, 32, 40) and ph >= 52 and sh >= 52
            and ph + nph*32 <= len(data) and sh + nsh*40 <= len(data), 'invalid ELF tables')
    segments = list(struct.iter_unpack('<8I', data[ph:ph+nph*32]))
    sections = list(struct.iter_unpack('<10I', data[sh:sh+nsh*40]))
    wanted = symbol.encode('ascii') + b'\0'
    matches = []
    for section in sections:
        if section[1] != 2:
            continue
        start, size, link = section[4:7]
        require(section[9] == 16 and size % 16 == 0 and start + size <= len(data)
                and link < nsh, 'invalid symbol table')
        strings = sections[link]
        require(strings[1] == 3 and sum(strings[4:6]) <= len(data), 'invalid string table')
        names = data[strings[4]:sum(strings[4:6])]
        for name, pc, length, info, _, index in struct.iter_unpack('<IIIBBH', data[start:start+size]):
            if not index or info & 15 != kind or not names.startswith(wanted, name):
                continue
            psp_address(pc, length)
            require(index < nsh and pc % 4 == length % 4 == 0, 'invalid MIPS symbol')
            section = sections[index]
            delta = pc - section[3]
            pos = section[4] + delta
            require(section[1] == 1 and section[2] & 6 == (6 if kind == 2 else 2)
                    and 0 <= delta and delta + length <= section[5]
                    and pos + length <= len(data), 'symbol outside expected section')
            loads = [seg for seg in segments if seg[0] == 1 and seg[2] <= pc
                     and pc + length <= seg[2] + seg[5]]
            require(len(loads) == 1, 'missing or ambiguous PT_LOAD')
            _, offset, base, _, filesz, memsz, flags, _ = loads[0]
            require(offset + pc - base == pos and pc + length <= base + filesz
                    and filesz <= memsz and offset + filesz <= len(data)
                    and flags & 4 and (kind != 2 or flags & 1), 'wrong load mapping')
            matches.append((pc, data[pos:pos+length]))
    require(len(matches) == 1, 'missing or ambiguous ELF symbol ' + symbol)
    return matches[0]


class Witness:
    """Observe exact code and the live receiver before advancing past Update."""

    def __init__(self, g, log, on_hit=None, *, relative_menu=False):
        self.g, self.log, self.on_hit = g, log, on_hit
        self.armed = None
        self.relative_menu = relative_menu
        self.frame_base = None if relative_menu else 0

    def read(self, address, size):
        data = self.g.read(psp_address(address, size), size)
        require(len(data) == size, 'short guest read')
        return data

    def u32(self, address):
        require(address % 4 == 0, 'unaligned word')
        return int.from_bytes(self.read(address, 4), 'little')

    def state_address(self, component):
        """Follow StateValue from the complete HarnessSceneComponent."""
        return psp_address(self.u32(component + 68), 36)

    def tick(self, component):
        return self.counter('scene', self.state_address(component) + TICK)

    def _text(self, component, field):
        text = psp_address(self.u32(component + field), 64 + 25)
        header = self.read(text + 64, 25)
        ptr, length = struct.unpack_from('<II', header)
        require(header[24] == 0 and 0 < length <= 32, 'invalid managed text')
        raw = self.read(ptr, length + 1)
        require(raw[-1:] == b'\0' and raw[:-1].isascii() and b'\0' not in raw[:-1], 'invalid HUD')
        return ptr, raw

    def result(self, component):
        address, raw = self._text(component, 84)
        require(re.fullmatch(rb'RESULT [0-9]{1,10}\x00', raw), 'wrong result label')
        return address, raw

    def hud(self, component):
        held = self._text(component, 80)[1]
        seen = self.result(component)[1]
        return held[:-1].decode('ascii'), seen[:-1].decode('ascii')

    def elapsed(self, address):
        raw = self.read(address, 8)
        seconds, = struct.unpack('<d', raw)
        require(0 <= seconds < (1 << 53) / 1_000_000, 'invalid Core elapsed time')
        value = int(seconds * 1_000_000)
        self.log.counter('menu', self.g.frame-self.frame_base, value, address, raw)
        return value

    def counter(self, phase, address):
        raw = self.read(address, 4)
        value = int.from_bytes(raw, 'little')
        self.log.counter(phase, self.g.frame-self.frame_base, value, address, raw)
        return value

    def _poll(self):
        # PPSSPP counts discarded non-stop notifications (including cpu.resume).
        poll = self.g.call('poll_events')
        require(type(poll['dropped']) is int and poll['dropped'] >= 0, 'missing drain count')
        return [event for event in poll['events'] if event['type'] == 'breakpoint_hit']

    def arm(self, phase, start, expected):
        require(self.armed is None and phase in ('menu', 'scene'), 'invalid witness phase')
        psp_address(start, len(expected))
        require(start % 4 == len(expected) % 4 == 0, 'unaligned code')
        self.g.status()
        require(not self._poll(), 'stale breakpoint hit')
        request = dict(kind='exec', memory_type='main', start=start, end=start,
                       pause_on_hit=True, auto_savestate=False)
        bp = self.g.call('set_breakpoint', request)
        require(type(bp['id']) is int and bp['id'] > 0, 'breakpoint refused')
        self.armed = (bp['id'], phase, start, bytes(expected))
        if bp.get('kind') != 'exec' or bp.get('address') != start:
            self._clear()
            raise ValueError('wrong PPSSPP breakpoint')

    def _clear(self):
        reply = self.g.call('clear_breakpoint', dict(id=self.armed[0]))
        require(reply['cleared'] == self.armed[0], 'breakpoint cleanup failed')
        self.armed = None

    def close(self):
        if self.armed is not None:
            phase = self.armed[1]
            self._clear()
            raise ValueError('missing breakpoint hit for ' + phase)

    def _observe(self):
        bid, phase, start, expected = self.armed
        g = self.g
        g.status()
        hits = self._poll()
        require(len(hits) == 1, 'missing or ambiguous breakpoint event')
        event = hits[0]
        regs = g.registers()['state']
        require(event['kind'] == 'exec' and event['reason'] == 'cpu.breakpoint'
                and event['address'] == start and event['breakpoint_id'] == bid
                and event['pc'] == event['regs']['cpu.pc'] == regs['cpu.pc'] == start
                and event['regs']['cpu.a0'] == regs['cpu.a0']
                and all(regs.get(key) == value for key, value in event['regs'].items()),
                'wrong breakpoint or registers')
        psp_address(regs['cpu.a0'], 4)
        actual = self.read(start, len(expected))
        require(actual == expected, 'guest code differs from ELF at ' + hex(start))
        if self.relative_menu and phase == 'menu':
            require(self.frame_base is None, 'repeated menu origin')
            self.frame_base = g.frame
        require(self.frame_base is not None, 'missing menu origin')
        frame = g.frame - self.frame_base
        self.log.pc(phase, frame, start, start, start+len(expected))
        self.log.code(phase, frame, sha(expected), sha(actual), len(actual))
        if self.on_hit:
            self.on_hit(phase, regs)

    def step(self):
        """Consume one vblank, continuing only the unconsumed part after a verified stop."""
        g = self.g
        if self.armed is None:
            g.step(1)
            return False
        try:
            result = g.call('step', dict(unit='frames', count=1, cpu='main'))
            done = result['completed']
            require(type(done) is int and done in (0, 1) and result['requested'] == 1
                    and result['state'] == 'frozen' and result['start_vblank'] == g.frame
                    and result['end_vblank'] == g.frame+done, 'bad vblank receipt')
            g.frame += done
            if result['status'] == 'completed':
                require(done == 1, 'no vblank progress')
                g.status()
                return False
            require(result['status'] == 'interrupted' and result['reason'] == 'native_halt',
                    'unexpected interruption')
            self._observe()
        except BaseException:
            self._clear()
            raise
        self._clear()
        if not done:
            g.step(1)
        g.status()
        return True
