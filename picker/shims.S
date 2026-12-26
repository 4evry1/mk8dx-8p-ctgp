// Register glue between patched instructions in main and the C hooks.
// Main is mapped MAIN_DELTA bytes below this module.

#define MAIN_DELTA 0x1A4E000

    .hidden __module_start
    .hidden shim_isdlc
    .hidden shim_setcup_grid
    .hidden shim_title
    .hidden shim_setcourse
    .hidden shim_trophy
    .hidden shim_setnext_entry
    .hidden shim_advance_vs_race
    .hidden shim_input
    .hidden shim_open
    .hidden shim_navigation_layout
    .hidden shim_lap_board
    .hidden call_slot

// Jump to main+off (x16/x17 are scratch).
.macro MAIN_JUMP off
    adrp    x16, __module_start
    add     x16, x16, :lo12:__module_start
    ldr     x17, =(MAIN_DELTA - \off)
    sub     x16, x16, x17
    br      x16
.endm

    .text

// Entry hook, Page_CourseBase::isDLC(ECup const&) -> DLCState via x8.
// Custom cups (id >= 0x100) are always "Unlocked" (5).
    .global shim_isdlc
shim_isdlc:
    ldr     w16, [x0]
    cmp     w16, #0x100
    b.lt    1f
    mov     w16, #5
    str     w16, [x8]
    ret
1:  sub     sp, sp, #0x50
    MAIN_JUMP 0x494E48

// Call site in updateCupUI's 12-button loop (x19 = page, x22 = button index).
    .global shim_setcup_grid
shim_setcup_grid:
    mov     x3, x19
    mov     x4, x22
    b       grid_setcup

// Call site in changeCup_ replacing getMessage2(id) for the cup title (x19 = &cup).
    .global shim_title
shim_title:
    mov     x1, x19
    b       title_text

// Four call sites in changeCup_ replacing CourseButton::setCourse (x19 = &cup).
    .global shim_setcourse
shim_setcourse:
    mov     x2, x19
    b       course_set

// Call site in changeCup_ replacing Control_TrophyIcon::setCup (x19 = &cup).
    .global shim_trophy
shim_trophy:
    mov     x3, x19
    b       trophy_set

// Both race-advance paths store the new index with the same registers.
// Neither path uses caller-saved registers after the store.
    .global shim_advance_vs_race
shim_advance_vs_race:
    str     w9, [x8, #0x1a44]
    mov     w0, w9
    b       advance_vs_race

// Entry hook, ui::SetNextCourse(CourseInfo const&).
    .global shim_setnext_entry
shim_setnext_entry:
    stp     x0, x30, [sp, #-0x10]!
    mov     x1, x30                 // caller's return address tells the flows apart
    bl      setnext_entry
    ldp     x0, x30, [sp], #0x10
    sub     sp, sp, #0x40
    MAIN_JUMP 0x41FE68

// Replaces `ldr w20, [x0, #0x10]` in Page_CourseBase::onUpdateRun_
// (x19 = page, x0 = controller). Everything but w20 is preserved.
    .global shim_input
shim_input:
    stp     x0, x1, [sp, #-0xA0]!
    stp     x2, x3, [sp, #0x10]
    stp     x4, x5, [sp, #0x20]
    stp     x6, x7, [sp, #0x30]
    stp     x8, x9, [sp, #0x40]
    stp     x10, x11, [sp, #0x50]
    stp     x12, x13, [sp, #0x60]
    stp     x14, x15, [sp, #0x70]
    stp     x16, x17, [sp, #0x80]
    stp     x18, x30, [sp, #0x90]
    mov     x1, x0
    mov     x0, x19
    bl      on_input
    mov     w20, w0
    ldp     x18, x30, [sp, #0x90]
    ldp     x16, x17, [sp, #0x80]
    ldp     x14, x15, [sp, #0x70]
    ldp     x12, x13, [sp, #0x60]
    ldp     x10, x11, [sp, #0x50]
    ldp     x8, x9, [sp, #0x40]
    ldp     x6, x7, [sp, #0x30]
    ldp     x4, x5, [sp, #0x20]
    ldp     x2, x3, [sp, #0x10]
    ldp     x0, x1, [sp], #0xA0
    ret

// 4.0.1 main+0x10FAEC replaces b.ne after cmp w8,#3. Seven laps
// already took the stock branch. Keep the three-lap conversion intact.
    .global shim_lap_board
shim_lap_board:
    b.ne    1f
    MAIN_JUMP 0x10FAF0
1:
    stp     x2, x30, [sp, #-0x10]!  // preserve animation binding and LR
    mov     w0, w8                  // race lap count
    mov     w1, w9                  // board index, zero when entering lap two
    bl      extra_lap_frame
    ldp     x2, x30, [sp], #0x10
    tbnz    w0, #31, 2f
    scvtf   s1, w0
    MAIN_JUMP 0x10FB00              // set the selected animation frame
2:
    MAIN_JUMP 0x10FB10              // stock fallback skips the frame update

// main's PLT stub for nn::fs::OpenFile now branches here.
    .global shim_open
shim_open:
    b       open_hook

// Entry to the stock BFLYT builder. Only its layout argument (x3) changes.
    .global shim_navigation_layout
shim_navigation_layout:
    stp     x0, x1, [sp, #-0x50]!
    stp     x2, x18, [sp, #0x10]
    stp     x4, x5, [sp, #0x20]
    stp     x6, x7, [sp, #0x30]
    stp     x8, x30, [sp, #0x40]
    mov     x0, x3
    bl      navigation_layout
    mov     x3, x0
    ldp     x8, x30, [sp, #0x40]
    ldp     x6, x7, [sp, #0x30]
    ldp     x4, x5, [sp, #0x20]
    ldp     x2, x18, [sp, #0x10]
    ldp     x0, x1, [sp], #0x50
    stp     x28, x27, [sp, #-0x60]!
    MAIN_JUMP 0x5908AC

// call_slot(a0, a1, a2, slot): what a PLT stub does, for an arbitrary GOT slot.
    .global call_slot
call_slot:
    mov     x16, x3
    ldr     x17, [x16]
    br      x17
