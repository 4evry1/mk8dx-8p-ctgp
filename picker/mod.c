// Expanded cup picker for Mario Kart 8 Deluxe 4.0.1, injected as subsdk1.
//
// The stock course page shows 12 cups (2 rows x 6 columns). This module turns
// that grid into a window onto 14 columns: the 12 retail cups followed by the
// 16 CTGP cups (two per column, top row first). L/R slide the window by one
// column and wrap. A custom cup is carried through the stock code as cup id
// 0x100 + n; stock tables clamp unknown ids to entry 0 (Mushroom Cup), so each
// custom course is hosted by the Mushroom Cup course in the same position and
// its files are redirected to Course/CT_xx when the race loads.
//
// Module layout is fixed (rtld, main, subsdk0, subsdk1, sdk are mapped back to
// back), so main is always MAIN_DELTA bytes below this module.

typedef unsigned long u64;
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

#define MAIN_DELTA 0x1A4E000UL   /* main size 0x1368000 + subsdk0 size 0x6E6000 */

extern char __module_start[];

static inline u64 main_base(void) { return (u64)__module_start - MAIN_DELTA; }
#define MAIN_FN(ret, off, ...) ((ret (*)(__VA_ARGS__))(main_base() + (off)))

#include "names.inc"   /* CUP_NAMES[16], COURSE_NAMES[64]: UTF-16, generated */
#include "navigation.h"
#include "vs_series.h"

// ---- addresses in main (4.0.1, build 158C0C73...) ----
#define FN_SETCUP        0x43BB68  /* Control_CupButton::setCup(ECup const&, DLCState const&) */
#define FN_SETCOURSE     0x43C2E8  /* Control_CourseButton::setCourse(CourseInfo const&) */
#define FN_UPDATECUPUI   0x494B44  /* Page_CourseBase::updateCupUI(bool) */
#define FN_GETMESSAGE    0x8ADB88  /* message text by id */
#define FN_SETPANETEXT   0x8ADC54  /* (pane, text) */
#define GOT_OPENFILE     0x12F8DE0 /* main's GOT slot for nn::fs::OpenFile */

#define X_BUTTON 0x200u          /* trigger mask bit for X (measured with the debugger) */
#define CUSTOM_BASE 0x100
#define COLUMNS 14
#define CUSTOM_CUPS 16
#define SIDE_PANE_COUNT 7
#define PREVIEW_CUP_COUNT 4

// Screen position of stock button i (cup shown there on the retail page).
// Buttons 0..5 are the top row, 6..11 the bottom row.
static const u8 RETAIL_CUP[2][6] = { {0, 1, 2, 3, 8, 10}, {4, 5, 6, 7, 9, 11} };

struct CourseInfo { int course_id; int prefix_msg; int name_msg; u8 is_dlc; u8 pad[3]; };
_Static_assert(CUSTOM_CUPS * 4 == CUSTOM_COURSES, "VS pool must include every CTGP course");

struct VsSeries {
    int count;
    signed char courses[MAX_RACES];  // -1 for an unmodified retail course
    signed char slots[MAX_RACES];
};

// ---- state ----
int g_column;            // leftmost visible column, 0..13
static struct VsSeries vs_series;  // UI thread only
void *g_preview_tex[64]; // CTGP course preview pictures, loaded at boot
int g_title_cup;         // cup changeCup_ is currently filling in
int g_course_slot;      // which of the 4 course buttons changeCup_ is filling
static int card_course = -1;
static void *navigation_arrow;

// The loader can open files asynchronously. Publish the current cup and
// all four host redirects together so a reader never sees a partial change.
struct RaceRoutes { signed char courses[4]; int cup; } __attribute__((aligned(8)));
static struct RaceRoutes active_routes = {{-1, -1, -1, -1}, -1};

static struct RaceRoutes cup_routes(int cup) {
    struct RaceRoutes routes = {{-1, -1, -1, -1}, cup};
    if (cup >= 0)
        for (int i = 0; i < 4; i++)
            routes.courses[i] = cup * 4 + i;
    return routes;
}

static void publish_routes(struct RaceRoutes routes) {
    __atomic_store(&active_routes, &routes, __ATOMIC_RELAXED);
}

static void set_series_cup(int cup) {
    publish_routes(cup_routes(cup));
}

static struct RaceRoutes race_routes(void) {
    struct RaceRoutes routes;
    __atomic_load(&active_routes, &routes, __ATOMIC_RELAXED);
    return routes;
}

