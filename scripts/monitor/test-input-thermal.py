"""Compile the actual patched touch and thermal paths against host fixtures."""
from pathlib import Path
import subprocess
import sys
import tempfile

pkg = Path(sys.argv[1]) / 'package'
touch = (pkg / 'touch/IcelandTouchProbe.cpp').read_text()
power = (pkg / 'power/IcelandBatteryProbe.cpp').read_text()


def section(src, first, end):
    start = src.index(first)
    return src[start:src.index(end, start)]


# Use the driver's own contact filtering and publication decision.
event = section(touch, '} else if (cnt > 0u || prevCount > 0u) {', '                    if (cnt != prevCount ||')
event = event.split('{', 1)[1]
assert 'iceland_input_boost(260u)' not in touch
assert 'if (b->cursor == BmTemperature) b->temperatureMs = battNowMs();' in power
assert 'if (c->chUp && c->livePublished && c->bm.temperatureMs)' in power
assert 'sample.batteryMs = c->bm.temperatureMs;' in power
assert 'sample.batteryValid = live.present && live.charge_known && live.temperature_valid;' in power

code = r'''
#include <cassert>
#include <cstdint>
#include <cstddef>
struct Win { bool va = true; };
static uint32_t raw[12][3], reads[12];
static uint32_t rd32(const Win &, unsigned off) {
    auto sensor = (off - 0xa0) / 4;
    assert(sensor < 12 && reads[sensor] < 3);
    return raw[sensor][reads[sensor]++];
}
''' + section(power, 'struct OpdThermalSample', 'inline void wr32') + r'''
constexpr unsigned kNoCycle = 255, BmTemperature = 3;
struct IcelandBattmgr {
    unsigned cursor = BmTemperature, in_flight = 1, refresh_wanted = 0;
    bool temperatureOnly = true;
};
static int refresh = -1;
void bmRefresh(IcelandBattmgr *b, int slow) { assert(b->cursor == kNoCycle); refresh = slow; }
void bmSkip(IcelandBattmgr *) {}
''' + section(power, 'void bmAdvance(', 'uint32_t bmNext(') + r'''
constexpr unsigned NVT_MAX_FINGERS = 10;
struct Finger { unsigned id,x,y; };
static Finger fingers[NVT_MAX_FINGERS] = {{1,20,20},{2,50,30}};
static unsigned prevCount,lastPubCnt,lastPubId[10],lastPubX[10],lastPubY[10],boosts,reports;
static uint64_t lastPubUs, timeUs;
constexpr unsigned moveMinUs=7500,rotMode=1,flipMask=0;
uint64_t touchNowUs() {return timeUs;}
void iceland_input_boost(unsigned ms) { assert(ms == 200); ++boosts; }
void publishFingers(Finger *, unsigned, unsigned, unsigned, void *, void *) { ++reports; }
void poll(unsigned cnt) {
    timeUs += 4000;
''' + event + r'''
    }
    prevCount = cnt;
}
int main() {
    OpdThermalSample sample={};
    assert(!fullTsens(sample) && !batteryObservation(sample));
    sample.sampledMs=4000;sample.batteryMs=2000;
    sample.batteryCenti=3999;sample.batteryValid=1;
    sample.valid[0]=4095;sample.valid[1]=15;sample.valid[2]=2047;
    for(unsigned i=0;i<3;++i)sample.peak[i]=420;
    assert(fullTsens(sample));
    const auto obs=batteryObservation(sample);
    assert(measuredBattery(obs,4000)==400 && measuredBattery(obs,4001)==-1000);
    assert(measuredBattery(obs,1999)==-1000);
    sample.batteryMs=1999;assert(!batteryObservation(sample));
    sample.batteryMs=4100;assert(!batteryObservation(sample));
    sample.batteryMs=3900;sample.batteryValid=0;assert(!batteryObservation(sample));
    for(unsigned i=0;i<3;++i) {
        sample.valid[i]^=1;assert(!fullTsens(sample));sample.valid[i]^=1;
        sample.peak[i]=0;assert(!fullTsens(sample));sample.peak[i]=420;
    }
    poll(1);
    for (int i=0;i<250;++i) poll(1);
    assert(boosts == 1 && reports == 1);
    fingers[0].x += 4;
    poll(1);
    fingers[0].x += 4;
    poll(1); // deduplicated by MOVE interval
    assert(boosts == 2 && reports == 2);
    poll(1); poll(2); poll(1); poll(0);
    assert(boosts == 5 && reports == 6);
    poll(1);
    assert(boosts == 6 && reports == 7);
    // Replacement inside the 7.5 ms movement window is a contact edge.
    fingers[0].id=3;
    poll(1);
    assert(boosts == 7 && reports == 8);
    poll(2);
    fingers[0].x+=5;
    fingers[1].id=4;
    poll(2);
    assert(boosts == 9 && reports == 10);

    constexpr unsigned ok = 1u << 21;
    raw[0][2] = ok | 751;
    raw[1][0] = ok | 0xff6;
    raw[2][0] = raw[2][1] = raw[2][2] = 980;
    raw[3][1] = ok | 620;
    int32_t peak; uint32_t mask;
    sampleTsens(Win{},4,peak,mask);
    assert(mask == 11 && peak == 751);
    assert(reads[0]==3 && reads[1]==1 && reads[2]==3 && reads[3]==2);
    sampleTsens(Win{false},11,peak,mask);
    assert(mask == 0 && peak == -2048);

    IcelandBattmgr b;
    bmAdvance(&b);
    assert(b.cursor == kNoCycle && !b.in_flight && !b.temperatureOnly && refresh == -1);
    b = {}; b.refresh_wanted = 2;
    bmAdvance(&b);
    assert(refresh == 1 && !b.refresh_wanted);
    b = {}; b.temperatureOnly = false;
    bmAdvance(&b);
    assert(b.cursor == BmTemperature + 1 && !b.in_flight);
}
'''
with tempfile.TemporaryDirectory() as folder:
    exe = Path(folder) / 'test'
    subprocess.run(['c++', '-std=c++17', '-O2', '-x', 'c++', '-', '-o', exe],
                   text=True, input=code, check=True)
    subprocess.run([exe], check=True, timeout=5)
print('Input pulses, TSENS validity and battery request scheduling passed')
