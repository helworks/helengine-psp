"""Exercise the PSP preview contract against retained native A/B without an emulator."""
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

import edits


class EditTests(unittest.TestCase):
    """<summary>Check the full PBP envelope, virtual words and both preview directions.</summary>"""

    def test_native_binding(self):
        """<summary>Verify the actual MIPS word, formatter data and Update on disk.</summary>"""
        pair = edits.references()
        self.assertEqual(len(pair), 2)
        for name, gain in [('00', 3), ('01', 5)]:
            folder = edits.REFERENCE / name
            package = (folder / edits.PBP).read_bytes()
            item = pair[edits.sha(package)]
            image = (folder / edits.ELF).read_bytes()
            self.assertEqual(edits.witness.embedded(package), image)
            self.assertEqual(item['rom'], edits.sha(image))
            self.assertEqual(item['gain'], gain)
            self.assertEqual(item['update'], edits.witness.function(folder / edits.ELF, edits.witness.SCENE))
            self.assertEqual(item['code'], edits.witness.function(folder / edits.ELF, edits.witness.PRESENT))
            fields = {pc: package[pos:pos + size] for pos, pc, size in item['fields']}
            self.assertEqual(fields, {
                item['code'][0] + 52: struct.pack('<I', 0x21040 if gain == 3 else 0x21080),
                item['variable']: struct.pack('<I', gain),
            })

    def test_round_trip(self):
        """<summary>Rebuild both full PBPs with exactly two aligned guest writes.</summary>"""
        a, b = edits.references().values()
        for before, after in [(a, b), (b, a)]:
            source, target, fields = before['disc'], after['disc'], before['fields']
            self.assertEqual(edits.changes(source, source, fields), [])
            delta = edits.changes(source, target, fields)
            self.assertEqual(len(delta), 2)
            result = bytearray(source)
            for (pos, pc, size), (address, old, new) in zip(fields, delta):
                self.assertEqual((address, len(old), len(new)), (pc, 4, 4))
                self.assertEqual(result[pos:pos + size], old)
                result[pos:pos + size] = new
            self.assertEqual(result, target)

    def test_unapproved_packages(self):
        """<summary>Reject hybrids, extra bytes and caller-supplied ranges.</summary>"""
        a, b = edits.references().values()
        source, target, fields = a['disc'], b['disc'], a['fields']
        self.assertIsNone(edits.changes(source, target, fields[::-1]))
        self.assertIsNone(edits.changes(source, target[:-1], fields))
        for pos in [0, 40, fields[0][0], fields[1][0], len(target) - 1]:
            edited = bytearray(target)
            edited[pos] ^= 1
            self.assertIsNone(edits.changes(source, bytes(edited), fields))
            if pos not in [field[0] for field in fields]:
                self.assertIsNone(edits._delta(source, edited, fields))

    def test_mismatched_copies(self):
        """<summary>Cross-check both retained ELF copies against the actual package.</summary>"""
        folder = edits.REFERENCE / '00'
        disc = (folder / edits.PBP).read_bytes()
        image = edits.witness.embedded(disc)
        for copies in [(image[:-1], image), (image, image[:-1])]:
            with patch.object(Path, 'read_bytes', side_effect=[disc, *copies]):
                with self.assertRaisesRegex(ValueError, 'symbol-bearing ELF'):
                    edits.reference(folder, 'A', 3, None)

    def test_envelope_and_receipt(self):
        """<summary>Reject trailing PSAR data, stale native hashes and the wrong slot.</summary>"""
        folder = edits.REFERENCE / '00'
        disc = (folder / edits.PBP).read_bytes()
        image = edits.witness.embedded(disc)
        with patch.object(Path, 'read_bytes', return_value=disc + b'x'):
            with self.assertRaisesRegex(ValueError, 'SDK PBP layout'):
                edits.reference(folder, 'A', 3, None)
        with patch.object(Path, 'read_bytes', side_effect=[disc, image, image,
                          b'{"managed":false,"variant":"A","pbp_sha256":"stale"}']):
            with self.assertRaisesRegex(ValueError, 'receipt mismatch'):
                edits.reference(folder, 'A', 3, None)
        with self.assertRaisesRegex(ValueError, 'receipt mismatch'):
            edits.reference(folder, 'B', 5, None)

    def test_policy_binding(self):
        """<summary>Check PBP and ELF pins independently even before a policy is published.</summary>"""
        folder = edits.REFERENCE / '00'
        disc = (folder / edits.PBP).read_bytes()
        rom = edits.sha(edits.witness.embedded(disc))
        for package, image in [(edits.sha(disc), '0' * 64), ('0' * 64, rom)]:
            policy = dict(platform='psp', feature='codeRerun', contentSha256=package,
                          products={'A': {edits.ELF: image}})
            with self.assertRaisesRegex(ValueError, 'proof policy'):
                edits.reference(folder, 'A', 3, policy)


if __name__ == '__main__':
    unittest.main()