// JugemObjLap_ftp in the verified CTGP 1.1.1 model. The first board is
// shown on entering lap two. Three and seven laps use the stock code.
int extra_lap_frame(u32 total, u32 board) {
    enum { FRAME_22 = 2, FRAME_25 = 12 };
    if (race_routes().cup < 0)
        return -1;
    if (total == 2 && board == 0)
        return FRAME_22;
    if (total == 5 && board < 4)
        return FRAME_25 + (int)board;
    return -1;
}

// 4.0.1 vtable address points stored by the Grand Prix and VS constructors.
// Other Page_CourseBase subclasses keep the stock grid and controls.
#define GP_PAGE_VTABLE 0x12711F8
#define VS_PAGE_VTABLE 0x12714F0

static int ctgp_page_mode(void *page) {
    u64 vtable = *(u64 *)page - main_base();
    if (vtable == GP_PAGE_VTABLE)
        return 1;
    return vtable == VS_PAGE_VTABLE ? 2 : 0;
}

static int grid_cup(int first, int row, int offset) {
    int col = (first + offset + COLUMNS) % COLUMNS;
    if (col < 6)
        return RETAIL_CUP[row][col];
    return CUSTOM_BASE + (col - 6) * 2 + row;
}

// ---- CTGP cup icons ----
// Each cup button shows its icon on four picture panes driven by a texture
// pattern animation that only knows the retail cups. CTGP icons are loaded as
// loose textures at boot (see load_tail) and put on those panes directly.
#define FN_FINDPANE     0x8AD8E8  /* (layout accessor, SafeString const& name) -> pane */
#define FN_SETPANETEX   0x8ADA44  /* (pane, TextureInfo*, bool) */
#define GOT_SAFESTRING  0x12F9E28 /* GOT slot holding sead::SafeString's vtable symbol */

struct SafeString { void *vtable; const char *text; };

static struct SafeString safe(const char *text) {
    struct SafeString s = { (char *)*(void **)(main_base() + GOT_SAFESTRING) + 0x10, text };
    return s;
}

static void *find_pane(void *control, const char *label) {
    struct SafeString name = safe(label);
    return MAIN_FN(void *, FN_FINDPANE, void *, struct SafeString *)(control, &name);
}

void *g_cup_tex[CUSTOM_CUPS];
static const char *const ICON_PANES[4] = { "P_CupIcon_00", "P_CupIconNml_Decide", "P_CupIconNml_LoopOn", "P_CupIconNml_LoopOff" };

static void show_cup_icon(void *button, int custom) {
    void *tex = g_cup_tex[custom];
    if (!tex)
        return;
    for (int i = 0; i < 4; i++) {
        void *pane = find_pane((char *)button + 0x30, ICON_PANES[i]);
        if (pane)
            MAIN_FN(void, FN_SETPANETEX, void *, void *, int)(pane, tex, 1);
    }
}

// Reuse the stock layout's non-selectable top cups as previews on either edge.
// The Parts panes and their background controls belong to their own page layout.
// The course cards and the 12 selectable cup buttons keep their stock geometry.
#define PAGE_TOP_BUTTONS 0x520
#define PAGE_LAYOUT_CONTROL 0x578
#define CONTROL_LAYOUT 0x10
#define LAYOUT_ROOT_PANE 0x18
#define BUTTON_CUP_ID 0x3D0
#define PANE_POSITION 0x30
#define PANE_FLAGS 0x58
#define PANE_VISIBLE 1u
#define PANE_MATRIX_DIRTY (1u << 4)

struct PanePoint { float x, y; };
struct PickerEdges {
    void *root;
    void *panes[SIDE_PANE_COUNT];
    void *buttons[PREVIEW_CUP_COUNT];
    struct PanePoint original[SIDE_PANE_COUNT];
    u8 visible[PREVIEW_CUP_COUNT];
    int original_cup[PREVIEW_CUP_COUNT];
    int preview_cup[PREVIEW_CUP_COUNT];
    int active;
};

static struct PickerEdges edge_layouts[2];
static const char *const EDGE_PANES[SIDE_PANE_COUNT] = {
    "L_CupIcon_12", "L_CupIcon_13", "L_CupIcon_14", "L_CupIcon_15",
    "L_CupIcon_16", "L_CupIcon_17", "N_ChangeIcon_00"
};

static void place_pane(void *pane, struct PanePoint point) {
    struct PanePoint *position = (void *)((char *)pane + PANE_POSITION);
    if (position->x != point.x || position->y != point.y) {
        *position = point;
        *((u8 *)pane + PANE_FLAGS) |= PANE_MATRIX_DIRTY;
    }
}

static void native_set_cup(void *button, int cup, int state) {
    MAIN_FN(void, FN_SETCUP, void *, int *, int *)(button, &cup, &state);
}

