#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "vs_series.h"  // Series order must work without the game's course layout.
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

static u32 test_draw(void *state) {
    u32 *seed = state;
    *seed = *seed * 1664525u + 1013904223u;
    return *seed;
}

static u32 same_host_draw(void *state) {
    // With 48 retail entries, select CT_00, CT_3C, then Mario Kart Stadium.
    // Picks 48/112, 108/111 and 0/110 use the same host for all three races.
    static const u32 words[] = {0x6E000000u, 0xFA000000u, 0};
    int *index = state;
    assert(*index < 3);
    return words[(*index)++];
}

static u32 sparse_draw(void *state) {
    // Select logical indices 0, 1 and 2 as the pool shrinks from 67 to 65.
    static const u32 words[] = {0, 0x06000000u, 0x0A000000u};
    int *index = state;
    assert(*index < 3);
    return words[(*index)++];
}

static void test_vs_random(void) {
    struct CourseInfo courses[96], output[96];
    const struct CourseInfo *eligible[96];
    for (int i = 0; i < 96; i++) {
        courses[i] = (struct CourseInfo){i, 100 + i, 200 + i, i >= 48, {0}};
        eligible[i] = &courses[i];
    }
    // Cover both extremes of Booster availability and an incomplete set of cups.
    for (int count = 48; count <= 96; count += 24) {
        int reached[160] = {0};
        for (u32 run = 1; run <= 128; run++) {
            u32 seed = run * 7919u;
            int seen[160] = {0};
            int races = run % 2 ? 4 : 96;
            memset(output, 0xFF, sizeof output);
            assert(draw_vs_series(&vs_series, output, races, courses, eligible, count, test_draw, &seed));
            select_series(RET_VS_RANDOM, -1);
            for (int i = 0; i < races; i++) {
                if (i) advance_vs_race(i);
                struct RaceRoutes routes = race_routes();
                int cup = routes.cup;
                select_series(RET_NEXT_RACE, -1);
                assert(race_routes().cup == cup);
                int id = output[i].course_id;
                if (i) assert(output[i - 1].course_id != id);
                assert(id >= 0 && id < count);
                assert(!memcmp(&output[i], &courses[id], sizeof output[i]));
                assert(cup >= -1 && cup < 16);
                if (cup >= 0) {
                    assert(id < 4);
                    assert(routes.courses[id] >= 0 && routes.courses[id] / 4 == cup);
                    id = 96 + routes.courses[id];
                } else if (id < 4) {
                    assert(routes.courses[id] == -1);
                }
                assert(!seen[id]++);
                reached[id]++;
            }
            if (races < 96) assert(output[races].course_id == -1);
            advance_vs_race(races);
            assert(race_routes().cup == -1);
        }
        for (int i = 0; i < 160; i++)
            assert((reached[i] > 0) == (i < count || i >= 96));
    }
    // The game can return noncontiguous DLC records in a different order.
    const struct CourseInfo *sparse[] = {&courses[85], &courses[7], &courses[60]};
    int sparse_index = 0;
    assert(draw_vs_series(&vs_series, output, 3, courses, sparse, 3, sparse_draw, &sparse_index));
    for (int i = 0; i < 3; i++) {
        assert(vs_series.courses[i] == -1);
        assert(!memcmp(&output[i], sparse[i], sizeof output[i]));
    }
    // Three different courses can all use the same Mushroom Cup host.
    int index = 0;
    assert(draw_vs_series(&vs_series, output, 3, courses, eligible, 48, same_host_draw, &index));
    // Reusing an ID on consecutive races makes 4.0.1 keep the old scenery.
    assert(output[0].course_id != output[1].course_id);
    assert(output[1].course_id != output[2].course_id);
    assert(output[2].course_id == 0);
    select_series(RET_VS_RANDOM, -1);
    assert(race_routes().cup == 0);
    char path[128];
    assert(redirect("Course/Gu_FirstCircuit", path, sizeof path, race_routes()));
    assert(!strcmp(path, "Course/CT_00"));
    assert(redirect("Course/Gu_WaterPark", path, sizeof path, race_routes()));
    assert(!strcmp(path, "Course/CT_3C"));
    advance_vs_race(1);
    assert(race_routes().cup == 15);
    assert(!redirect("Course/Gu_FirstCircuit", path, sizeof path, race_routes()));
    assert(redirect("Course/Gu_WaterPark", path, sizeof path, race_routes()));
    assert(!strcmp(path, "Course/CT_3C"));
    assert(stream_path("Audio/Resource/Stream/pBGM_WU_WATER_PARK_F.bfstm", path, sizeof path, race_routes()));
    assert(strstr(path, MUSIC_STEMS[0x3C]));
    advance_vs_race(2);
    assert(race_routes().cup == -1);
    select_series(RET_GP_START, CUSTOM_BASE + 2);
    advance_vs_race(1);
    assert(race_routes().cup == 2);
    select_series(RET_VS_PICK, 0);
    assert(race_routes().cup == -1);
    select_series(RET_VS_RANDOM, CUSTOM_BASE);
    assert(race_routes().cup == -1);
    u32 seed = 1;
    assert(!draw_vs_series(&vs_series, output, 97, courses, eligible, 96, test_draw, &seed));
    assert(!draw_vs_series(&vs_series, output, 0, courses, eligible, 48, test_draw, &seed));
    assert(!draw_vs_series(&vs_series, output, 4, courses, eligible, 97, test_draw, &seed));
    puts("Passed VS Random eligibility, unique draws, race transitions and reset checks.");
}

