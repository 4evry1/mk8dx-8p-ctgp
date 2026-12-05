"""Generate the picker layout patch from the stock 4.0.1 Grand Prix BFLYT."""

import argparse
from collections import defaultdict
from pathlib import Path
from struct import pack, pack_into, unpack_from


PANE_NAME = slice(12, 36)
PANE_FLAGS = 8
PANE_X = 44
PANE_Y = 48
PANE_SCALE_X = 68
PANE_SCALE_Y = 72
PANE_WIDTH = 76
PANE_HEIGHT = 80
PANE_SECTION_SIZE = 84
PANE_SECTIONS = {b'pan1', b'pic1', b'prt1', b'bnd1', b'txt1', b'wnd1'}
STOCK_LAYOUT_SHA256 = '62e57a0c96f5b534b55462bac2c7dfbdf82858bbc4cc02156e382ff78b5fa2ba'


def fixed_name(name, size):
    encoded = name.encode('ascii')
    if len(encoded) >= size:
        raise ValueError(f'Pane or resource name is too long: {name}')
    return encoded.ljust(size, b'\0')


def sections(layout):
    magic, byte_order, header_size, _, size, count = unpack_from('<4sHHIIH', layout)
    if magic != b'FLYT' or byte_order != 0xfeff or size != len(layout):
        raise ValueError('Expected a little-endian BFLYT')
    offset = header_size
    for _ in range(count):
        _, length = unpack_from('<4sI', layout, offset)
        if length < 8 or offset + length > len(layout):
            raise ValueError('Invalid BFLYT section length')
        yield layout[offset:offset + length]
        offset += length
    if offset != size:
        raise ValueError('Unexpected data after the BFLYT sections')


def rename(pane, name):
    copy = bytearray(pane)
    copy[PANE_NAME] = fixed_name(name, PANE_NAME.stop - PANE_NAME.start)
    return copy


def floating(pane, field, value):
    pack_into('<f', pane, field, value)


def group(template, name, y):
    pane = rename(template, name)
    pane[PANE_FLAGS] &= ~1
    floating(pane, PANE_Y, y)
    return pane


def button(template, name, label, side=0):
    pane = rename(template[:PANE_SECTION_SIZE], name)
    if side:
        floating(pane, PANE_X, side * 7)
        floating(pane, PANE_Y, 10)
        floating(pane, PANE_SCALE_X, 0.8)
        floating(pane, PANE_SCALE_Y, 0.4)
    pane += pack('<Iff', 0, 1, 1) + fixed_name(f'cm_L_NXBtnIcon{label}_00', 20)
    pack_into('<I', pane, 4, len(pane))
    return pane


def append_navigation_materials(section):
    count, = unpack_from('<H', section, 8)
    offsets = unpack_from(f'<{count}I', section, 12) + (len(section),)
    materials = [section[a:b] for a, b in zip(offsets, offsets[1:])]

    def material(template, name, transform, arrow=False):
        body = bytearray(template)
        body[:28] = fixed_name(name, 28)
        # CTGP's materials have two texture transforms. Its tab rotates the
        # shared ChargerUnderBtn texture, and the arrow samples the lower half.
        pack_into('<I', body, 28, 0x19)
        if arrow:
            body[47] = 6
        body[48:68] = pack('<5f', *transform)
        body[68:68] = pack('<5f', 0, 0, 0, 1, 1)
        return body

    for label, angle in (('L', 90), ('R', -90)):
        base, = [item for item in materials if item[:28].split(b'\0', 1)[0] == f'P_UndrBase_{label}_00'.encode()]
        materials.append(material(base, f'CTGP_Tab_{label}', (0, 0, angle, 1, 1)))
    # Bind the original CTGP arrow texture at runtime. The stock L icon is
    # simply a valid texture slot for the layout builder to initialize.
    placeholder, = [item for item in materials
                    if item[:28].split(b'\0', 1)[0] == b'P_BtnIcon_00' and unpack_from('<H', item, 44)[0] == 1]
    materials.append(material(placeholder, 'CTGP_Arrow', (0, 0.5, 0, 1, 2), arrow=True))

    starts = []
    length = 12 + 4 * len(materials)
    for item in materials:
        starts.append(length)
        length += len(item)
    header = pack('<4sIHH', b'mat1', length, len(materials), 0)
    return header + pack(f'<{len(starts)}I', *starts) + b''.join(materials), count


def original_side_tab(template, label, side, material):
    pane = rename(template, f'P_CTGP_Tab_{label}_00')
    floating(pane, PANE_X, side * 615)
    floating(pane, PANE_Y, -185)
    floating(pane, PANE_SCALE_Y, 1.8)
    floating(pane, PANE_WIDTH, 62)
    floating(pane, PANE_HEIGHT, 62)
    pack_into('<H', pane, 100, material)
    return pane


