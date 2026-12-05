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

int main(void) {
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
