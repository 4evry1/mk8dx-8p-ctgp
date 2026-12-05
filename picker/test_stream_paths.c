#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "mod.c"

char __module_start[1];

u32 call_slot(void *handle, const char *path, int mode, void *slot) {
    (void)handle;
    (void)path;
    (void)mode;
    (void)slot;
    return 0;
}

static size_t pane_position(const unsigned char *layout, size_t size, const char *name) {
    size_t length = strlen(name) + 1;
    for (size_t i = 0; i + length <= size; i++) {
        if (memcmp(layout + i, name, length) == 0)
            return i;
    }
    return size;
}

int main(int argc, char **argv) {
    if (argc == 3) {
        unsigned char stock[0x4000], expected[0x4000];
        FILE *input = fopen(argv[1], "rb"), *output = fopen(argv[2], "rb");
        assert(input && output);
        size_t stock_size = fread(stock, 1, sizeof stock, input);
        size_t expected_size = fread(expected, 1, sizeof expected, output);
        assert(stock_size < sizeof stock && expected_size < sizeof expected);
        fclose(input);
        fclose(output);
        const unsigned char *patched = navigation_layout(stock);
        assert(patched != stock && memcmp(patched, expected, expected_size) == 0);
        size_t last_preview = pane_position(patched, expected_size, "L_CupIcon_17");
        size_t tabs = pane_position(patched, expected_size, "N_CTGP_Arrows_00");
        assert(last_preview < tabs && tabs < expected_size);
        stock[stock_size - 1] ^= 1;
        assert(navigation_layout(stock) == stock);
    }
    for (int first = 0; first < COLUMNS; first++) {
        for (int row = 0; row < 2; row++) {
            assert(grid_cup(first, row, -1) == grid_cup((first + COLUMNS - 1) % COLUMNS, row, 0));
            assert(grid_cup(first, row, 6) == grid_cup((first + 1) % COLUMNS, row, 5));
            assert(grid_cup(first, row, -1) != grid_cup(first, row, 6));
        }
    }
    assert(grid_cup(0, 0, -1) == CUSTOM_BASE + 14);
    assert(grid_cup(0, 1, 6) == CUSTOM_BASE + 1);
    assert(grid_cup(13, 0, 6) == 10);
    char source[128], expected[128], result[128];
    for (int course = 0; course < 64; course++) {
        int position = course % 4;
        int cup = course / 4;
        for (const char *phase = "NF"; *phase; phase++) {
            snprintf(source, sizeof source, "content://Audio/Resource/Stream/pBGM_%s_%c.bfstm",
                     HOST_BGM[position], *phase);
            snprintf(expected, sizeof expected, "content://Audio/Resource/Stream/pBGM_%s_%c.bfstm",
                     MUSIC_STEMS[course], *phase);
            assert(stream_path(source, result, sizeof result, cup));
            assert(strcmp(result, expected) == 0);
            assert(!stream_path(source, result, 8, cup));
        }
    }

    assert(strcmp(MUSIC_STEMS[0x02], "Cnsw_33") == 0);
    assert(strcmp(MUSIC_STEMS[0x3D], "AGB_MARIO_CIRCUIT") == 0);
    assert(!stream_path("content://Audio/Resource/Stream/BGM_TITLE.bfstm", result, sizeof result, 0));
    assert(!stream_path("content://Audio/Resource/Stream/pBGM_WU_DOSSUN_B_F.bfstm", result, sizeof result, 0));
    assert(!stream_path("content://Audio/Resource/Stream/pBGM_WU_CAKE_F.bfstm.backup", result, sizeof result, 0));
    puts("Passed 128 regular/final-lap routes, 128 short buffer checks, and unrelated stream exclusions.");
}
