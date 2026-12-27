// SPDX-License-Identifier: BSD-2-Clause-Patent
#include "OpdButtons.h"
#include <cassert>
#include <cstdio>
#include <vector>
using namespace opd;

struct Probe {
    Buttons keys;
    std::vector<uint32_t> events;
    uint64_t ms = 0;
    void hold(uint32_t mask, unsigned duration=60) {
        for (unsigned i=0; i<duration; i+=10, ms+=10)
            keys.sample(mask,ms,[this](uint32_t e){events.push_back(e);});
    }
    void check(std::vector<uint32_t> expected) {
        hold(0);
        assert(!keys.active() && events==expected);
    }
};

int main(){
    { Probe p; p.hold(Down); p.hold(Down|Up); p.hold(Up); p.check({Accessibility}); }
    { Probe p; p.hold(Down); p.hold(Down|Up,1800); p.hold(Down); p.hold(Down|Up); p.check({Accessibility}); }
    { Probe p; p.hold(Down); p.hold(Down|Up); p.hold(0); p.hold(Down); p.hold(Down|Up); p.check({Accessibility,Accessibility}); }
    { Probe p; p.hold(Up); p.hold(Up|Down); p.hold(Down); p.hold(Up|Down); p.check({Accessibility}); }
    { Probe p; p.hold(Up|Down); p.hold(Down); p.check({Accessibility}); }
    { Probe p; p.hold(Down,20); p.hold(Down|Up); p.check({Accessibility}); }
    { Probe p; p.hold(Down|Up,1400); p.hold(Down); p.hold(Down|Up); p.check({Accessibility}); }
    { Probe p; p.keys.woke(); p.hold(Down|Up); p.hold(0); p.hold(Down|Up); p.check({Accessibility}); }
    { Probe p; p.hold(Down|Up,20); p.check({}); }
    { Probe p; p.hold(Down); p.hold(0); p.hold(Up); p.check({Down,0,Up,0}); }
    { Probe p; p.hold(Down,20); p.check({}); }
    { Probe p; p.hold(Down); p.hold(Down|Up,20); p.hold(Down); p.check({Down,0}); }
    { Probe p; p.hold(Down,900); p.hold(Down|Up); p.check({Down,0,Accessibility}); }
    for (unsigned v : {Up,Down}) {
        Probe p; p.hold(v); p.check({v,0});
        Probe q; q.hold(v,1800); q.check({v,0});
    }
    { Probe p; p.hold(Power); p.check({Display}); }
    { Probe p; p.hold(Power,1600); p.check({}); }
    { Probe p; p.hold(Power); p.hold(Power|Up); p.hold(Up); p.check({Lock}); }
    { Probe p; p.hold(Power); p.hold(Power|Down); p.check({}); }
    { Probe p; p.hold(Power|Up|Down); p.hold(Up|Down); p.check({}); }
    { Probe p; p.hold(Up); p.hold(Up|Power); p.check({}); }
    { Probe p; p.keys.woke(); p.hold(Power,450); p.hold(0); p.hold(Power); p.check({Display}); }
    { Probe p; p.hold(Power); p.keys.woke(); p.hold(Power|Up); p.hold(Up); p.check({}); }
    { Probe p; p.hold(Down,500); p.keys.woke(); p.hold(0); p.hold(Down); p.hold(Down|Up); p.check({Down,0,Accessibility}); }
    { Probe p; p.keys.woke(); p.hold(0); p.hold(Power); p.hold(Power|Up); p.check({Lock}); }
    for (unsigned gap : {10u, 20u, 30u}) {
        Probe p; p.keys.woke(); p.hold(Power); p.hold(0, gap);
        p.hold(Power, 100); p.hold(0); p.hold(Power); p.check({Display});
        Probe q; q.keys.woke(); q.hold(0, gap); q.hold(Power); q.hold(Power|Up);
        q.hold(0); q.hold(Power); q.hold(Power|Up); q.check({Lock});
    }
    { Probe p; p.keys.woke(); p.hold(0,30); p.keys.woke(); p.hold(0,20); p.hold(Power); p.check({}); }
    assert(accessibilityMenu.id==1 && accessibilityMenu.modifiers==12 && accessibilityMenu.keys[0]==62);
    assert(lockScreen.id==1 && lockScreen.modifiers==9 && lockScreen.keys[0]==20);
    assert(releaseShortcut.id==1 && !releaseShortcut.modifiers && !releaseShortcut.reserved);
    for (unsigned i=0;i<6;i++) {
        assert(!releaseShortcut.keys[i]);
        if (i) assert(!accessibilityMenu.keys[i] && !lockScreen.keys[i]);
    }
    std::puts("Input sequences including wake bounce and accessibility, lock and release reports passed");
}
