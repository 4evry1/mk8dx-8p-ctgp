"""Read the original CTGP navigation arrow from the user's archive."""

from hashlib import sha256
from io import BytesIO
from struct import unpack_from


CTGP_COMMON = 'UI/cmn/common.sarc'
ARROW_PATH = 'UI/cmn/menu/ym_CoursePict_CTGPArrow_00^u.bntx'
BACK_ARROW_BNTX_SHA256 = '7e603955a661c3e760335cab2a713823c01c117be631a22c4711c280e0c85ace'
MAX_COMMON_SIZE = 8 * 1024**2
MAX_BACK_BUTTON_SIZE = 1024**2


def sarc_entries(data):
    if len(data) < 40 or data[:8] != b'SARC\x14\x00\xff\xfe':
        raise ValueError('Expected a little-endian CTGP SARC')
    size, payload = unpack_from('<II', data, 8)
    if size != len(data) or data[20:26] != b'SFAT\x0c\x00':
        raise ValueError('Invalid CTGP SARC header')
    count, = unpack_from('<H', data, 26)
    name_header = 32 + 16 * count
    names = name_header + 8
    if not 0 < count <= 1024 or not names <= payload <= size or data[name_header:name_header + 4] != b'SFNT':
        raise ValueError('Invalid CTGP SARC tables')
    view = memoryview(data)
    for offset in range(32, name_header, 16):
        _, attributes, start, end = unpack_from('<4I', data, offset)
        if not start <= end <= size - payload:
            raise ValueError('CTGP SARC entry lies outside the payload')
        name = None
        if attributes >> 24:
            first = names + 4 * (attributes & 0xffffff)
            last = data.find(b'\0', first, min(payload, first + 256))
            if last < 0:
                raise ValueError('Invalid CTGP SARC entry name')
            name = data[first:last]
        yield name, view[payload + start:payload + end]


def only_entry(entries, description):
    found = None
    for entry in entries:
        if found is not None:
            raise ValueError(f'CTGP archive has more than one {description}')
        found = entry
    if found is None:
        raise ValueError(f'CTGP archive is missing the {description}')
    return found


def unpack_back_button(data):
    if len(data) < 16 or data[:4] != b'Yaz0':
        raise ValueError('Expected the original Yaz0 CTGP back button')
    size, = unpack_from('>I', data, 4)
    if not 0 < size <= MAX_BACK_BUTTON_SIZE:
        raise ValueError('CTGP back button is too large')
    output = bytearray()
    offset = 16
    try:
        while len(output) < size:
            flags = data[offset]
            offset += 1
            for bit in range(7, -1, -1):
                if len(output) == size:
                    return bytes(output)
                if flags & (1 << bit):
                    output.append(data[offset])
                    offset += 1
                    continue
                first, second = data[offset], data[offset + 1]
                offset += 2
                distance = ((first & 15) << 8 | second) + 1
                length = (first >> 4) + 2
                if length == 2:
                    length = data[offset] + 18
                    offset += 1
                if distance > len(output) or length > size - len(output):
                    raise ValueError('Invalid CTGP back button compression')
                for _ in range(length):
                    output.append(output[-distance])
    except IndexError as error:
        raise ValueError('Truncated CTGP back button') from error
    return bytes(output)


def extract_arrow(common):
    back_button = only_entry(
        (entry for name, entry in sarc_entries(common) if name == b'cm_L_BackBtn_00.szs'),
        'original back button',
    )
    texture = only_entry(
        (entry for _, entry in sarc_entries(unpack_back_button(back_button)) if entry[:4] == b'BNTX'),
        'back arrow texture bank',
    )
    # This CTGP texture bank's first entry is the arrow, with the same pixels
    # as the arrow in its cup layout. The game's preview loader reads entry 0.
    if sha256(texture).hexdigest() != BACK_ARROW_BNTX_SHA256:
        raise ValueError('Expected the original CTGP back arrow texture')
    return bytes(texture)


def install_arrow(archive, romfs):
    if CTGP_COMMON not in archive.files or archive.size(CTGP_COMMON) > MAX_COMMON_SIZE:
        raise ValueError('Expected CTGP Deluxe 1.1.1 with its original UI archive')
    source = BytesIO()
    archive.copy(CTGP_COMMON, source)
    destination = romfs / ARROW_PATH
    with destination.open('xb') as output:
        output.write(extract_arrow(source.getvalue()))