static void test_vs_ordered(void) {
    struct CourseInfo courses[96], output[96];
    const struct CourseInfo *eligible[96];
    for (int i = 0; i < 96; i++) {
        courses[i] = (struct CourseInfo){i, 100 + i, 200 + i, i >= 48, {0}};
        // Partial DLC starts with the last six cups. Never infer IDs from positions.
        eligible[i] = &courses[i < 48 ? i : 48 + (i - 48 + 24) % 48];
    }
    for (int count = 48; count <= 96; count += 24) {
        for (int start = 0; start < count + 64; start++) {
            int custom = start - count;
            int cup = custom < 0 ? 0 : CUSTOM_BASE + custom / 4;
            int slot = custom < 0 ? start % 4 : custom % 4;
            int id = custom < 0 ? eligible[start]->course_id : courses[slot].course_id;
            select_series(RET_VS_PICK, cup);
            assert(start_ordered_series(output, 96, courses, eligible, count,
                                        (struct VsSelection){cup, slot, id}));
            for (int i = 0; i < 96; i++) {
                if (i) advance_vs_race(i);
                select_series(RET_NEXT_RACE, -1);
                struct RaceRoutes routes = race_routes();
                int pos = (start + i) % (count + 64);
                if (i) assert(output[i - 1].course_id != output[i].course_id);
                if (pos < count) {
                    assert(!memcmp(&output[i], eligible[pos], sizeof output[i]));
                    assert(routes.cup == -1);
                    if (output[i].course_id < 4)
                        assert(routes.courses[output[i].course_id] == -1);
                } else {
                    int track = pos - count;
                    assert(routes.cup == track / 4);
                    assert(!memcmp(&output[i], &courses[track % 4], sizeof output[i]));
                    assert(routes.courses[track % 4] == track);
                }
                if (i < 95 && pos + 1 >= count && pos + 1 < count + 64)
                    assert(routes.courses[(pos + 1 - count) % 4] == pos + 1 - count);
            }
        }
    }

    // Mystic Tangle -> Snow Panic must change the cup, files and music.
    struct VsSelection last = {CUSTOM_BASE, 3, 3};
    assert(start_ordered_series(output, 4, courses, eligible, 48, last));
    assert(output[4].course_id == -1 && output[95].course_id == -1);
    char path[128];
    assert(redirect("Course/Gu_DossunIseki", path, sizeof path, race_routes()));
    assert(!strcmp(path, "Course/CT_03"));
    advance_vs_race(1);
    assert(race_routes().cup == 1);
    assert(redirect("Course/Gu_FirstCircuit", path, sizeof path, race_routes()));
    assert(!strcmp(path, "Course/CT_04"));
    assert(stream_path("Audio/Resource/Stream/pBGM_WU_FIRST_CIRCUIT_F.bfstm",
                       path, sizeof path, race_routes()));
    assert(strstr(path, MUSIC_STEMS[4]));
    select_series(RET_VS_PICK, 0);
    advance_vs_race(2);
    assert(race_routes().cup == -1);
    assert(!start_ordered_series(output, 4, courses, eligible, 48, (struct VsSelection){0, 0, 85}));
    assert(!start_ordered_series(output, 4, courses, eligible, 48, (struct VsSelection){CUSTOM_BASE, 4, 0}));
    assert(!start_ordered_series(output, 4, courses, eligible, 48, (struct VsSelection){CUSTOM_BASE + 16, 0, 0}));
    assert(!start_ordered_series(output, 4, courses, eligible, 0, last));
    assert(!start_ordered_series(output, 4, courses, eligible, 97, last));
    assert(!start_ordered_series(output, 97, courses, eligible, 96, last));
    // Keep the manual pick live until the replacement or stock fallback is committed.
    select_series(RET_VS_PICK, CUSTOM_BASE);
    assert(!start_ordered_series(output, 0, courses, eligible, 96, last));
    assert(race_routes().cup == 0 && race_routes().courses[3] == 3);
    select_series(RET_VS_PICK, 0);
    puts("Passed In Order starts, partial DLC, transitions, wraparound and reset checks.");
}

