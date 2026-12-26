// SPDX-License-Identifier: BSD-2-Clause-Patent
// RAM boot only. Android requires a reset into an untouched stock slot.
#include "picker.h"
#include "buttons.h"
#include "screen.h"
static struct picker menu;
static struct button_pair keys;
static EFI_SIMPLE_TEXT_INPUT_PROTOCOL *input;
static u64 start_ticks, ticks_per_ms;
static unsigned next_poll, shown;
static int physical, chosen;
static u64 timer_ticks(void) {
    u64 t;
    __asm__ volatile("isb; mrs %0,cntpct_el0":"=r"(t));
    return t;
}
static int menu_open(EFI_SIMPLE_TEXT_INPUT_PROTOCOL *in) {
    u64 hz;
    __asm__ volatile("mrs %0,cntfrq_el0":"=r"(hz));
    if (hz<1000 || hz>1000000000ULL) return 0;
    ticks_per_ms=hz/1000;
    input=in;
    picker_init(&menu,0);
    shown=seconds_left(&menu,0);
    if (!draw_menu(menu.selection,shown)) return 0;
    physical=buttons_open(&keys);
    for (unsigned i=0;i<12 && keyboard(input);i++) {}
    start_ticks=timer_ticks();
    return 1;
}
static int menu_update(unsigned elapsed,unsigned action) {
    unsigned old=menu.selection;
    chosen=picker_step(&menu,action,elapsed) || elapsed>=20000;
    if (menu.selection!=old && !draw_choice(menu.selection)) return 0;
    if (chosen) {
        show_action(menu.selection==SYSTEM_MAC?PIC_mac_start:PIC_android_start);
        return menu.selection==SYSTEM_MAC;
    }
    unsigned left=seconds_left(&menu,elapsed);
    if (left!=shown && !draw_timer(left)) return 0;
    shown=left;
    return 1;
}
static int continue_verify(void) {
    if (chosen) return menu.selection==SYSTEM_MAC;
    u64 delta=timer_ticks()-start_ticks;
    if (delta<next_poll*ticks_per_ms) return 1;
    unsigned elapsed=(unsigned)(delta/ticks_per_ms),action=0,raw=0;
    next_poll=elapsed+16;
    if (physical) {
        physical=sample_buttons(&keys,&raw);
        if (physical) action=picker_edge(&menu,raw,elapsed);
    }
    unsigned key=keyboard(input);
    if (!action && elapsed>=300 && (!physical || (menu.armed && !raw && !menu.stable)))
        action=key;
    return menu_update(elapsed,action);
}


static int choose_ram_os(EFI_SYSTEM_TABLE *st) {
    EFI_PHYSICAL_ADDRESS work=0;
    if (!on_iceland() || !gop->Blt || !reset_available()) return -1;
    if (EFI_ERROR(bs->AllocatePages(AllocateAnyPages,EfiLoaderData,DRAW_PAGES,&work))) return -1;
    raster=(EFI_GRAPHICS_OUTPUT_BLT_PIXEL *)(UINTN)work;
    int ok=menu_open(st->ConIn);
    for (unsigned n=0; ok && !chosen && n<2600; ++n) {
        bs->Stall(8000);
        ok=continue_verify();
    }
    raster=NULL;
    bs->FreePages(work,DRAW_PAGES);
    if (chosen && menu.selection==SYSTEM_ANDROID) {
        bs->Stall(1200000);
        reset_iceland();
        return -1;
    }
    return ok && chosen && menu.selection==SYSTEM_MAC ? 1 : -1;
}
