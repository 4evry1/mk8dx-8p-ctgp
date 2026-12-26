"""Build the version-specific CTGP picker and frame command-buffer patches."""

import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

from .assets import CUP_ICONS, music_stems
from .layout import BUILD_ID


PICKER = Path(__file__).resolve().parents[1] / 'picker'
MAIN_DELTA = 0x1A4E000
HOOK_TABLE = 0x40
NSO_HEADER_SIZE = 0x100
BUFFER_SETUP = 0x7E3670
LARGER_BUFFER_WORDS = (0xB20C03E8, 0xF2A00A08)

# Main-side patches for the supported 4.0.1 program image
#   kind 'bl'/'b' -> branch to hook slot <argument>; kind 'raw' -> literal words.
MAIN_PATCHES = [
    (0x10FAEC, 'b', 'shim_lap_board'),  # JugemObjLap_ftp frame for CTGP two- and five-lap races
    (0x494E44, 'b', 'shim_isdlc'),  # Page_CourseBase::isDLC entry: custom cups are unlocked
    (0x494C24, 'bl', 'shim_setcup_grid'),  # updateCupUI: 12-button loop asks the module which cup to show
    (0x494FFC, 'bl', 'shim_title'),  # changeCup_: cup title text
    (0x495330, 'bl', 'shim_setcourse'),  # changeCup_: course button 1
    (0x4953C4, 'bl', 'shim_setcourse'),  # changeCup_: course button 2
    (0x49545C, 'bl', 'shim_setcourse'),  # changeCup_: course button 3
    (0x4954EC, 'bl', 'shim_setcourse'),  # changeCup_: course button 4
    (0x43C470, 'bl', 'shim_gettex'),  # CourseButton::setCourse: preview texture lookup
    (0x43C354, 'bl', 'shim_origin'),  # CourseButton::setCourse: use the native origin tab for CTGP
    (0x418EBC, 'bl', 'shim_load_tail'),  # UICourseTex::load: also preload the 64 CTGP preview pictures
    (0x405FA4, 'raw', [0x52802003]),  # UI texture heap: capacity 150 -> 256 textures (80 CTGP previews and icons)
    (0x8ADB88, 'b', 'shim_getmsg'),  # message lookup entry: CTGP cup and course names during a CTGP series
    (0x495540, 'bl', 'shim_trophy'),  # changeCup_: no trophy lookup for CTGP cups
    (0x41FE64, 'b', 'shim_setnext_entry'),  # ui::SetNextCourse entry: decide whether the next race is a CTGP course
    (0x4FC960, 'bl', 'build_vs_ordered'),  # local VS In Order, after the starting course is picked
    (0x4FCB10, 'bl', 'build_vs_random'),  # local VS Random only, leave battle and other builders alone
    (0x53A0CC, 'bl', 'shim_advance_vs_race'),  # commit the new race index, never on lookahead
    (0x53A4B0, 'bl', 'shim_advance_vs_race'),
    (0x496700, 'bl', 'shim_input'),  # onUpdateRun_: L/R slide the cup grid
    (0xB53D30, 'b', 'shim_open'),  # PLT stub of nn::fs::OpenFile: course file redirect
    (0x5908A8, 'b', 'shim_navigation_layout'),  # native BFLYT builder: add picker navigation cues
]


def slots():
    names = []
    for line in (PICKER / 'slots.inc').read_text().splitlines():
        line = line.strip()
        if line.startswith('SLOT('):
            names.append(line[5:line.index(')')])
    return names


def utf16_array(text):
    data = text.encode('utf-16-le')
    units = struct.unpack(f'<{len(data) // 2}H', data)
    return '{' + ','.join(str(unit) for unit in (*units, 0)) + '}'


