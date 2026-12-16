"""Exercise package, symbol and unity guards without launching Docker or an emulator."""
import argparse
from pathlib import Path
import struct
import sys
import unittest

import psp_native as native


PRODUCTS = native.OUTPUT/'native/00'


class NativeTests(unittest.TestCase):
    """Confirm the cold build products and reject tampering in memory."""

    def test_platform(self):
        """Require the same SDK libraries, runtime manifests and platform as the player."""
        rules = native.platform_rules(native.ROOT)
        self.assertIn('src/platform/psp/PspBootHost.cpp', rules)
        self.assertIn('runtime/runtime_scene_catalog_manifest.cpp', rules)
        self.assertIn('runtime/runtime_startup_manifest.cpp', rules)
        self.assertIn('-lpspgu', rules)

    def test_bad_header(self):
        """Reject missing sections before the unpacker can write to the output path."""
        for damaged in (b'', b'\0PBP', b'\0PBP'+bytes(36)):
            with self.assertRaises(ValueError):
                native.unpack(damaged, None, False)

    def test_products(self):
        """Check full PBP, ELF and DATA.PSP equality including the imported PSP metadata."""
        folder = PRODUCTS
        package = (folder/native.PBP).read_bytes()
        elf = (folder/native.ELF).read_bytes()
        self.assertEqual(elf, (folder/native.DATA).read_bytes())
        offset, end = struct.unpack_from('<II', package,32)
        self.assertEqual(len(package), end)
        self.assertEqual(elf, package[offset:end])
        self.assertIn(b'.rodata.sceNid\0', elf)
        for index in (0, 8, 32, 39, offset, offset+18, offset+46):
            damaged = bytearray(package)
            damaged[index] ^= 1
            with self.assertRaises(ValueError):
                native.unpack(damaged, None, False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?', default=PRODUCTS)
    PRODUCTS = parser.parse_args().folder
    unittest.main(argv=sys.argv[:1])
