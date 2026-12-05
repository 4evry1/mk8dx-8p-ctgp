// Apply the generated copy-and-insert patch to the stock cup layout only.
#include "navigation_layout.inc"

static unsigned long layout_hash(const unsigned char *data) {
    unsigned long hash = 0xcbf29ce484222325UL;
    for (unsigned int i = 0; i < NAV_STOCK_SIZE; i++)
        hash = (hash ^ data[i]) * 0x100000001b3UL;
    return hash;
}

static unsigned int little_u16(const unsigned char *data) {
    return data[0] | (unsigned int)data[1] << 8;
}

const unsigned char *navigation_layout(const unsigned char *source) {
    if (source[0] != 'F' || source[1] != 'L' || source[2] != 'Y' || source[3] != 'T'
            || little_u16(source + 12) != NAV_STOCK_SIZE || little_u16(source + 14)
            || layout_hash(source) != NAV_STOCK_HASH)
        return source;

    static _Alignas(16) unsigned char patched[NAV_PATCHED_SIZE];
    static unsigned int state;
    unsigned int empty = 0;
    if (__atomic_compare_exchange_n(&state, &empty, 1, 0, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {
        unsigned int written = 0;
        const unsigned char *edit = NAV_EDITS;
        const unsigned char *end = edit + sizeof NAV_EDITS;
        while (edit < end) {
            unsigned int length = little_u16(edit);
            unsigned int offset = little_u16(edit + 2);
            edit += 4;
            const unsigned char *data = offset == 0xffff ? edit : source + offset;
            for (unsigned int i = 0; i < length; i++)
                patched[written++] = data[i];
            if (offset == 0xffff)
                edit += length;
        }
        __atomic_store_n(&state, 2, __ATOMIC_RELEASE);
    } else {
        while (__atomic_load_n(&state, __ATOMIC_ACQUIRE) != 2) {}
    }
    return patched;
}