static void show_pane(void *pane, int visible) {
    u8 *flags = (u8 *)pane + PANE_FLAGS;
    *flags = (*flags & ~PANE_VISIBLE) | (visible ? PANE_VISIBLE : 0);
}

static void update_navigation_hints(void *page, int state) {
    void *control = *(void **)((char *)page + PAGE_LAYOUT_CONTROL);
    if (!control)
        return;
    void *arrows = find_pane(control, "N_CTGP_Arrows_00");
    void *switch_hint = find_pane(control, "N_CTGP_X_00");
    if (!arrows || !switch_hint)
        return;
    int show_arrows = state == 0 && navigation_arrow;
    if (show_arrows && !(*((u8 *)arrows + PANE_FLAGS) & PANE_VISIBLE)) {
        void *left = find_pane(control, "P_CTGP_Arrow_L_00");
        void *right = find_pane(control, "P_CTGP_Arrow_R_00");
        if (left && right) {
            MAIN_FN(void, FN_SETPANETEX, void *, void *, int)(left, navigation_arrow, 0);
            MAIN_FN(void, FN_SETPANETEX, void *, void *, int)(right, navigation_arrow, 0);
        } else {
            show_arrows = 0;
        }
    }
    show_pane(arrows, show_arrows);
    show_pane(switch_hint, state == 0 || state == 1);
    static const char *const backgrounds[] = {"P_UndrBase_L_00", "P_UndrBase_R_00"};
    for (int i = 0; i < 2; i++) {
        void *background = find_pane(control, backgrounds[i]);
        // The game animates the parent stock group. Hide only its children
        // when the CTGP artwork or the X control takes their place.
        if (background && (state == 0 || state == 1))
            show_pane(background, state == 0 && !show_arrows);
    }
}

static void restore_edges(struct PickerEdges *edges) {
    if (!edges->active)
        return;
    for (int i = 0; i < SIDE_PANE_COUNT; i++)
        place_pane(edges->panes[i], edges->original[i]);
    for (int i = 0; i < PREVIEW_CUP_COUNT; i++) {
        u8 *flags = (u8 *)edges->panes[i] + PANE_FLAGS;
        *flags = (*flags & ~PANE_VISIBLE) | edges->visible[i];
        void *button = edges->buttons[i];
        // The native page may already have reset the decorative icon.
        if (*(int *)((char *)button + BUTTON_CUP_ID) == edges->preview_cup[i])
            native_set_cup(button, edges->original_cup[i], 5);
    }
    edges->active = 0;
}

static void update_edges(void *page, int mode, int visible) {
    void *control = *(void **)((char *)page + PAGE_LAYOUT_CONTROL);
    if (!control)
        return;
    void *layout = *(void **)((char *)control + CONTROL_LAYOUT);
    if (!layout)
        return;
    void *root = *(void **)((char *)layout + LAYOUT_ROOT_PANE);
    if (!root)
        return;
    struct PickerEdges *edges = &edge_layouts[mode - 1];
    if (!visible && !edges->active)
        return;
    void *const *buttons = (void **)((char *)page + PAGE_TOP_BUTTONS);
    void *panes[SIDE_PANE_COUNT];
    int same_layout = edges->root == root;
    for (int i = 0; i < SIDE_PANE_COUNT; i++) {
        panes[i] = find_pane(control, EDGE_PANES[i]);
        if (!panes[i])
            return;
        same_layout &= edges->panes[i] == panes[i];
    }
    for (int i = 0; i < PREVIEW_CUP_COUNT; i++) {
        if (!buttons[i])
            return;
        same_layout &= edges->buttons[i] == buttons[i];
    }
    if (!same_layout)
        edges->active = 0;
    if (!visible) {
        restore_edges(edges);
        return;
    }
    if (!edges->active) {
        edges->root = root;
        for (int i = 0; i < SIDE_PANE_COUNT; i++) {
            edges->panes[i] = panes[i];
            edges->original[i] = *(struct PanePoint *)((char *)panes[i] + PANE_POSITION);
        }
        for (int i = 0; i < PREVIEW_CUP_COUNT; i++) {
            edges->buttons[i] = buttons[i];
            edges->visible[i] = *((u8 *)edges->panes[i] + PANE_FLAGS) & PANE_VISIBLE;
            edges->original_cup[i] = *(int *)((char *)buttons[i] + BUTTON_CUP_ID);
        }
        edges->active = 1;
    }
    for (int i = 0; i < PREVIEW_CUP_COUNT; i++) {
        int right = i >= 2, row = i % 2;
        int cup = grid_cup(g_column, row, right ? 6 : -1);
        edges->preview_cup[i] = cup;
        void *button = buttons[i];
        void *pane = edges->panes[i];
        int *current = (void *)((char *)button + BUTTON_CUP_ID);
        if (*current != cup) {
            native_set_cup(button, cup < CUSTOM_BASE ? cup : RETAIL_CUP[row][0], 5);
            *current = cup;
        }
        if (cup >= CUSTOM_BASE)
            show_cup_icon(button, cup - CUSTOM_BASE);
        place_pane(pane, (struct PanePoint){right ? 690.0f : -690.0f, row ? 66.0f : 242.0f});
        *((u8 *)pane + PANE_FLAGS) |= PANE_VISIBLE;
    }
    for (int i = 4; i < 6; i++)
        place_pane(edges->panes[i], (struct PanePoint){edges->original[i].x, 520.0f});
    place_pane(edges->panes[6], (struct PanePoint){edges->original[6].x, 145.0f});
}

