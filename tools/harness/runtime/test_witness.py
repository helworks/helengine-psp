"""PSP witness checks using in-memory segments, guest reads and transport receipts."""
import struct
import os
from pathlib import Path
import unittest
from unittest.mock import Mock

import witness as w


PC = w.RAM + 0x4000
THIS = w.RAM + 0x200000
CODE = bytes.fromhex('0800e00300000000')


def elf(symbol=w.MENU, kind=2, flags=6, mapped=PC, duplicate=False):
    header = bytearray(52)
    struct.pack_into('<7s', header, 0, b'\x7fELF\x01\x01\x01')
    struct.pack_into('<HHI', header, 16, 2, 8, 1)
    struct.pack_into('<II', header, 28, 52, 84)
    struct.pack_into('<5H', header, 40, 52, 32, 1, 40, 4)
    strings = b'\0' + symbol.encode() + b'\0'
    entries = struct.pack('<IIIBBH', 1, PC, len(CODE), 16 | kind, 0, 1) * (1+duplicate)
    header += struct.pack('<8I', 1, 244, mapped, mapped, 8, 8, 5, 4)
    header += bytes(40)
    header += struct.pack('<10I', 0, 1, flags, PC, 244, 8, 0, 0, 4, 0)
    header += struct.pack('<10I', 0, 3, 0, 0, 252, len(strings), 0, 0, 1, 0)
    header += struct.pack('<10I', 0, 2, 0, 0, 252+len(strings), len(entries), 2, 0, 4, 16)
    return bytes(header) + CODE + strings + entries


def text(value):
    return [struct.pack('<I', THIS), struct.pack('<II17x', THIS + 72, len(value)), value+b'\0']


