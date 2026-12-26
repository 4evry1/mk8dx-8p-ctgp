"""Select the 4.0.1-compatible subset of a local CTGP Deluxe 1.1.1 release."""

import re

from .layout import asset_path


CUP_ICONS = (
    'Boo', 'Blooper', 'Penguin', 'Packun', 'CloudFlower', 'SuperCrown', 'GrandStar',
    'MultiMoon', 'SuperLeaf', 'Squid', 'Heart', 'ShineSprite', 'ExtraMushroom',
    'IceFlower', 'PranksterComet', 'Coin',
)
STREAM_PREFIX = 'Audio/Resource/Stream/'
LAKITU_MODEL = 'RaceCommon/JugemObj/JugemObj.bfres'
# The picker indexes specific texture animation frames in CTGP Deluxe 1.1.1.
LAKITU_SIZE = 7684736
LAKITU_SHA256 = '8d49e83ad6bd7f69a807903d66016bf468f779c02774fc74163b13aa21e0c6d7'
MENU_PREFIX = 'UI/cmn/menu/'
COURSE_FOLDER = re.compile(r'CT_[0-3][0-9A-F]')
COURSE_PREVIEW = re.compile(r'ym_CoursePict_CT_[0-3][0-9A-F]_00\^u\.bntx')
COURSE_MUSIC = re.compile(r'pBGM_CT_[0-3][0-9A-F]_[NF]\.bfstm')
RETAIL_STEMS = {
    0x02: 'Cnsw_33',           # Broken Pier uses Boo Lake.
    0x05: 'Cnsw_22',           # Mario Circuit 2 uses Mario Circuit 3.
    0x0A: 'Cnsw_12',           # 3DS Mario Circuit uses Toad Circuit.
    0x0D: 'GC_YOSHICIRCUIT',    # GCN Mario Circuit uses Yoshi Circuit.
    0x2B: 'SFC_RAINBOWROAD',    # RMX Rainbow Road 1 uses SNES Rainbow Road.
    0x2D: 'SFC_DONUTS_PLAIN3',  # Donut Plains 2 uses Donut Plains 3.
    0x3D: 'AGB_MARIO_CIRCUIT',  # GBA Luigi Circuit uses GBA Mario Circuit.
}
REQUIRED_COURSE_FILES = ('course_model.szs', 'course_muunt.byaml', 'course_kcl.szs')
RACE_ICON_PREFIX = 'UI/cmn/race/ym_CupIcon'
RACE_ICON_SUFFIX = '_130x130^h.bntx'
COURSE_STREAMS = {
    f'{STREAM_PREFIX}pBGM_CT_{course:02X}_{phase}.bfstm'
    for course in range(64) if course not in RETAIL_STEMS for phase in ('N', 'F')
}


def music_stems():
    return [RETAIL_STEMS.get(course, f'CT_{course:02X}') for course in range(64)]


def resource_paths(names):
    for name in names:
        parts = name.split('/')
        if len(parts) >= 3 and parts[0] == 'Course' and COURSE_FOLDER.fullmatch(parts[1]):
            # The stock course lighting prevents CT_20 from blowing out on 4.0.1.
            if parts[1] != 'CT_20' or parts[-1] not in {'course.bgenv', 'course_bglpbd.szs'}:
                yield name, name
        elif name == LAKITU_MODEL:
            yield name, name
        elif name.startswith(MENU_PREFIX) and COURSE_PREVIEW.fullmatch(name.removeprefix(MENU_PREFIX)):
            yield name, name
        elif name.startswith(RACE_ICON_PREFIX):
            yield name, name
            if name.endswith(RACE_ICON_SUFFIX):
                icon = name.removeprefix(RACE_ICON_PREFIX).removesuffix(RACE_ICON_SUFFIX)
                if icon not in CUP_ICONS:
                    raise ValueError(f'Unexpected CTGP cup icon {icon}')
                cup = CUP_ICONS.index(icon)
                yield name, f'{MENU_PREFIX}ym_CoursePict_CUP_{cup:02d}_00^u.bntx'
        elif name.startswith(STREAM_PREFIX) and COURSE_MUSIC.fullmatch(name.removeprefix(STREAM_PREFIX)):
            yield name, name


def select_assets(names):
    mapping = {}
    used_names = set()
    for source, target in resource_paths(names):
        target = asset_path(target).as_posix()
        folded = target.casefold()
        if folded in used_names:
            raise ValueError(f'Multiple CTGP inputs map to {target}')
        used_names.add(folded)
        mapping[target] = source
    required = {
        f'Course/CT_{course:02X}/{name}'
        for course in range(64) for name in REQUIRED_COURSE_FILES
    }
    required.update(f'{MENU_PREFIX}ym_CoursePict_CT_{course:02X}_00^u.bntx' for course in range(64))
    required.update(f'{MENU_PREFIX}ym_CoursePict_CUP_{cup:02d}_00^u.bntx' for cup in range(16))
    required.add(LAKITU_MODEL)
    missing = sorted((required | COURSE_STREAMS) - mapping.keys())
    streams = {path for path in mapping if path.startswith(STREAM_PREFIX)}
    if missing or streams != COURSE_STREAMS or len(mapping) != 1073:
        first = f' First missing file: {missing[0]}.' if missing else ''
        raise ValueError(f'Expected the CTGP Deluxe 1.1.1 asset layout.{first}')
    return mapping