// ---- cup grid ----
void grid_setcup(void *button, int *cup, int *state, void *page, long index) {
    if (!ctgp_page_mode(page)) {
        MAIN_FN(void, FN_SETCUP, void *, int *, int *)(button, cup, state);
        return;
    }
    int shown = grid_cup(g_column, (int)index / 6, (int)index % 6);
    if (shown < CUSTOM_BASE) {
        *cup = shown;
        MAIN_FN(void, FN_SETCUP, void *, int *, int *)(button, cup, state);
        return;
    }
    // Let stock code set the button up with a retail cup, then put the CTGP
    // icon on it; the id the page reads back is the custom one.
    int icon = RETAIL_CUP[index / 6][(shown - CUSTOM_BASE) / 2 % 6];
    int unlocked = 5;
    MAIN_FN(void, FN_SETCUP, void *, int *, int *)(button, &icon, &unlocked);
    *(int *)((char *)button + 0x3D0) = shown;
    *((u8 *)button + 0x3CB) = 1;
    show_cup_icon(button, shown - CUSTOM_BASE);
}

const void *title_text(u32 message_id, int *cup) {
    g_course_slot = 0;
    g_title_cup = *cup;
    vs_series.count = 0;
    set_series_cup(-1);  // back on a course page: no series is running
    if (*cup >= CUSTOM_BASE && *cup < CUSTOM_BASE + CUSTOM_CUPS)
        return CUP_NAMES[*cup - CUSTOM_BASE];
    return MAIN_FN(const void *, FN_GETMESSAGE, u32)(message_id);
}

const void *card_origin_text(u32 message_id) {
    if (card_course >= 0)
        return CARD_ORIGINS[card_course];
    return MAIN_FN(const void *, FN_GETMESSAGE, u32)(message_id);
}

void course_set(void *button, struct CourseInfo *info, int *cup) {
    void (*set_course)(void *, struct CourseInfo *) = MAIN_FN(void, FN_SETCOURSE, void *, struct CourseInfo *);
    if (*cup >= CUSTOM_BASE && *cup < CUSTOM_BASE + CUSTOM_CUPS) {
        int course = (*cup - CUSTOM_BASE) * 4 + (g_course_slot & 3);
        struct CourseInfo card_info = *info;
        // A positive message ID activates the game's ClassicOnOff animation.
        // card_origin_text supplies the CTGP label for this call.
        card_info.prefix_msg = *CARD_ORIGINS[course] ? 1 : 0;
        card_course = course;
        set_course(button, &card_info);
        card_course = -1;
        void *name_pane = *(void **)((char *)button + 0x3D8);
        if (name_pane)
            MAIN_FN(void, FN_SETPANETEXT, void *, const void *)(name_pane, CARD_TITLES[course]);
    } else {
        set_course(button, info);
    }
    g_course_slot++;
}

// Preview picture. UICourseTex builds "UI/cmn/menu/ym_CoursePict_<name>^u.bntx"
// from a per-course name table (index = course id + 1) and loads/caches by
// path. For a CTGP course, load_tail lends an unused course id (Reserved01)
// the CT name at boot and keeps the resulting textures in g_preview_tex.
#define FN_GETTEX 0x418ED0   /* UICourseTex::getTex(ECourseID const&, bool) */
#define SPARE_COURSE_ID 2

void *tex_hook(void *course_tex, int *course_id, int load, void *button) {
    void *(*get_tex)(void *, int *, int) = MAIN_FN(void *, FN_GETTEX, void *, int *, int);
    int cup = g_title_cup;
    if (cup < CUSTOM_BASE || cup >= CUSTOM_BASE + CUSTOM_CUPS)
        return get_tex(course_tex, course_id, load);
    void *tex = g_preview_tex[(cup - CUSTOM_BASE) * 4 + (g_course_slot & 3)];
    return tex ? tex : get_tex(course_tex, course_id, load);
}