def write_names(out):
    """names.inc: UTF-16 cup and course names from the CTGP cup list."""
    cups = json.loads((PICKER / 'cups.json').read_text(encoding='utf-8'))
    assert len(cups) == 16 and all(len(c[1]) == 4 for c in cups)
    lines = ['// Generated from picker/cups.json by ctgp_install.patches.']
    for i, (cup, courses) in enumerate(cups):
        lines.append(f'static const u16 CUP_NAME_{i}[] = {utf16_array(cup)};')
        for j, course in enumerate(courses):
            lines.append(f'static const u16 COURSE_NAME_{i * 4 + j}[] = {utf16_array(course)};')
    lines.append('static const char *const PICT_NAMES[64] = {' + ','.join(f'"CT_{i:02X}_00"' for i in range(64)) + '};')
    lines.append('static const char *const CUP_ICON_NAMES[16] = {' + ','.join(f'"{n}"' for n in CUP_ICONS) + '};')
    lines.append('static const char *const CUP_PICT_NAMES[16] = {' + ','.join(f'"CUP_{i:02d}_00"' for i in range(16)) + '};')
    lines.append('static const u16 *const CUP_NAMES[16] = {' + ','.join(f'CUP_NAME_{i}' for i in range(16)) + '};')
    lines.append('static const u16 *const COURSE_NAMES[64] = {' + ','.join(f'COURSE_NAME_{i}' for i in range(64)) + '};')
    known_origins = {'GP', 'GP2', 'GPDX', 'DKR', 'RMX', 'SNES', 'N64', 'GBA', 'GCN', 'DS', 'Wii', '3DS', 'Tour'}
    names = [name for _, courses in cups for name in courses]
    for i, name in enumerate(names):
        origin, _, title = name.partition(' ')
        if origin not in known_origins:
            title, origin = name, ''
        lines.append(f'static const u16 CARD_ORIGIN_{i}[] = {utf16_array(origin)};')
        # CTGP's original picker uses the Nintendo text-size tag at 90 percent.
        fit = '\x0e\x00\x02\x02Z' + title + '\x0e\x00\x02\x02d'
        lines.append(f'static const u16 CARD_TITLE_{i}[] = {utf16_array(fit)};')
    lines.append('static const u16 *const CARD_ORIGINS[64] = {' + ','.join(f'CARD_ORIGIN_{i}' for i in range(64)) + '};')
    lines.append('static const u16 *const CARD_TITLES[64] = {' + ','.join(f'CARD_TITLE_{i}' for i in range(64)) + '};')
    lines.append('static const char *const MUSIC_STEMS[64] = {' + ','.join(f'"{stem}"' for stem in music_stems()) + '};')
    (out / 'names.inc').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def compile_module(out, zig):
    elf = out / 'mod.elf'
    objects = []
    write_names(out)
    for source in ('crt0.S', 'shims.S', 'shims_gettex.S', 'mod.c'):
        obj = out / (source + '.o')
        subprocess.run(zig + ['cc', '-target', 'aarch64-freestanding', '-O2', '-fPIC', '-ffreestanding',
                              '-fno-stack-protector', '-fvisibility=hidden', '-mno-outline-atomics',
                              '-fno-unwind-tables', '-fno-asynchronous-unwind-tables', '-g0',
                              '-Wall', '-I', str(out), '-I', str(PICKER), '-c', str(PICKER / source), '-o', str(obj)], check=True)
        objects.append(str(obj))
    # zig cc refuses -shared for freestanding targets; its bundled lld does not.
    subprocess.run(zig + ['ld.lld', '-shared', '-Bsymbolic', '-T', str(PICKER / 'link.ld'), '--hash-style=sysv',
                          '-z', 'norelro', '--build-id=none', '-o', str(elf)] + objects, check=True)
    return elf


def elf_to_nso(elf_path, nso_path):
    elf = elf_path.read_bytes()
    assert elf[:4] == b'\x7fELF' and elf[4] == 2
    phoff, = struct.unpack_from('<Q', elf, 0x20)
    phentsize, phnum = struct.unpack_from('<HH', elf, 0x36)
    loads = []
    for i in range(phnum):
        p_type, p_flags, p_offset, p_vaddr, _, p_filesz, p_memsz, _ = struct.unpack_from('<IIQQQQQQ', elf, phoff + i * phentsize)
        if p_type == 1:
            loads.append((p_vaddr, elf[p_offset:p_offset + p_filesz], p_memsz))
    assert len(loads) == 3, f'expected text/rodata/data, got {len(loads)} PT_LOAD'
    assert loads[0][0] == 0
    # Module word at +4 must point at MOD0.
    mod0 = struct.unpack_from('<I', loads[0][1], 4)[0]
    assert loads[0][1][mod0:mod0 + 4] == b'MOD0'
    header = bytearray(0x100)
    struct.pack_into('<4sIII', header, 0, b'NSO0', 0, 0, 0)
    offset = 0x100
    body = b''
    for index, (vaddr, data, memsz) in enumerate(loads):
        extra = 0
        if index == 2:
            extra = (memsz - len(data) + 0xFFF) & ~0xFFF
        struct.pack_into('<IIII', header, 0x10 + 0x10 * index, offset, vaddr, len(data), extra)
        struct.pack_into('<I', header, 0x60 + 4 * index, len(data))
        header[0xA0 + 0x20 * index:0xC0 + 0x20 * index] = hashlib.sha256(data).digest()
        body += data
        offset += len(data)
    build_id = hashlib.sha256(body).digest()
    header[0x40:0x60] = build_id
    nso_path.write_bytes(bytes(header) + body)


def branch(kind, src, dst):
    delta = dst - src
    assert delta % 4 == 0 and -(1 << 27) <= delta < (1 << 27)
    return (0x94000000 if kind == 'bl' else 0x14000000) | ((delta >> 2) & 0x3FFFFFF)


def write_ips(output, records):
    payload = b''.join(
        struct.pack('>IH', address + NSO_HEADER_SIZE, len(data)) + data
        for address, data in records
    )
    output.write_bytes(b'IPS32' + payload + b'EEOF')


def build_patches(work, exefs, picker_dir, graphics_dir, zig_path):
    zig = [str(zig_path)] if zig_path is not None else [sys.executable, '-m', 'ziglang']
    work.mkdir(parents=True)
    picker_dir.mkdir(parents=True)
    graphics_dir.mkdir(parents=True)
    elf_to_nso(compile_module(work, zig), exefs / 'subsdk1')
    records = []
    positions = {name: index for index, name in enumerate(slots())}
    for address, kind, argument in MAIN_PATCHES:
        if kind == 'raw':
            value, = argument
        else:
            value = branch(kind, address, MAIN_DELTA + HOOK_TABLE + 4 * positions[argument])
        records.append((address, struct.pack('<I', value)))
    write_ips(picker_dir / (BUILD_ID + '.ips'), records)
    write_ips(graphics_dir / (BUILD_ID + '.ips'), [(BUFFER_SETUP, struct.pack('<II', *LARGER_BUFFER_WORDS))])
