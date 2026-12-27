"""Replay the patched Iceland power requests and Ath12kWifi worker without hardware."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def span(text, start, end):
    pos = text.index(start)
    return text[pos:text.index(end, pos)]


board = Path(sys.argv[1])
ath = Path(sys.argv[2]) if len(sys.argv) > 2 else board.parent / 'UniXNU-sheng/drivers/Ath12kWifi'
wifi = (board / 'package/wifi/IcelandWifiNet.cpp').read_text()
runtime = (board / 'package/wifi/IcelandWifiRuntime.cpp').read_text()
station = (ath / 'src/nw_mainline.c').read_text()

code = r"""
#include <cassert>
#include <cerrno>
#include <cstring>
#include "nw_abi.h"

// Only the hardware operation and notifications are stubbed. Power requests,
// station state transitions and revision checks come from the actual driver.
struct nw_wifi_stats nw_wifi_stats{};
nw_wifi_status status{};
struct { unsigned operation; } ui;
struct { bool pending, enabled; unsigned revision; } radio;
bool scan_waiting, scan_ack_pending, join_waiting, failPower;
unsigned epoch, boundary_lock;
void lx_shared_spin_lock(unsigned *p) { assert(!*p); *p = 1; }
void lx_shared_spin_unlock(unsigned *p) { assert(*p); *p = 0; }
void memzero_explicit(void *p, size_t n) { memset(p, 0, n); }
using u8 = uint8_t;
enum { NW_CONTROL_DISCONNECT_REQUEST = 1, NW_CONTROL_POWER_REQUEST, NW_CONTROL_ATTR_OPERSTATE };
struct nw_control_builder {};
int nw_cfg80211_event_begin(...) { return 1; }
int nw_control_put_u32(...) { return 0; }
void nw_cfg80211_event_send(...) {}
void lx_log(...) {}
int nw_cfg80211_set_power(int) { assert(!boundary_lock); return failPower ? -EIO : 0; }
""" + span(station, 'static void clear_connection(', 'static void event(') + span(
    station, 'void nw_wifi_disconnect(', 'int nw_wifi_bss_count(') + span(
    station, 'void nw_wifi_status_get(', 'void nw_mainline_rate_update(') + r"""
void worker() {
""" + span(station, '  bool power_pending, power_enabled;', '  struct ui_request pending;') + r"""
}

volatile uint32_t native_wifi_stats[29] = {20}, gWifiInReset;
""" + span(runtime, 'extern "C" bool opd_wifi_radio_ready(', 'extern "C" uint32_t opd_wifi_msi_count(') + r"""
bool gPower = true, gSleepRadioOff, gUserJoin, gLinkSuppressed;
unsigned gScanning, gAir, gCachedScan, elapsed, closeAfter = 30, events, available, wakes;
uint64_t nowMs = 5000;
uint64_t continuous_ms() { return nowMs; }
constexpr int kPower = 19, kEvPowerChanged = 1;
int copy_in(unsigned rq, uint32_t *in, size_t) { in[2] = rq; return 0; }
void post_event(int ev, void*, int) { assert(ev == kEvPowerChanged); ++events; }
void post_driver_available(bool on) { assert(on == gPower); ++available; }
void sheng_wifi_wake() { ++wakes; }
void disconnect_user() { gLinkSuppressed = true; nw_wifi_disconnect(); }
void log(int, const char*, ...) {}
void thread_call_cancel(unsigned) {}
void PE_parse_boot_argn(const char*, uint32_t*, size_t) {}
unsigned refreshes = 0;
void refresh() { ++refreshes; }
void (*iceland_wifi_runtime_wake)() = refresh;
void IOSleep(unsigned ms) {
    assert(ms == 10 && !boundary_lock && radio.pending && !radio.enabled);
    elapsed += ms;
    assert(elapsed <= 2000);
    if (elapsed >= closeAfter) worker();
}
int setPower(unsigned rq) {
    switch (kPower) {
""" + span(wifi, '    case kPower: { uint32_t in[6];', '    case kScanReq:') + r"""
    }
    return EINVAL;
}
""" + span(wifi, 'struct RadioEvents {', 'int gAssocResult') + wifi[
    wifi.index('extern "C" void iceland_wifi_net_sleep(bool asleep) {'):] + r"""

