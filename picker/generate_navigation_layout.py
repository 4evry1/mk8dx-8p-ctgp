"""Generate the picker layout patch from the stock 4.0.1 Grand Prix BFLYT."""

import argparse
from collections import defaultdict
from pathlib import Path
from struct import pack, pack_into, unpack_from


PANE_NAME = slice(12, 36)
PANE_FLAGS = 8
PANE_X = 44
PANE_Y = 48
PANE_ROTATION_Z = 64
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


def button_x(template, name):
    pane = rename(template[:PANE_SECTION_SIZE], name)
    pane += pack('<Iff', 0, 1, 1) + fixed_name('cm_L_NXBtnIconX_00', 20)
    pack_into('<I', pane, 4, len(pane))
    return pane


def arrow_stroke(template, name, left, x, y, angle, width, material):
    pane = rename(template[:PANE_SECTION_SIZE], name)
    pane[9] = 0
    floating(pane, PANE_X, (-614 if left else 614) + x)
    floating(pane, PANE_Y, -22 + y)
    floating(pane, PANE_ROTATION_Z, angle)
    floating(pane, PANE_SCALE_X, 1)
    floating(pane, PANE_SCALE_Y, 1)
    floating(pane, PANE_WIDTH, width)
    floating(pane, PANE_HEIGHT, 7)
    top, bottom = bytes((255, 195, 0, 255)), bytes((255, 153, 0, 255))
    pane += 2 * top + 2 * bottom + pack('<HBB', material, 0, 0)
    pack_into('<I', pane, 4, len(pane))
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
    count, = unpack_from('<H', mat, 8)
    offsets = unpack_from(f'<{count}I', mat, 12)
    solid, = [
        i for i, offset in enumerate(offsets)
        if mat[offset:offset + 16].split(b'\0', 1)[0] == b'T_CourseName_00'
    ]
    if unpack_from('<I', mat, offsets[solid] + 28)[0]:
        raise ValueError('The solid-color material has additional stages')

    start, end = pack('<4sI', b'pas1', 8), pack('<4sI', b'pae1', 8)
    arrows = [group(change, 'N_CTGP_Arrows_00', 0), start]
    for side, sign in (('L', -1), ('R', 1)):
        for index, (x, y, angle, width) in enumerate((
            (0, 0, 0, 24), (7 * sign, 4, -42 * sign, 13), (7 * sign, -4, 42 * sign, 13),
        )):
            arrows.append(arrow_stroke(
                left, f'P_CTGP_{side}Arrow_{index:02}', sign < 0, x, y, angle, width, solid,
            ))
    arrows.append(end)
    switch = [group(change, 'N_CTGP_X_00', 332), start]
    for side, tab in (('L', left), ('R', right)):
        switch.extend((
            rename(tab, f'P_CTGP_X_{side}_00'), start,
            button_x(panes['L_LBtn_00'], f'L_CTGP_X_{side}_00'), end,
        ))
    switch.append(end)

    first = parts.index(change)
    if parts[first + 1] != start:
        raise ValueError('The stock L/R group is missing its child tree')
    depth = 1
    close = first + 2
    while depth:
        depth += (parts[close] == start) - (parts[close] == end)
        close += 1
    parts[close - 1:close] = [*arrows, end, *switch]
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