class Tests(unittest.TestCase):
    def setUp(self):
        self.g, self.log, self.callback = Mock(frame=9), Mock(), Mock()
        self.w = w.Witness(self.g, self.log, self.callback, relative_menu=True)
        self.regs = {'cpu.pc': PC, 'cpu.a0': THIS}
        self.event = dict(type='breakpoint_hit', kind='exec', address=PC, breakpoint_id=2,
                          reason='cpu.breakpoint', pc=PC, regs=dict(self.regs))
        self.poll = dict(events=[], dropped=1)
        self.reply = dict(status='interrupted', reason='native_halt', completed=0, requested=1,
                          state='frozen', start_vblank=9, end_vblank=9)
        self.g.registers.return_value = dict(state=self.regs)
        self.g.call.side_effect = self.call
        self.g.step.side_effect = self.advance
        self.g.read.return_value = CODE

    def advance(self, n):
        self.g.frame += n

    def call(self, method, args=None):
        return dict(poll_events=self.poll, set_breakpoint=dict(id=2, kind='exec', address=PC),
                    step=self.reply, clear_breakpoint=dict(cleared=2))[method]

    def arm(self):
        self.w.arm('menu', PC, CODE)
        self.poll['events'] = [self.event]

    def test_load_segment(self):
        self.assertEqual(w._extract(elf(), w.MENU), (PC, CODE))
        self.assertEqual(w._extract(elf(w.GAIN, 1, 2), w.GAIN, 1), (PC, CODE))
        for bad in [elf(flags=2), elf(mapped=PC+4), elf(duplicate=True), elf()[:-1], elf(w.SCENE)]:
            with self.assertRaises(ValueError):
                w._extract(bad, w.MENU)
        for bad in [w.RAM-1, w.LIMIT-3]:
            with self.assertRaises(ValueError):
                self.w.u32(bad)

    def test_pbp(self):
        payload = elf()
        header = struct.pack('<4sI8I', b'\0PBP', 1, *([40]*7), 40+len(payload))
        self.assertEqual(w.embedded(header+payload+b'DATA.PSAR'), payload)
        with self.assertRaises(ValueError):
            w.embedded(header + payload[:-1])

    def test_gain(self):
        code = bytearray(40)+bytes.fromhex('4400428c0400438c25106000401002002110430001004224')
        self.assertEqual(w.gain(code), 3)
        code[52] = 0x80
        self.assertEqual(w.gain(code), 5)
        for n in (40, 44, 48, 52, 56, 60):
            bad = code.copy()
            bad[n] ^= 1
            with self.assertRaises(ValueError):
                w.gain(bad)

    def test_hit_and_finish_frame(self):
        self.arm()
        self.assertTrue(self.w.step())
        self.assertEqual((self.w.frame_base, self.g.frame), (9, 10))
        self.g.read.assert_called_once_with(PC, len(CODE))
        self.callback.assert_called_once_with('menu', self.regs)
        self.log.pc.assert_called_once_with('menu', 0, PC, PC, PC+len(CODE))
        self.log.code.assert_called_once_with('menu', 0, w.sha(CODE), w.sha(CODE), len(CODE))
        self.g.step.assert_called_once_with(1)
        self.w.close()

    def test_hit_with_completed_vblank(self):
        self.arm()
        self.reply.update(completed=1, end_vblank=10)
        self.assertTrue(self.w.step())
        self.g.step.assert_not_called()
        self.assertEqual(self.g.frame, 10)

    def test_missed_breakpoint(self):
        self.w.arm('menu', PC, CODE)
        self.reply.update(status='completed', completed=1, end_vblank=10)
        self.assertFalse(self.w.step())
        with self.assertRaisesRegex(ValueError, 'missing breakpoint'):
            self.w.close()

    def test_rejections_release_breakpoint(self):
        for change in (lambda: self.event.update(breakpoint_id=99),
                       lambda: self.event.update(reason='manual'),
                       lambda: self.event.update(pc=PC+4),
                       lambda: self.regs.update({'cpu.a0': THIS+4}),
                       lambda: self.poll['events'].append(self.event),
                       lambda: self.reply.update(reason='cancelled'),
                       lambda: self.reply.update(end_vblank=10),
                       lambda: self.g.read.configure_mock(return_value=bytes(8))):
            self.setUp()
            self.arm()
            change()
            with self.assertRaises(ValueError):
                self.w.step()
            self.assertIsNone(self.w.armed)
            self.g.step.assert_not_called()

    def test_hud_and_tick(self):
        self.w.frame_base = 8
        self.g.read.side_effect = text(b'REV 1  GAIN 3') + text(b'RESULT 22')
        self.assertEqual(self.w.hud(THIS), ('REV 1  GAIN 3', 'RESULT 22'))
        self.g.read.side_effect = [struct.pack('<I', THIS+256), struct.pack('<I', 7)]
        self.assertEqual(self.w.tick(THIS), 7)
        self.log.counter.assert_called_once_with('scene', 1, 7, THIS+260, struct.pack('<I', 7))
        self.g.read.side_effect = [struct.pack('<d', 1.25)]
        self.assertEqual(self.w.elapsed(THIS), 1250000)
        self.g.read.side_effect = text(b'RESULT 5\0x')
        with self.assertRaises(ValueError):
            self.w.result(THIS)

    @unittest.skipUnless(os.getenv('PSP_WITNESS_PAIR'), 'set PSP_WITNESS_PAIR to the native A/B directory')
    def test_native_pair(self):
        for version, gain in [('00', 3), ('01', 5)]:
            root = Path(os.environ['PSP_WITNESS_PAIR']) / version
            path = root / 'helengine_psp.elf'
            data = path.read_bytes()
            self.assertEqual(w.embedded((root/'EBOOT.PBP').read_bytes()), data)
            w.verify_layout(data)
            w.validate_gain(path, gain)
            menu, scene = w.function(path, w.MENU), w.function(path, w.SCENE)
            self.assertNotEqual(menu[0], scene[0])


if __name__ == '__main__':
    unittest.main()