void expectOnRequest() {
    unsigned rev = radio.revision;
    assert(setPower(1) == 0 && radio.pending && radio.enabled && radio.revision == rev + 1);
    worker();
}

int main(int argc, char **) {
    radio.enabled = true;
    status.state = NW_STA_UP;
    if (argc > 1) {
        // The first persisted OFF must leave a live link alone. The next OFF is real.
        assert(!setPower(0) && gPower && !radio.pending && status.state == NW_STA_UP);
        assert(!setPower(0) && !gPower && radio.pending && !radio.enabled);
        return 0;
    }
    for (unsigned state = NW_STA_IDLE; state <= NW_STA_UP; ++state) {
        status.state = state;
        status.freq_mhz = 5180;
        scan_waiting = state == NW_STA_IDLE || state == NW_STA_SCANNING;
        join_waiting = state >= NW_STA_AUTH && state < NW_STA_UP;
        ui.operation = scan_waiting || join_waiting ? 42 : 0;
        unsigned before = events;
        assert(!setPower(1));
        assert(!radio.pending && !epoch && !wakes && status.state == state && status.freq_mhz == 5180);
        assert(events == before + 1 && available == events && gUserJoin);
        if (state < NW_STA_UP) assert(ui.operation == 42 && (scan_waiting || join_waiting));
        assert(!scan_ack_pending);
    }
    // A true OFF (including failed enable), startup and reset must allow another request.
    gLinkSuppressed = true;
    status.state = NW_STA_OFF;
    failPower = true;
    expectOnRequest();
    assert(status.state == NW_STA_OFF && !radio.enabled);
    failPower = false;
    expectOnRequest();
    assert(radio.enabled && status.state == NW_STA_IDLE);
    native_wifi_stats[0] = 0;
    expectOnRequest();
    native_wifi_stats[0] = 20;
    gWifiInReset = 1;
    expectOnRequest();
    gWifiInReset = 0;

    // A cancelled sleep can deliver HasPoweredOn without WillSleep.
    gAir = 123;
    iceland_wifi_net_sleep(false);
    assert(!refreshes && gAir == 123);
    for (int pass = 0; pass < 3; ++pass) {
        elapsed = 0;
        status.state = NW_STA_UP;
        iceland_wifi_net_sleep(true);
        assert(elapsed == 30 && gSleepRadioOff && !radio.pending && status.state == NW_STA_OFF);
        unsigned rev = radio.revision;
        assert(!setPower(1) && !setPower(1) && radio.revision == rev);
        iceland_wifi_net_sleep(false);
        assert(!gSleepRadioOff && gPower && radio.enabled && radio.pending && !gLinkSuppressed);
        gAir = 42;
        iceland_wifi_net_sleep(false);
        assert(refreshes == unsigned(pass + 1) && gAir == 42);
        assert(!setPower(1) && radio.revision == rev + 1);
        worker();
    }
    // A delayed OFF acknowledgment may time out. A user OFF while asleep wins.
    elapsed = 0;
    closeAfter = 2010;
    iceland_wifi_net_sleep(true);
    assert(elapsed == 2000 && gRadio.timeouts == 1 && radio.pending);
    assert(!setPower(1) && !setPower(0) && !gPower);
    iceland_wifi_net_sleep(false);
    worker();
    assert(!gPower && status.state == NW_STA_OFF && !radio.enabled);
    expectOnRequest();
    assert(!setPower(0) && !gPower && !radio.enabled);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    binary = Path(tmp) / 'wifi57'
    subprocess.run([os.getenv('CXX', 'c++'), '-std=c++17', '-Wall', '-Wextra', '-Werror',
                    '-O2', '-I', str(ath / 'include'), '-x', 'c++', '-', '-o', binary],
                   input=code, text=True, check=True)
    for args in ([], ['boot']):
        subprocess.run([binary, *args], check=True, timeout=5)
print('PASS: Wi-Fi duplicate ON, pending scan/join, sleep/wake, reset, timeout and user OFF')
