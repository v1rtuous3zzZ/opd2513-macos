// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "art.h"
#define DRAW_PAGES ((1760u*324u*4u+B-1)/B)
static EFI_GRAPHICS_OUTPUT_BLT_PIXEL *raster;

static int fill_screen(u32 x,u32 y,u32 w,u32 h) {
    EFI_GRAPHICS_OUTPUT_BLT_PIXEL bg={25,18,14,0};
    return !EFI_ERROR(gop->Blt(gop,&bg,EfiBltVideoFill,0,0,x,y,w,h,0));
}
static int sprite(u32 id,u32 x,u32 y) {
    if (id>=sizeof(pics)/sizeof(pics[0]) || !raster) return 0;
    const struct picture *p=&pics[id];
    if (p->width>1760 || p->height>324 || p->start>p->end || p->end>sizeof(art_data) ||
        p->end-p->start<384 || (p->end-p->start-384)%3 || x+p->width>3392 || y+p->height>2400) return 0;
    const u8 *palette=art_data+p->start;
    u32 pixels=0, area=p->width*p->height;
    for (u32 i=p->start+384;i<p->end;i+=3) {
        u32 run=art_data[i]|((u32)art_data[i+1]<<8);
        u32 idx=art_data[i+2];
        if (idx>=128 || !run || run>area-pixels) return 0;
        const u8 *c=palette+idx*3;
        EFI_GRAPHICS_OUTPUT_BLT_PIXEL color={c[2],c[1],c[0],0};
        while (run--) raster[pixels++]=color;
    }
    if (pixels!=area) return 0;
    return !EFI_ERROR(gop->Blt(gop,raster,EfiBltBufferToVideo,0,0,x,y,p->width,p->height,p->width*4u));
}
static int draw_choice(unsigned selected) {
    return sprite(selected==SYSTEM_MAC?PIC_mac1:PIC_mac0,816,862) &&
           sprite(selected==SYSTEM_ANDROID?PIC_android1:PIC_android0,816,1238);
}
static int draw_timer(unsigned seconds) {
    if (!seconds || seconds>6) return 0;
    return sprite(PIC_sec1+seconds-1,2464,615);
}
static int draw_menu(unsigned selected,unsigned seconds) {
    return fill_screen(0,0,3392,2400) && sprite(PIC_title,816,596) &&
           draw_choice(selected) && sprite(PIC_help,816,1692) && draw_timer(seconds);
}
static void show_action(u32 label) {
    fill_screen(2464,615,112,112);
    sprite(label,816,1692);
}
