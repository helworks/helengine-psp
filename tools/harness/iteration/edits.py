"""Restrict PSP previews to the linked Demo Disc A/B gain change."""
from functools import lru_cache
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parents[3] / 'builds/helengine-psp/psp/harness/iteration/native'
POLICY = HERE.parent / 'proof/policy-v1.json'
sys.path.insert(0, str(HERE.parent / 'runtime'))
from pspsession import require, sha
import witness

PBP = 'EBOOT.PBP'
ELF = 'helengine_psp.elf'
SHIFT = 52


def locate(image, address, size):
    """<summary>Translate a verified symbol through its unique file-backed PT_LOAD.</summary>"""
    start, = struct.unpack_from('<I', image, 28)
    count, = struct.unpack_from('<H', image, 44)
    offsets = []
    for segment in struct.iter_unpack('<8I', image[start:start + count * 32]):
        kind, offset, base, _, length, _, _, _ = segment
        if kind == 1 and base <= address < address + size <= base + length:
            offsets.append(offset + address - base)
    require(len(offsets) == 1 and offsets[0] + size <= len(image), 'ambiguous PSP load mapping')
    return offsets[0]


def reference(folder, variant, expected, policy):
    """<summary>Bind each complete package, symbol image and native receipt to one gain.</summary>"""
    disc = (folder / PBP).read_bytes()
    image = witness.embedded(disc)
    offset, end = struct.unpack_from('<II', disc, 32)
    require(struct.unpack_from('<II', disc, 4) == (0x10000, 40) and disc[40:44] == b'\0PSF'
            and end == len(disc), 'unexpected SDK PBP layout')
    require(image == (folder / ELF).read_bytes() == (folder / 'DATA.PSP').read_bytes(),
            'DATA.PSP and symbol-bearing ELF differ')
    digest, rom = sha(disc), sha(image)
    receipt = json.loads((folder / 'receipt.json').read_bytes())
    require(receipt['managed'] is False and receipt['variant'] == variant
            and receipt['pbp_sha256'] == digest and receipt['products'] == {
                PBP: digest, ELF: rom, 'DATA.PSP': rom}, 'native receipt mismatch')
    if policy is not None:
        key = 'contentSha256' if variant == 'A' else 'contentBSha256'
        require(policy['platform'] == 'psp' and policy['feature'] == 'codeRerun'
                and policy[key] == digest and policy['products'][variant][ELF] == rom,
                'PSP proof policy mismatch')

    # Use a single immutable image for layout checks and all symbol extractions.
    witness.verify_layout(image)
    code = witness._extract(image, witness.PRESENT)
    update = witness._extract(image, witness.SCENE)
    variable, word = witness._extract(image, witness.GAIN, 1)
    require(witness.gain(code[1]) == expected and word == struct.pack('<I', expected),
            'unexpected PSP gain')
    shift = code[0] + SHIFT
    fields = sorted((offset + locate(image, address, 4), address, 4) for address in (shift, variable))
    return dict(disc=disc, rom=rom, fields=fields, code=code, update=update,
                gain=expected, variable=variable)


def _delta(source, target, parts):
    """<summary>Compare every PBP byte and return only differing aligned guest words.</summary>"""
    if len(source) != len(target):
        return None
    cursor = 0
    edits = []
    for offset, address, size in parts:
        end = offset + size
        require(cursor <= offset < end <= len(source) and size == 4 and address % 4 == 0,
                'invalid PSP edit range')
        if source[cursor:offset] != target[cursor:offset]:
            return None
        old, new = source[offset:end], target[offset:end]
        if old != new:
            edits.append((address, old, new))
        cursor = end
    return edits if source[cursor:] == target[cursor:] else None


@lru_cache(maxsize=1)
def references():
    """<summary>Admit only the two gain words demonstrated by the native A/B pair.</summary>"""
    policy = json.loads(POLICY.read_bytes()) if POLICY.exists() else None
    a = reference(REFERENCE / '00', 'A', 3, policy)
    b = reference(REFERENCE / '01', 'B', 5, policy)
    require(a['fields'] == b['fields'] and a['update'] == b['update']
            and a['code'][0] == b['code'][0] and a['variable'] == b['variable'],
            'changed PSP executable layout')
    delta = _delta(a['disc'], b['disc'], a['fields'])
    expected = [
        (a['code'][0] + SHIFT, struct.pack('<I', 0x21040), struct.pack('<I', 0x21080)),
        (a['variable'], struct.pack('<I', 3), struct.pack('<I', 5)),
    ]
    require(delta is not None and sorted(delta) == sorted(expected), 'unexpected A to B package difference')
    return {sha(item['disc']): item for item in (a, b)}


def changes(source, target, parts):
    """<summary>Accept only a verified pair or a repeat, never a hybrid or custom range.</summary>"""
    pair = references()
    for disc in (source, target):
        item = pair.get(sha(disc))
        if item is None or disc != item['disc'] or parts != item['fields']:
            return None
    return _delta(source, target, parts)
