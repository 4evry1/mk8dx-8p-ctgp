// Module header for the injected subsdk1. The game's own rtld finds MOD0
// through the word at +4, relocates the module and leaves it mapped.
// Hooks in main reach C code through the fixed branch table at +0x40.

    .hidden __module_start
    .hidden __hook_table
    .hidden __nx_module_object

    .section .text.crt0, "ax"
    .global __module_start
__module_start:
    b       __mod_entry
    .word   __nx_mod0 - __module_start
    .balign 8
__nx_mod0:
    .ascii  "MOD0"
    .word   __dynamic_start__  - __nx_mod0
    .word   __bss_start__      - __nx_mod0
    .word   __bss_end__        - __nx_mod0
    .word   0
    .word   0
    .word   __nx_module_object - __nx_mod0
__mod_entry:
    ret

    // Branch table: slot N lives at module + 0x40 + 4*N. Keep order stable;
    // build.py computes main-side `bl`/`b` targets from the slot number.
    .balign 0x40
    .global __hook_table
__hook_table:
#define SLOT(name) b name
#include "slots.inc"

    .section .bss.module_object, "aw", %nobits
    .balign 16
    .global __nx_module_object
__nx_module_object:
    .space 0x100
