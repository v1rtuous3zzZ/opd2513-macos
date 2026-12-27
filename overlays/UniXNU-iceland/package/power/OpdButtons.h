// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include <stdint.h>

// OPD2513 reports. Only the low three key bits are HID consumer usages.
// Timing follows ErhaiButtons/Buttons.h and PowerKey.h (SM8750).
namespace opd {
enum : uint32_t {
    Power = 2, Up = 4, Down = 8,
    Accessibility = 16, Display = 32, Lock = 64,
    PollMs = 10, DebounceMs = 32, VolumeDelayMs = 250, LongPressMs = 1500
};

// Report ID 1 on NativeHidInput is a six-key boot keyboard. A zeroed
// report with the same ID releases both the usage and all modifiers.
struct ShortcutReport {
    uint8_t id, modifiers, reserved, keys[6];
};
static_assert(sizeof(ShortcutReport)==9, "unexpected HID report size");
constexpr ShortcutReport accessibilityMenu = {1, 0x0c, 0, {0x3e}}; // Option + Command + F5
constexpr ShortcutReport lockScreen = {1, 0x09, 0, {0x14}}; // Control + Command + Q
constexpr ShortcutReport releaseShortcut = {1, 0, 0, {}};

class Buttons {
    uint32_t candidate = 0, stable = 0, first = 0, sent = 0;
    uint64_t changed = 0, began = 0;
    bool consumed = false, wakePress = false, releasingWake = false;

public:
    bool active() const { return candidate || stable || wakePress; }
    void woke() { wakePress = true; releasingWake = false; }

    template<class Send>
    void sample(uint32_t raw, uint64_t now, Send send) {
        // Discard the wake chord through release. A held volume key
        // may already have started repeating before suspend.
        if (wakePress) {
            if (sent) send(0);
            candidate = stable = first = sent = 0;
            consumed = false;
            // A single open sample can be contact bounce, including the
            // first sample after the IRQ. Require a stable all-up interval.
            if (raw) {
                releasingWake = false;
            } else if (!releasingWake) {
                releasingWake = true;
                changed = now;
            } else if (now - changed >= DebounceMs) {
                wakePress = releasingWake = false;
            }
            return;
        }
        if (candidate != raw) {
            candidate = raw;
            changed = now;
        }
        if (candidate != stable && now - changed >= DebounceMs) {
            const uint32_t prev = stable;
            stable = candidate;
            const bool wasHeld = sent != 0;
            if (sent) { send(0); sent = 0; }
            if (!stable) {
                if (!consumed && !wasHeld) {
                    if (first == Power && changed - began < LongPressMs) send(Display);
                    if (first == Down || first == Up) { send(first); send(0); }
                }
                first = 0;
                consumed = false;
                return;
            }
            if (!prev) {
                first = stable;
                began = changed;
                // Both volume buttons may settle inside the same debounce window.
                consumed = first != Power && first != Up && first != Down;
                if (first == (Down | Up)) send(Accessibility);
            } else if (!consumed) {
                // Latch every overlap, including an ambiguous power chord,
                // until all keys are up. Never interpret a release as a new press.
                consumed = true;
                if ((first == Down || first == Up) && prev == first && stable == (Down | Up))
                    send(Accessibility);
                if (first == Power && prev == Power && stable == (Power | Up) &&
                    changed - began < LongPressMs) send(Lock);
            }
        }
        // Preserve ordinary taps and volume autorepeat. Releasing a held volume
        // must send only its key-up, even if it was followed by a chord.
        if (candidate == stable && stable && !sent && !consumed && stable == first &&
            (first == Up || first == Down) && now - began >= VolumeDelayMs) {
            sent = first;
            send(first);
        }
    }
};
} // namespace opd
