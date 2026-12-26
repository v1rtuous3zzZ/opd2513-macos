// SPDX-License-Identifier: BSD-2-Clause-Patent
// Standalone state machine, shared by the host tests and the ARM64 picker.
enum { SYSTEM_MAC, SYSTEM_ANDROID };
enum { KEY_UP=1, KEY_DOWN=2, KEY_OK=4, KEY_MAC=8, KEY_ANDROID=16 };
enum { MENU_MS=6000, SELECT_MS=4500, DEBOUNCE_MS=48, RELEASE_MS=180 };

struct picker {
    unsigned selection, deadline;
    unsigned last, since, stable;
    int armed;
};
static void picker_init(struct picker *p, unsigned start) {
    p->selection=SYSTEM_MAC;
    p->deadline=start+MENU_MS;
    p->last=p->stable=p->armed=0;
    p->since=start;
}
// Time values are relative to entering this menu, in milliseconds.
static unsigned picker_edge(struct picker *p, unsigned keys, unsigned now) {
    if (keys!=p->last) {p->last=keys; p->since=now;}
    if (now-p->since<DEBOUNCE_MS) return 0;
    if (!p->armed) {
        if (!keys && now-p->since>=RELEASE_MS) p->armed=1;
        return 0;
    }
    if (keys==p->stable) return 0;
    unsigned before=p->stable;
    p->stable=keys;
    if (!keys) return 0;
    if (before || (keys & (keys-1))) return 0;
    return keys;
}
static int picker_step(struct picker *p,unsigned event,unsigned now) {
    if (event==KEY_OK) return 1;
    if (event==KEY_DOWN || event==KEY_UP || event==KEY_MAC || event==KEY_ANDROID) {
        unsigned target=(event==KEY_ANDROID || event==KEY_DOWN)?SYSTEM_ANDROID:SYSTEM_MAC;
        if (p->selection!=target) {
            p->selection=target;
            p->deadline=now+SELECT_MS;
        }
    }
    return now>=p->deadline;
}
static unsigned seconds_left(const struct picker *p, unsigned now) {
    return now>=p->deadline ? 0 : (p->deadline-now+999u)/1000u;
}