// Boot-time: UICourseTex::load() ends with getTex(-1, true). Load the 64 CTGP
// pictures right after it, while the UI resource heap still accepts loads
// (a load from the course page fails). The heap's texture capacity is raised
// from 150 to 256 by a patch in main; retail alone uses 105.
void *load_tail(void *course_tex, int *course_id, int load) {
    void *(*get_tex)(void *, int *, int) = MAIN_FN(void *, FN_GETTEX, void *, int *, int);
    void *result = get_tex(course_tex, course_id, load);
    u32 count = *(u32 *)((char *)course_tex + 0x78);
    const char **names = *(const char ***)((char *)course_tex + 0x80);
    if (names && count > SPARE_COURSE_ID + 1) {
        const char *saved = names[SPARE_COURSE_ID + 1];
        int spare = SPARE_COURSE_ID;
        for (int i = 0; i < CUSTOM_CUPS; i++) {
            names[SPARE_COURSE_ID + 1] = CUP_PICT_NAMES[i];
            g_cup_tex[i] = get_tex(course_tex, &spare, 1);
        }
        for (int ct = 0; ct < 64; ct++) {
            names[SPARE_COURSE_ID + 1] = PICT_NAMES[ct];
            g_preview_tex[ct] = get_tex(course_tex, &spare, 1);
        }
        names[SPARE_COURSE_ID + 1] = "CTGPArrow_00";
        navigation_arrow = get_tex(course_tex, &spare, 1);
        names[SPARE_COURSE_ID + 1] = saved;
    }
    return result;
}

// ---- launching ----
// SetNextCourse announces the next race while the current one is loading.
// Publish redirects on series start and actual race-index changes only.
#define FN_GETUIHEAP    0x8BF0B0  /* gear::GetUIHeap(EUIHeapID const&) */
#define RET_VS_PICK     0x49849C  /* in Page_CourseVS::onHandler_ */
#define RET_VS_RANDOM   0x4FCB1C  /* after the local VS Random series builder */
#define RET_GP_START    0x4FB658  /* in the Grand Prix series builder */
#define RET_TT_START     0x4A3AB8  /* Time Trials ghost page starting the race */
#define RET_NEXT_RACE   0x41FE58  /* next entry of the series list */

static char *common_info(void) {
    int heap_id = 3;
    void *heap = MAIN_FN(void *, FN_GETUIHEAP, int *)(&heap_id);
    return heap ? *(char **)((char *)heap + 0x30) : 0;
}

// Both local VS builders use the same unlocked-course query in 4.0.1.
#define FN_VS_ORDERED   0x3FB134
#define FN_VS_COLLECT   0x3FB2B4
#define FN_VS_RANDOM    0x3FBCF4
#define FN_RANDOM_WORD  0x61E840
#define GOT_RANDOM_MGR  0x1306E70
#define VS_RNG_OFFSET   0x78  /* stream 1 at 0x68 + 1 * 0x10 */
#define SELECTED_CUP    0x2084
#define SELECTED_COURSE 0x2088

struct CourseList {
    int count, capacity;
    const struct CourseInfo **entries;
};

struct VsSelection { int cup, slot, course_id; };

static int collect_retail(const struct CourseInfo *hosts, const struct CourseInfo **retail,
                          void *filter) {
    struct CourseList list = {0, MAX_RACES, retail};
    MAIN_FN(void, FN_VS_COLLECT, const struct CourseInfo *, struct CourseList *, int, void *)
        (hosts, &list, 0, filter);
    return list.count;
}

// 4.0.1 reuses scenery when the course ID stays the same. Reserve the
// preceding host and the next retail ID without changing the random draw.
static void assign_hosts(struct VsSeries *series, struct CourseInfo *out,
                         const struct CourseInfo *hosts) {
    for (int i = 0; i < series->count; i++) {
        int custom = series->courses[i];
        if (custom < 0)
            continue;
        int previous = i ? out[i - 1].course_id : -1;
        int next = i + 1 < series->count && series->courses[i + 1] < 0 ? out[i + 1].course_id : -1;
        for (int offset = 0; offset < 4; offset++) {
            int slot = (custom + offset) % 4;
            if (hosts[slot].course_id != previous && hosts[slot].course_id != next) {
                series->slots[i] = slot;
                out[i] = hosts[slot];
                break;
            }
        }
    }
}

