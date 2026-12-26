from hashlib import sha256
import struct
import unittest
from unittest.mock import patch

from ctgp_install.steering import repair_links, steering_width_sources
from ctgp_install import course_byaml
from ctgp_install.course_byaml import repair_course


def two_point_course():
    """Tiny BYAML with a shared link array and a self-loop at point zero."""
    data = bytearray(b'YB\x01\x00' + struct.pack('<4I', 20, 0, 0, 0))
    keys = ['EnemyPath', 'NextPt', 'PathId', 'PathPt', 'PrevPt', 'PtId', 'SteerAssistPath']
    names = bytearray()
    offsets = []
    for key in keys:
        offsets.append(4 * (len(keys) + 2) + len(names))
        names.extend(key.encode() + b'\0')
    data.extend(struct.pack('<9I', 0x7C2, *offsets, offsets[0] + len(names)))
    data.extend(names)
    data.extend(bytes(-len(data) % 4))

    def node(*words):
        offset = len(data)
        data.extend(struct.pack(f'<{len(words)}I', *words))
        return offset

    zero = node(0x2C1, 0xD1000002, 0, 0xD1000005, 0)
    one = node(0x2C1, 0xD1000002, 0, 0xD1000005, 1)
    shared = node(0x2C0, 0xC1C1, zero, one)
    back = node(0x1C0, 0xC1, zero)
    first = node(0x2C1, 0xC0000001, shared, 0xC0000004, shared)
    second = node(0x2C1, 0xC0000001, back, 0xC0000004, back)
    points = node(0x2C0, 0xC1C1, first, second)
    path = node(0x1C1, 0xC0000003, points)
    steering = node(0x1C0, 0xC1, path)
    root = node(0x2C1, 0xC0000000, shared, 0xC0000006, steering)
    struct.pack_into('<I', data, 16, root)
    return bytes(data), first, shared


class SteeringTests(unittest.TestCase):
    def test_bowser_narrows_only_lava_banks_and_finish_approach(self):
        widths = steering_width_sources(0x36)
        self.assertEqual(len(widths), 18)
        self.assertEqual(widths[1, 99], (1, 37))
        self.assertEqual(widths[1, 105], (1, 37))
        self.assertEqual(widths[4, 4], (1, 37))
        self.assertEqual(widths[1, 92], (1, 91))
        self.assertEqual(widths[1, 97], (1, 91))
        self.assertNotIn((1, 98), widths)
        self.assertEqual(steering_width_sources(0x1D), {})

    def test_writer_redirects_only_steering_and_keeps_shared_nodes(self):
        source, first, shared = two_point_course()
        with patch.dict(course_byaml._ORIGINALS, {7: sha256(source).hexdigest()}):
            output = repair_course(7, source)
        original = bytearray(source)
        for field in (first + 8, first + 16):
            array, = struct.unpack_from('<I', output, field)
            self.assertGreaterEqual(array, len(source))
            header, types, pointer = struct.unpack_from('<3I', output, array)
            self.assertEqual((header, types), (0x1C0, 0xC1))
            self.assertEqual(struct.unpack_from('<5I', output, pointer),
                             (0x2C1, 0xD1000002, 0, 0xD1000005, 1))
            self.assertEqual(struct.unpack_from('<I', source, field), (shared,))
            struct.pack_into('<I', original, field, array)
        self.assertEqual(output[:len(source)], original)

    def test_choco_orphan_is_removed_and_later_lanes_stay_connected(self):
        before = (6, 1)
        after = (6, 2)
        spur = (7, 0)
        left = (8, 0)
        right = (9, 0)
        links = {
            before: ([after, spur], [right]),
            after: ([left], [before]),
            spur: ([], [before]),
            left: ([right], [after]),
            right: ([before], [left]),
        }
        self.assertEqual(repair_links(0x1D, links), {
            before: ([after], [(8, 0)]),
            after: ([(7, 0)], [before]),
            left: ([(8, 0)], [after]),
            right: ([before], [(7, 0)]),
        })

    def test_bowser_lane_rejoins_in_both_directions_after_main_lane(self):
        end, merge, incoming = (3, 2), (1, 93), (1, 92)
        fixed = repair_links(0x36, {end: ([], []), merge: ([], [incoming])})
        self.assertEqual(fixed[end][0], [merge])
        self.assertEqual(fixed[merge][1], [incoming, end])

    def test_repeated_destinations_and_self_links_preserve_choice_order(self):
        a, b, c = (7, 16), (8, 0), (9, 0)
        fixed = repair_links(0x1E, {a: ([a, b, c, c], [a]), b: ([], [a]), c: ([], [a, a])})
        self.assertEqual(fixed, {a: ([b, c], []), b: ([], [a]), c: ([], [a])})

    def test_coincident_points_fold_without_looping_section_finish_to_start(self):
        for lane, index in [(5, 72), (15, 18)]:
            first, second, end = [(lane, index + i) for i in range(3)]
            links = {first: ([second], []), second: ([end], [first]), end: ([], [second])}
            self.assertEqual(repair_links(0x3E, links),
                             {first: ([second], []), end: ([], [first])})

    def test_unrecognized_course_bytes_fail_before_editing(self):
        with self.assertRaisesRegex(ValueError, 'CT_1D'):
            repair_course(0x1D, b'YB\x01\0' + bytes(128))
