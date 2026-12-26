// SPDX-License-Identifier: BSD-2-Clause-Patent
// OPD2513 SM8850P geometry and PON/GPIO identity follow IcelandButtonsProbe.cpp.
// Only use the observer's *read* command. No interrupt or PMIC configuration.
struct button_pair {u64 pon,down;};
static u32 read_word(u64 address) {
    return *(volatile u32 *)(UINTN)address;
}
static int device_page(u64 address,int write) {
    u64 info;
    if (write) __asm__ volatile("at s1e1w,%0\nisb"::"r"(address):"memory");
    else __asm__ volatile("at s1e1r,%0\nisb"::"r"(address):"memory");
    __asm__ volatile("mrs %0,par_el1":"=r"(info));
    return !(info&1) && (info>>56)<16 &&
        (info&0x000ffffffffff000ULL)==(address&~4095ULL);
}
static int observer(u64 channel,u32 reg,u8 *value) {
    if (!channel || (reg!=4 && reg!=5 && reg!=16)) return 0;
    *(volatile u32 *)(UINTN)channel=(1u<<27)|(reg<<4);
    __asm__ volatile("dsb sy":::"memory");
    for (u32 i=0;i<20000;i++) {
        u32 status=read_word(channel+8);
        if (status&1) {
            if (status&14) return 0;
            *value=(u8)read_word(channel+24);
            return 1;
        }
    }
    return 0;
}
static int buttons_open(struct button_pair *keys) {
    const u64 core=0xc400000, map=0xc403000, owner=0xc42a000, obs=0xc4c0000;
    if (!device_page(core,0) || (read_word(core)>>28)!=8) return 0;
    u32 count=read_word(core+4)&0x1fff;
    if (!count || count>8192) return 0;
    for (u32 i=0;i<count;++i) {
        if (!(i%1024) && (!device_page(map+i*4,0) || !device_page(owner+i*4,0))) return 0;
        u32 id=read_word(map+i*4);
        if (!(id&0x80000000u) || (read_word(owner+i*4)&7)) continue;
        if ((id&0x1fff)==0x13) keys->pon=obs+i*32;
        if ((id&0x1fff)==0x18d) keys->down=obs+i*32;
    }
    u8 type,sub,gpio;
    return keys->pon && keys->down && device_page(keys->pon,1) && device_page(keys->down,1) &&
        observer(keys->pon,4,&type) && type==1 && observer(keys->pon,5,&sub) && sub==9 &&
        observer(keys->down,4,&gpio) && gpio==0x10;
}
static int sample_buttons(const struct button_pair *keys,unsigned *event) {
    u8 pon,down;
    if (!observer(keys->pon,16,&pon) || !observer(keys->down,16,&down)) return 0;
    *event=((pon&0x80)?KEY_OK:0) | ((pon&0x40)?KEY_UP:0) | ((down&1)?0:KEY_DOWN);
    return 1;
}
static unsigned keyboard(EFI_SIMPLE_TEXT_INPUT_PROTOCOL *in) {
    EFI_INPUT_KEY key;
    if (!in || !in->ReadKeyStroke || EFI_ERROR(in->ReadKeyStroke(in,&key))) return 0;
    if (key.ScanCode==SCAN_UP || key.UnicodeChar=='1') return KEY_UP;
    if (key.ScanCode==SCAN_DOWN || key.UnicodeChar=='2') return KEY_DOWN;
    if (key.UnicodeChar==13 || key.UnicodeChar==' ' || key.ScanCode==SCAN_ESC) return KEY_OK;
    return 0;
}