static void map_vs_series(struct VsSeries *series, struct CourseInfo *out, int races,
                          const struct CourseInfo *hosts, const struct CourseInfo *const *retail,
                          int eligible, const CoursePool order) {
    for (int i = 0; i < races; i++) {
        int course = order[i];
        if (course < eligible) {
            out[i] = *retail[course];
            series->courses[i] = -1;
        } else {
            series->courses[i] = course - eligible;
        }
    }
    series->count = races;
    assign_hosts(series, out, hosts);
    for (int i = races; i < MAX_RACES; i++)
        out[i] = (struct CourseInfo){-1, -1, -1, 0, {0}};
}

static int draw_vs_series(struct VsSeries *series, struct CourseInfo *out, int races,
                          const struct CourseInfo *hosts, const struct CourseInfo *const *retail,
                          int eligible, RandomWord draw, void *rng) {
    series->count = 0;
    CoursePool pool, order;
    int remaining = init_pool(pool, eligible, races);
    if (!remaining)
        return 0;
    for (int i = 0; i < races; i++)
        order[i] = take_course(pool, &remaining, draw(rng));
    map_vs_series(series, out, races, hosts, retail, eligible, order);
    return 1;
}

void build_vs_random(const struct CourseInfo *hosts, struct CourseInfo *out, int races) {
    const struct CourseInfo *retail[MAX_RACES];
    int eligible = collect_retail(hosts, retail, 0);
    char *manager = **(char ***)(main_base() + GOT_RANDOM_MGR);
    if (!draw_vs_series(&vs_series, out, races, hosts, retail, eligible,
                        MAIN_FN(u32, FN_RANDOM_WORD, void *), manager + VS_RNG_OFFSET)) {
        MAIN_FN(int, FN_VS_RANDOM, const struct CourseInfo *, struct CourseInfo *, int, int, void *, void *)
            (hosts, out, races, 1, 0, 0);
    }
}

void advance_vs_race(int index) {
    if (!vs_series.count)
        return;
    struct RaceRoutes routes = cup_routes(-1);
    if ((u32)index < (u32)vs_series.count) {
        int current = vs_series.courses[index];
        routes.cup = current < 0 ? -1 : current / 4;
        // The game can request the next course before it advances the index.
        // Adjacent races have distinct IDs, so both routes can coexist.
        for (int i = index; i < vs_series.count && i <= index + 1; i++)
            if (vs_series.courses[i] >= 0)
                routes.courses[(int)vs_series.slots[i]] = vs_series.courses[i];
    }
    publish_routes(routes);
}

// The stock builder receives the host cup. Only the picker still knows which
// CTGP cup the player chose. Retail positions must come from the unlocked list.
static int selected_index(struct VsSelection selection, const struct CourseInfo *const *retail,
                          int eligible) {
    if (selection.cup >= CUSTOM_BASE) {
        int cup = selection.cup - CUSTOM_BASE;
        if (cup >= CUSTOM_CUPS || (u32)selection.slot >= 4)
            return -1;
        return eligible + cup * 4 + selection.slot;
    }
    for (int i = 0; i < eligible; i++)
        if (retail[i]->course_id == selection.course_id)
            return i;
    return -1;
}

static int start_ordered_series(struct CourseInfo *out, int races, const struct CourseInfo *hosts,
                                const struct CourseInfo *const *retail, int eligible,
                                struct VsSelection selection) {
    if (!pool_size(eligible, races))
        return 0;
    CoursePool order;
    int first = selected_index(selection, retail, eligible);
    if (!ordered_courses(order, eligible, races, first))
        return 0;
    map_vs_series(&vs_series, out, races, hosts, retail, eligible, order);
    // In Order has already called SetNextCourse for the pick, unlike Random.
    advance_vs_race(0);
    return 1;
}

int build_vs_ordered(const struct CourseInfo *hosts, struct CourseInfo *out, const int *cup,
                     int slot, int races, void *filter) {
    const struct CourseInfo *retail[MAX_RACES];
    int eligible = collect_retail(hosts, retail, filter);
    const char *common = (const char *)hosts;
    struct VsSelection selection = {
        *(const int *)(common + SELECTED_CUP), slot, *(const int *)(common + SELECTED_COURSE)
    };
    if (start_ordered_series(out, races, hosts, retail, eligible, selection))
        return races;
    // Keep the manual pick visible to asynchronous file opens until we know
    // whether we can publish the complete series or must fall back to stock.
    vs_series.count = 0;
    set_series_cup(-1);
    return MAIN_FN(int, FN_VS_ORDERED, const struct CourseInfo *, struct CourseInfo *,
                   const int *, int, int, void *)(hosts, out, cup, slot, races, filter);
}