static void test_lakitu_board(void) {
    set_series_cup(-1);
    assert(extra_lap_frame(5, 0) == -1);
    assert(extra_lap_frame(2, 0) == -1);
    for (int cup = 0; cup < CUSTOM_CUPS; ++cup) {
        set_series_cup(cup);
        // JugemObjLap_ftp names the new five-lap patterns .25, .35, .45, .55.
        assert(extra_lap_frame(2, 0) == 2);
        assert(extra_lap_frame(2, 1) == -1);
        for (unsigned index = 0; index < 4; ++index)
            assert(extra_lap_frame(5, index) == (int)index + 12);
        assert(extra_lap_frame(5, 4) == -1);
        assert(extra_lap_frame(5, ~0u) == -1);
        for (unsigned total = 0; total <= 8; ++total)
            if (total != 2 && total != 5)
                assert(extra_lap_frame(total, 0) == -1);
    }
    set_series_cup(-1);
    assert(extra_lap_frame(5, 1) == -1);
    puts("Passed CTGP two- and five-lap boards, bounds and retail fallback.");
}

int main(int argc, char **argv) {
    test_lakitu_board();
    test_vs_random();
    test_vs_ordered();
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
            assert(stream_path(source, result, sizeof result, cup_routes(cup)));
            assert(strcmp(result, expected) == 0);
            assert(!stream_path(source, result, 8, cup_routes(cup)));
        }
    }

    assert(strcmp(MUSIC_STEMS[0x02], "Cnsw_33") == 0);
    assert(strcmp(MUSIC_STEMS[0x3D], "AGB_MARIO_CIRCUIT") == 0);
    assert(!stream_path("content://Audio/Resource/Stream/BGM_TITLE.bfstm", result, sizeof result, cup_routes(0)));
    assert(!stream_path("content://Audio/Resource/Stream/pBGM_WU_DOSSUN_B_F.bfstm", result, sizeof result, cup_routes(0)));
    assert(!stream_path("content://Audio/Resource/Stream/pBGM_WU_CAKE_F.bfstm.backup", result, sizeof result, cup_routes(0)));
    puts("Passed 128 regular/final-lap routes, 128 short buffer checks, and unrelated stream exclusions.");
}
