#include "picker.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    struct picker p;
    picker_init(&p,0);
    assert(seconds_left(&p,0)==6 && seconds_left(&p,999)==6 && seconds_left(&p,1000)==5);
    assert(!picker_step(&p,0,5999) && picker_step(&p,0,6000) && p.selection==SYSTEM_MAC);
    picker_init(&p,0);
    for (unsigned t=0;t<1500;t+=20) assert(!picker_edge(&p,KEY_DOWN,t));
    assert(!picker_edge(&p,0,1500) && !picker_edge(&p,0,1700) && p.armed);
    assert(!picker_edge(&p,KEY_DOWN,1710) && !picker_edge(&p,0,1730));
    assert(!picker_edge(&p,KEY_DOWN,1800) && picker_edge(&p,KEY_DOWN,1860)==KEY_DOWN);
    assert(!picker_step(&p,KEY_DOWN,1860) && p.selection==SYSTEM_ANDROID);
    assert(!picker_edge(&p,KEY_DOWN,2600));
    assert(!picker_edge(&p,KEY_OK|KEY_DOWN,2690) && !picker_edge(&p,KEY_OK|KEY_DOWN,2800));
    assert(!picker_edge(&p,0,3000) && !picker_edge(&p,0,3100));
    assert(!picker_edge(&p,KEY_OK,3110) && picker_edge(&p,KEY_OK,3170)==KEY_OK);
    assert(picker_step(&p,KEY_OK,3170) && p.selection==SYSTEM_ANDROID);
    picker_init(&p,0);
    assert(!picker_step(&p,KEY_DOWN,3000) && !picker_step(&p,KEY_UP,4000));
    assert(p.selection==SYSTEM_MAC && !picker_step(&p,0,8499) && picker_step(&p,0,8500));
    picker_init(&p,0);
    for (unsigned t=0;t<4500;t+=20) assert(!picker_step(&p,KEY_DOWN,t));
    assert(picker_step(&p,KEY_DOWN,4500));
    puts("Picker defaults, keys, held-key suppression, chords and timeout passed.");
}
