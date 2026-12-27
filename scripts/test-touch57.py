"""Replay the patched touch worker's sleep and wake path without a device."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile


source = (Path(sys.argv[1]) / 'package/touch/IcelandTouchProbe.cpp').read_text()
start = source.index('    for (;;) {', source.index('__atomic_store_n(&gTouchWorkerReady, 1u'))
end = source.index('        uint32_t irqLevel =', start)
verify = source[source.index('        const bool verified =', source.index('int fiRc =')):source.index('        iceland_power_log("iceland-touch: %s FW reload')]
code = r"""
#include <cassert>
#include <cstdint>
#include <cstring>
#include <initializer_list>
#include <vector>

bool accept(int fiRc, unsigned pid) {
    struct Id { unsigned pid; } wi{pid}, info{17};
""" + verify + r"""
    assert(info.pid == (verified ? pid : 17u));
    return verified;
}

// Simulated milliseconds count only time outside the paused state.
void replay(unsigned successOn, unsigned sleepAtMs, unsigned sleepOnAttempt,
            std::initializer_list<unsigned> expected) {
    volatile uint32_t gTouchAsleep = 1, gTouchPaused = 0;
    unsigned elapsed = 0, pauses = 0;
    std::vector<unsigned> attempts;
    auto IOSleep = [&](unsigned ms) {
        if (gTouchPaused) {
            assert(gTouchAsleep && ms == 25);
            ++pauses;
            gTouchAsleep = 0;  // next wake
            return;
        }
        assert(!gTouchAsleep);
        assert(ms > 0 && ms <= 20);
        elapsed += ms;
        if (elapsed == sleepAtMs) gTouchAsleep = 1;
    };
    auto recoverTouch = [&](const char *why, bool forceReload) {
        assert(!gTouchPaused && !gTouchAsleep && forceReload && !std::strcmp(why, "wake"));
        attempts.push_back(elapsed);
        if (attempts.size() == sleepOnAttempt) gTouchAsleep = 1;
        return attempts.size() == successOn;
    };
    unsigned prevCount = 0, lastPubCnt = 1, lastPubUs = 1, consecErrs = 1, wakeEvents = 1;
    int fingers = 0, rotMode = 0, flipMask = 0, tnoise = 0;
    auto publishFingers = [](auto...) { assert(false); };
    auto iceland_tnoise_reset = [](int *) {};
""" + source[start:end] + r"""
        break;  // the next operation would poll live coordinates
    }
    assert(!gTouchAsleep && !gTouchPaused);
    assert(!lastPubCnt && !lastPubUs && !consecErrs && !wakeEvents);
    assert(pauses == (sleepAtMs || sleepOnAttempt ? 2u : 1u));
    assert(attempts == std::vector<unsigned>(expected));
    assert(elapsed == attempts.back());  // no delay after the final attempt
}

int main() {
    assert(accept(0, 0x3653) && !accept(1, 0x3653) && !accept(0, 0) && !accept(0, 0xffff));
    replay(1, 20, 0, {100});
    replay(2, 120, 0, {80, 200});
    replay(1, 0, 0, {80});
    replay(2, 0, 0, {80, 230});
    replay(3, 0, 0, {80, 230, 380});
    replay(1, 80, 0, {160});       // suspend during panel settling
    replay(2, 230, 0, {80, 310});  // suspend during retry delay
    replay(2, 0, 1, {80, 160});    // suspend during a failed recovery
    replay(0, 0, 0, {80, 230, 380});
}
"""
with tempfile.TemporaryDirectory() as tmp:
    binary = Path(tmp) / 'touch57'
    subprocess.run([os.environ.get('CXX', 'c++'), '-std=c++17', '-Wall', '-Wextra', '-Werror',
                    '-O2', '-x', 'c++', '-', '-o', binary], input=code, text=True, check=True)
    subprocess.run([binary], check=True, timeout=5)
print('PASS: touch wake timing, bounded retries and suspension during recovery')
