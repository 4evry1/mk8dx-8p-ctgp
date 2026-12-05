// Call site in CourseButton::setCourse replacing UICourseTex::getTex (x19 = button).
    .hidden shim_gettex
    .text
    .global shim_gettex
shim_gettex:
    mov     x3, x19
    b       tex_hook

// Last getTex call in UICourseTex::load (plain call-through to C).
    .hidden shim_load_tail
    .global shim_load_tail
shim_load_tail:
    b       load_tail

    .hidden shim_origin
    .global shim_origin
shim_origin:
    b       card_origin_text

// Entry hook on the message lookup (w0 = message id). A non-zero result from
// message_override is returned directly; otherwise the real function runs.
    .hidden shim_getmsg
    .global shim_getmsg
shim_getmsg:
    stp     x0, x30, [sp, #-0x10]!
    bl      message_override
    cbnz    x0, 1f
    ldp     x0, x30, [sp], #0x10
    str     x19, [sp, #-0x20]!
    adrp    x16, __module_start
    add     x16, x16, :lo12:__module_start
    ldr     x17, =(0x1A4E000 - 0x8ADB8C)
    sub     x16, x16, x17
    br      x16
1:  ldp     x1, x30, [sp], #0x10
    ret
