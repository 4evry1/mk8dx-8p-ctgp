"""Smart Steering topology for the affected CTGP Deluxe 1.1.1 courses."""

# Fold the second of two identical, consecutive points into the first.
# Choco's duplicate is instead a one-point side path with no successor.
_MERGES = {
    0x1A: {(0, 74): (0, 73)},
    0x1D: {(7, 0): (6, 1)},
    0x34: {(0, 44): (0, 43)},
    0x3E: {(5, 73): (5, 72), (15, 19): (15, 18)},
}


def steering_width_sources(course):
    """Carry the approach lane widths through two wide sections of Wii Bowser's Castle."""
    if course != 0x36:
        return {}
    lava_entry, final_bend = (1, 37), (1, 91)
    return {
        **{(1, i): lava_entry for i in range(99, 106)},
        **{(4, i): lava_entry for i in range(5)},
        **{(1, i): final_bend for i in range(92, 98)},
    }


def _new_id(point, merged):
    lane, index = point
    # The only entire path removed is Choco's path 7.
    skipped_lanes = sum(i < lane and j == 0 for i, j in merged)
    skipped_points = sum(i == lane and j < index for i, j in merged)
    return lane - skipped_lanes, index - skipped_points


def repair_links(course, links):
    """Key by original point for the writer, but emit references in the new numbering."""
    merged = _MERGES.get(course, {})
    result = {point: ([], []) for point in links if point not in merged}
    for point, directions in links.items():
        source = merged.get(point, point)
        for old, new in zip(directions, result[source]):
            for target in old:
                dest = merged.get(target, target)
                if dest != source:
                    ref = _new_id(dest, merged)
                    if ref not in new:
                        new.append(ref)

    if course == 0x36:
        # Wii Bowser's Castle. Rejoin downstream of the split, alongside
        # the CPU lane, without turning back towards the previous bend.
        end, merge = (3, 2), (1, 93)
        result[end][0].append(merge)
        result[merge][1].append(end)
    return result