static void select_series(u64 caller, int cup) {
    if (caller == RET_NEXT_RACE)
        return;
    if (caller == RET_VS_RANDOM && vs_series.count) {
        advance_vs_race(0);
        return;
    }
    vs_series.count = 0;
    int picked = caller == RET_VS_PICK || caller == RET_GP_START || caller == RET_TT_START;
    set_series_cup(picked && cup >= CUSTOM_BASE && cup < CUSTOM_BASE + CUSTOM_CUPS ? cup - CUSTOM_BASE : -1);
}

void setnext_entry(struct CourseInfo *info, u64 return_address) {
    char *common = common_info();
    select_series(return_address - main_base(), common ? *(int *)(common + SELECTED_CUP) : -1);
}

// The trophy icon on the Grand Prix page reads save data indexed by cup.
#define FN_TROPHY_SETCUP     0x479D98
#define FN_TROPHY_SETINVALID 0x479D2C
void trophy_set(void *icon, int *engine, int *cup_copy, int *cup) {
    if (*cup >= CUSTOM_BASE)
        MAIN_FN(void, FN_TROPHY_SETINVALID, void *)(icon);
    else
        MAIN_FN(void, FN_TROPHY_SETCUP, void *, int *, int *)(icon, engine, cup_copy);
}

// ---- names during a CTGP series ----
// Entry hook on the message lookup. While a CTGP series runs, the host cup's
// and host courses' names are replaced by the CTGP ones wherever the game asks
// for them (intro banner, results, pause menu). Returns 0 to use the real text.
#define CUP_MESSAGE_TABLE 0xF26C44   /* cup id -> cup name message id */

const void *message_override(u32 message_id) {
    struct RaceRoutes routes = race_routes();
    if (routes.cup < 0)
        return 0;
    if (message_id == *(u32 *)(main_base() + CUP_MESSAGE_TABLE))   // Mushroom Cup
        return CUP_NAMES[routes.cup];
    char *common = common_info();
    if (!common)
        return 0;
    const struct CourseInfo *hosts = (const struct CourseInfo *)common;
    for (int i = 0; i < 4; i++)
        if ((u32)hosts[i].name_msg == message_id && routes.courses[i] >= 0)
            return COURSE_NAMES[(int)routes.courses[i]];
    return 0;
}

// ---- input ----
// Trigger bits 11/12 are the two shoulder buttons the stock page uses to flip
// to the Booster page. On the retail page they now slide the grid instead.
u32 on_input(void *page, void *controller) {
    u32 trigger = *(u32 *)((char *)controller + 0x10);
    int mode = ctgp_page_mode(page);
    if (!mode)
        return trigger;
    // The icon animation re-applies its own texture after setCup; put the CTGP
    // icons back every frame the page runs.
    for (int i = 0; i < 12; i++) {
        void *button = *(void **)((char *)page + 0x4C0 + 8 * i);
        int cup = button ? *(int *)((char *)button + 0x3D0) : 0;
        if (cup >= CUSTOM_BASE && cup < CUSTOM_BASE + CUSTOM_CUPS)
            show_cup_icon(button, cup - CUSTOM_BASE);
    }
    int state = *(int *)((char *)page + 0x124);
    update_navigation_hints(page, state);
    // X flips between the retail/CTGP grid and the Booster page, which is what
    // the stock shoulder buttons did (state 0 = grid, state 1 = Booster page).
    if ((state == 0 || state == 1) && (trigger & X_BUTTON))
        return (trigger & ~(0x1800u | X_BUTTON)) | 0x1000;
    if (state != 0 || !(trigger & 0x1800)) {
        update_edges(page, mode, state == 0);
        return trigger;
    }
    g_column = (g_column + ((trigger & 0x1000) ? 1 : COLUMNS - 1)) % COLUMNS;
    MAIN_FN(void, FN_UPDATECUPUI, void *, int)(page, 1);
    update_edges(page, mode, 1);
    return trigger & ~0x1800u;
}

// ---- file redirection ----
static const char *const HOST_DIR[4] = { "Gu_FirstCircuit", "Gu_WaterPark", "Gu_Cake", "Gu_DossunIseki" };
static const char *const HOST_BGM[4] = { "WU_FIRST_CIRCUIT", "WU_WATER_PARK", "WU_CAKE", "WU_DOSSUN" };
static const char HEX[] = "0123456789ABCDEF";

extern u32 call_slot(void *handle, const char *path, int mode, void *slot);

static const char *after_prefix(const char *path, const char *prefix) {
    while (*prefix)
        if (*path++ != *prefix++)
            return 0;
    return path;
}

static int starts_with(const char *text, const char *prefix) {
    return after_prefix(text, prefix) != 0;
}

