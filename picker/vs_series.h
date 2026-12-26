#ifndef VS_SERIES_H
#define VS_SERIES_H

// A series has at most 96 races, even when more courses are eligible.
enum { MAX_RACES = 96, CUSTOM_COURSES = 64 };
typedef unsigned int (*RandomWord)(void *);

typedef unsigned char CoursePool[MAX_RACES + CUSTOM_COURSES];

static inline int pool_size(int eligible, int races) {
    if (eligible < 1 || eligible > MAX_RACES || races < 1 || races > MAX_RACES ||
        races > eligible + CUSTOM_COURSES)
        return 0;
    return eligible + CUSTOM_COURSES;
}

// Keep the game's unlocked order, then all CTGP courses in picker order.
static inline int ordered_courses(CoursePool order, int eligible, int races, int first) {
    int total = pool_size(eligible, races);
    if (first < 0 || first >= total)
        return 0;
    for (int i = 0; i < races; i++) {
        order[i] = first;
        if (++first == total)
            first = 0;
    }
    return 1;
}

static inline int init_pool(CoursePool pool, int eligible, int races) {
    int remaining = pool_size(eligible, races);
    for (int i = 0; i < remaining; i++)
        pool[i] = i;
    return remaining;
}

// Partial Fisher-Yates on logical identities. Draw at most the validated race count.
static inline int take_course(CoursePool pool, int *remaining, unsigned int word) {
    int pick = ((unsigned long long)word * *remaining) >> 32;
    int course = pool[pick];
    pool[pick] = pool[--*remaining];
    return course;
}

#endif
