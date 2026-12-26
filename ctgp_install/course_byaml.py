"""Narrow little-endian BYAML adapter for hash-verified steering data only."""

from hashlib import sha256
import struct

from .steering import repair_links, steering_width_sources


_ORIGINALS = {
    0x07: 'c7a7992ffb9d1eef8954d3938c616d1b6e20b25d5024885d9afa2d7748883f98',
    0x0A: 'f8ffd6b19e319c3e23b671ccad0ae16feb9e8ef029092719fa2497fcca1c247a',
    0x1A: '5da1192cb21a692c3601d86c71ab643458c1150676293e798c4c4f131b1e6417',
    0x1D: '4a1a39a79092724b9f27d71637c0953c3775a509314357df9032553ea77c476a',
    0x1E: 'a2b598735fdcffa2d169bec5e0ca70f4c1dccd4ebecf6cd023e80b2befd7f1f6',
    0x34: 'c3c46ced457a91eaaea517b33b3575ebcedae587c795d62a4bae3fe6e3e30e71',
    0x36: '78e265e9a62d20b8be5d5df248e6b86daea711a2a1c4dc817c28cbbf21435f66',
    0x3E: '88c580d98185ce7216f38ab776ac37e326632c5865d5346878e2d1e954020614',
}
STEERING_FILES = {f'Course/CT_{i:02X}/course_muunt.byaml': i for i in _ORIGINALS}
_DIRECTIONS = ('NextPt', 'PrevPt')
_ARRAY, _DICT, _INT = 0xC0, 0xC1, 0xD1


class _Course:
    """Only opened after a match against the original 1.1.1 file digest."""

    def __init__(self, data):
        self.data = bytearray(data)
        table = self.word(4)
        self.keys = {}
        for index in range(self.word(table) >> 8):
            start = table + self.word(table + 4 + 4 * index)
            end = data.index(b'\0', start)
            self.keys[data[start:end].decode()] = index
        self.root = self.word(16)

    def word(self, offset):
        return struct.unpack_from('<I', self.data, offset)[0]

    def field(self, node, key):
        for offset in range(node + 4, node + 4 + 8 * (self.word(node) >> 8), 8):
            if self.word(offset) & 0xFFFFFF == self.keys[key]:
                return offset + 4
        raise ValueError(f'Missing steering field {key}')

    def array(self, node, key):
        base = self.word(self.field(node, key))
        count = self.word(base) >> 8
        values = base + 4 + ((count + 3) & ~3)
        return list(struct.unpack_from(f'<{count}I', self.data, values))

    def replace_array(self, node, key, values):
        # Arrays and link dictionaries can be shared with other path types.
        # Append new nodes and redirect only the steering parent's field.
        offset = len(self.data)
        struct.pack_into('<I', self.data, self.field(node, key), offset)
        self.data.extend(struct.pack('<I', _ARRAY | len(values) << 8))
        self.data.extend(bytes([_DICT]) * len(values))
        self.data.extend(bytes(-len(values) % 4))
        self.data.extend(struct.pack(f'<{len(values)}I', *values))

    def copy_scale(self, target, source):
        scale = self.word(self.field(source, 'Scale'))
        struct.pack_into('<I', self.data, self.field(target, 'Scale'), scale)

    def read_link(self, node):
        return self.word(self.field(node, 'PathId')), self.word(self.field(node, 'PtId'))

    def append_link(self, link):
        offset = len(self.data)
        self.data.extend(struct.pack('<I', _DICT | 2 << 8))
        for key, value in zip(('PathId', 'PtId'), link):
            self.data.extend(struct.pack('<II', self.keys[key] | _INT << 24, value))
        return offset


def repair_course(course, data):
    if sha256(data).hexdigest() != _ORIGINALS[course]:
        raise ValueError(f'Expected original CTGP Deluxe 1.1.1 CT_{course:02X} course data')
    doc = _Course(data)
    paths = doc.array(doc.root, 'SteerAssistPath')
    lanes = [doc.array(path, 'PathPt') for path in paths]
    points = {(i, j): node for i, lane in enumerate(lanes) for j, node in enumerate(lane)}
    for target, source in steering_width_sources(course).items():
        doc.copy_scale(points[target], points[source])
    links = {
        index: tuple([doc.read_link(ref) for ref in doc.array(node, key)] for key in _DIRECTIONS)
        for index, node in points.items()
    }
    fixed = repair_links(course, links)
    for index, directions in fixed.items():
        for key, before, after in zip(_DIRECTIONS, links[index], directions):
            if before != after:
                doc.replace_array(points[index], key, [doc.append_link(ref) for ref in after])

    kept = []
    for i, lane in enumerate(lanes):
        nodes = [node for j, node in enumerate(lane) if (i, j) in fixed]
        if nodes:
            kept.append(paths[i])
            if nodes != lane:
                doc.replace_array(paths[i], 'PathPt', nodes)
    if kept != paths:
        doc.replace_array(doc.root, 'SteerAssistPath', kept)
    return bytes(doc.data)