static int equals(const char *left, const char *right) {
    const char *end = after_prefix(left, right);
    return end && *end == 0;
}

static char *append(char *out, const char *text) {
    while (*text)
        *out++ = *text++;
    return out;
}

static int stream_path(const char *path, char *out, int size, struct RaceRoutes routes) {
    const char *name = path;
    while (*name && !starts_with(name, "Audio/Resource/Stream/pBGM_"))
        name++;
    const char *stem = after_prefix(name, "Audio/Resource/Stream/pBGM_");
    if (!stem || stem - path > size - 32)
        return 0;
    for (int slot = 0; slot < 4; slot++) {
        const char *suffix = after_prefix(stem, HOST_BGM[slot]);
        if (!suffix || (!equals(suffix, "_N.bfstm") && !equals(suffix, "_F.bfstm")))
            continue;
        int course = routes.courses[slot];
        if (course < 0)
            return 0;
        while (path < stem)
            *out++ = *path++;
        out = append(out, MUSIC_STEMS[course]);
        *append(out, suffix) = 0;
        return 1;
    }
    return 0;
}

#ifdef CTGP_TRACE_AUDIO
static int is_stream(const char *path) {
    for (const char *p = path; *p; p++)
        if (equals(p, ".bfstm"))
            return 1;
    return 0;
}

static void trace_stream(const char *path) {
    char message[320];
    char *end = append(message, "CTGP audio open ");
    const char *input = path;
    while (*input && end < message + sizeof message - 1)
        *end++ = *input++;
    *end++ = '\n';
    register const char *data asm("x0") = message;
    register u64 size asm("x1") = (u64)(end - message);
    asm volatile("svc #0x27" : "+r"(data) : "r"(size) : "memory");
}
#endif

// Replace every occurrence of an assigned host name with its CT_xx.
static int redirect(const char *path, char *out, int size, struct RaceRoutes routes) {
    const char *host = 0;
    int ct = -1;
    for (const char *p = path; *p && !host; p++)
        for (int j = 0; j < 4; j++)
            if (starts_with(p, HOST_DIR[j])) {
                host = HOST_DIR[j];
                ct = routes.courses[j];
                if (ct < 0)
                    return 0;
                break;
            }
    int n = 0;
    if (!host) {
        // Race UI loads the cup badge as UI/cmn/race/ym_CupIconMushroom_*.bntx.
        static const char RETAIL[] = "ym_CupIconMushroom_";
        const char *hit = 0;
        for (const char *p = path; *p && !hit; p++)
            if (starts_with(p, RETAIL))
                hit = p;
        if (!hit || routes.cup < 0)
            return 0;
        for (const char *p = path; p < hit && n < size - 64; p++)
            out[n++] = *p;
        for (const char *p = "ym_CupIcon"; *p; p++)
            out[n++] = *p;
        for (const char *p = CUP_ICON_NAMES[routes.cup]; *p; p++)
            out[n++] = *p;
        for (const char *p = hit + sizeof RETAIL - 2; *p && n < size - 1; p++)
            out[n++] = *p;
        out[n] = 0;
        return 1;
    }
    while (*path && n < size - 8) {
        if (starts_with(path, host)) {
            out[n++] = 'C'; out[n++] = 'T'; out[n++] = '_';
            out[n++] = HEX[(ct >> 4) & 15]; out[n++] = HEX[ct & 15];
            const char *h = host;
            while (*h++) path++;
        } else {
            out[n++] = *path++;
        }
    }
    if (*path)
        return 0;
    out[n] = 0;
    return 1;
}

u32 open_hook(void *handle, const char *path, int mode) {
    void *slot = (void *)(main_base() + GOT_OPENFILE);
    struct RaceRoutes routes = race_routes();
    if (routes.cup >= 0 || routes.courses[0] >= 0 || routes.courses[1] >= 0 ||
        routes.courses[2] >= 0 || routes.courses[3] >= 0) {
        char buffer[512];
        int is_ctgp_stream = stream_path(path, buffer, sizeof buffer, routes);
        if (is_ctgp_stream || redirect(path, buffer, sizeof buffer, routes)) {
            u32 result = call_slot(handle, buffer, mode, slot);
            if (result == 0) {
#ifdef CTGP_TRACE_AUDIO
                if (is_ctgp_stream)
                    trace_stream(buffer);
#endif
                return 0;
            }
        }
    }
    u32 result = call_slot(handle, path, mode, slot);
#ifdef CTGP_TRACE_AUDIO
    if (result == 0 && is_stream(path))
        trace_stream(path);
#endif
    return result;
}