def original_arrow(template, label, side, material):
    pane = rename(template, f'P_CTGP_Arrow_{label}_00')
    floating(pane, PANE_X, side * 6)
    floating(pane, PANE_Y, -12)
    floating(pane, PANE_SCALE_X, 0.7)
    floating(pane, PANE_SCALE_Y, 0.3)
    floating(pane, PANE_WIDTH, -side * 44)
    floating(pane, PANE_HEIGHT, 44)
    top, bottom = bytes((255, 190, 0, 255)), bytes((255, 140, 0, 255))
    pane[84:100] = 2 * top + 2 * bottom
    pack_into('<H', pane, 100, material)
    return pane


def add_hints(layout):
    parts = list(sections(layout))
    panes = {
        part[PANE_NAME].split(b'\0', 1)[0].decode('ascii'): part
        for part in parts if part[:4] in PANE_SECTIONS
    }
    change = panes['N_ChangeIcon_00']
    left = panes['P_UndrBase_L_00']
    right = panes['P_UndrBase_R_00']
    mat = next(part for part in parts if part.startswith(b'mat1'))
    materials, material_start = append_navigation_materials(mat)
    parts[parts.index(mat)] = materials

    start, end = pack('<4sI', b'pas1', 8), pack('<4sI', b'pae1', 8)
    sides = [group(change, 'N_CTGP_Arrows_00', 332), start]
    switch = [group(change, 'N_CTGP_X_00', 332), start]
    for index, (label, sign, tab) in enumerate((('L', -1, left), ('R', 1, right))):
        sides.extend((
            original_side_tab(tab, label, sign, material_start + index), start,
            button(panes[f'L_{label}Btn_00'], f'L_CTGP_{label}_00', label, sign),
            original_arrow(tab, label, sign, material_start + 2), end,
        ))
        switch.extend((
            rename(tab, f'P_CTGP_X_{label}_00'), start,
            button(panes['L_LBtn_00'], f'L_CTGP_X_{label}_00', 'X'), end,
        ))
    sides.append(end)
    switch.append(end)

    # Keep the tabs in the animated board, after all cup panes so the
    # clipped neighboring cups cannot cover their edges or button glyphs.
    first = parts.index(panes['N_Board_00'])
    if parts[first + 1] != start:
        raise ValueError('The stock cup board is missing its child tree')
    depth = 1
    close = first + 2
    while depth:
        depth += (parts[close] == start) - (parts[close] == end)
        close += 1
    parts[close - 1:close - 1] = [*sides, *switch]
    header = bytearray(layout[:unpack_from('<H', layout, 6)[0]])
    pack_into('<IH', header, 12, len(header) + sum(map(len, parts)), len(parts))
    return bytes(header) + b''.join(parts)


def encode(source, target):
    """Encode byte copies from the stock layout and short runs of new bytes."""
    min_match = 8
    locations = defaultdict(list)
    for i in range(len(source) - min_match + 1):
        locations[source[i:i + min_match]].append(i)
    instructions = bytearray()
    literal = bytearray()
    pos = 0
    while pos < len(target):
        best_start, best_length = 0, 0
        prefix = target[pos:pos + min_match]
        for start in locations.get(prefix, ()):
            length = min_match
            while (start + length < len(source) and pos + length < len(target)
                   and source[start + length] == target[pos + length]):
                length += 1
            if length > best_length:
                best_start, best_length = start, length
            if pos + best_length == len(target):
                break
        if not best_length:
            literal.append(target[pos])
            pos += 1
            continue
        if literal:
            instructions += pack('<HH', len(literal), 0xffff) + literal
            literal.clear()
        instructions += pack('<HH', best_length, best_start)
        pos += best_length
    if literal:
        instructions += pack('<HH', len(literal), 0xffff) + literal
    return bytes(instructions)


def fnv1a(data):
    value = 0xcbf29ce484222325
    for byte in data:
        value = ((value ^ byte) * 0x100000001b3) & 0xffffffffffffffff
    return value


def main():
    from hashlib import sha256

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stock', type=Path)
    parser.add_argument('header', type=Path)
    parser.add_argument('--verify-layout', type=Path)
    args = parser.parse_args()
    stock = args.stock.read_bytes()
    if sha256(stock).hexdigest() != STOCK_LAYOUT_SHA256:
        parser.error('expected the stock 4.0.1 mn_GrprCupSlct_00 BFLYT')
    layout = add_hints(stock)
    patch = encode(stock, layout)
    fields = [
        '// Generated by generate_navigation_layout.py from the stock 4.0.1 layout.',
        f'#define NAV_STOCK_SIZE {len(stock)}',
        f'#define NAV_STOCK_HASH 0x{fnv1a(stock):016x}UL',
        f'#define NAV_PATCHED_SIZE {len(layout)}',
        'static const unsigned char NAV_EDITS[] = {',
    ]
    fields.extend('    ' + ', '.join(f'0x{x:02x}' for x in patch[i:i + 12]) + ','
                  for i in range(0, len(patch), 12))
    args.header.write_text('\n'.join([*fields, '};', '']), encoding='ascii')
    if args.verify_layout:
        args.verify_layout.write_bytes(layout)


if __name__ == '__main__':
    main()
