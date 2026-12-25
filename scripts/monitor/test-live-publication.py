"""Compile and replay the active battery worker's publication block without touching hardware."""
from pathlib import Path
import subprocess, sys, tempfile

text=(Path(sys.argv[1])/'package/power/IcelandBatteryProbe.cpp').read_text()
block=text[text.index('        const uint64_t sampled = nowMs();'):text.index('        if (mode >= 2u && !c->livePublished && !fallbackPublished')]
assert text.index('qcom_glink_poll(&c->glink);')<text.index('const uint64_t sampled = nowMs();')
assert 'now >= c->bm.temperatureMs + 750 && now >= lastTempQueryMs + 750' in text
code=r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
struct OpdThermalSample {
    uint64_t sampledMs,batteryMs;
    int32_t peak[3],batteryCenti;
    uint32_t valid[3],batteryValid;
};
struct BatterySnapshot {bool present=true,charge_known=true,temperature_valid=true;int temperature=2800;};
struct Battery {uint64_t temperatureMs=0;bool valid=true;};
struct Sensor {void updateHwTelemetry(){};void setProperty(const char*,unsigned long long,int){}
    OpdThermalSample last{};int reports=0;
    void setProperty(const char *s,void *p,unsigned n){
        assert(strcmp(s,"OPDThermalSample")==0 && n==48);
        last=*static_cast<OpdThermalSample*>(p);++reports;
    }
};
struct Context {bool chUp=true,livePublished=true; Battery bm{}; Sensor *svc=nullptr;};
void bmSnapshot(Battery* b,BatterySnapshot* result){result->temperature_valid=b->valid;}
void sampleTsens(int,unsigned count,int32_t& temp,uint32_t& valid){temp=365; valid=(1u<<count)-1;}
uint64_t t;
uint64_t nowMs(){return t;}
void step(Context *c,bool fallbackPublished=false) {
    static uint64_t lastHwTelemMs=0,publishedBatteryMs=0;
    int tsens[3]={};
''' + block + r'''
}
int main(){
    Context c;Sensor s;c.svc=&s;
    t=1000;step(&c);assert(s.reports==1 && !s.last.batteryValid);
    t=1010;c.bm.temperatureMs=1010;step(&c);assert(s.reports==1);
    t=1125;step(&c);assert(s.reports==2 && s.last.batteryMs==1010 && s.last.batteryValid);
    t=1625;step(&c);assert(s.reports==3 && s.last.batteryMs==1010);
    t=1810;c.bm.temperatureMs=t;step(&c);assert(s.reports==4 && s.last.batteryMs==1810);
    t=2010;c.bm.valid=false;c.bm.temperatureMs=t;step(&c);assert(!s.last.batteryValid);
    t=2510;c.chUp=false;step(&c);assert(!s.last.batteryMs && !s.last.batteryValid);
    t=3010;c.livePublished=false;step(&c,true);assert(!s.last.batteryValid);
    c.livePublished=true;c.chUp=true;c.bm.valid=true;
    unsigned worst=0;
    for(t=4000;t<64000;t+=10){
        if((t-4000)%1010==0)c.bm.temperatureMs=t;
        step(&c);
        assert(s.last.batteryValid && s.last.batteryMs<=s.last.sampledMs && s.last.sampledMs<=t);
        if (t-s.last.batteryMs>worst)worst=t-s.last.batteryMs;
    }
    printf("60 simulated seconds: worst battery age %u ms; missing, invalid, stale, disconnected, simulated and fresh replies tested\n",worst);
    assert(worst<1250);
}
'''
with tempfile.TemporaryDirectory() as root:
    exe=Path(root)/'battery-test'
    subprocess.run(['c++','-std=c++17','-Wall','-Werror','-Wextra','-x','c++','-','-o',exe],input=code,text=True,check=True)
    subprocess.run([exe],check=True)
