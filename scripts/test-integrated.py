"""Host replay of the integrated board paths. Pass a patched iceland checkout."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

pkg = Path(sys.argv[1]) / 'package'
ufs = (pkg / 'IcelandUfs.cpp').read_text()
display = (pkg / 'dp/NativeLegacyDisplay.cpp').read_text()
cpu = (pkg / 'power/IcelandCpuFreqProbe.cpp').read_text()
gpu = (pkg / 'adreno840/IcelandGpuPower.cpp').read_text()


def span(source, first, end):
    pos = source.index(first)
    return source[pos:source.index(end, pos)]


code = r'''
#include <cassert>
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <functional>
#include <vector>
#include <algorithm>
#include <thread>
#include <mutex>
#include <atomic>

using UInt64=uint64_t;
using IOReturn=int;
using IODirection=int;
using IOStorageAttributes=void;
enum {kIOReturnSuccess,kIOReturnBadArgument,kIOReturnNotWritable,kIOReturnNotReady,
      kIOReturnIOError,kIODirectionOut,kIODirectionIn};
constexpr unsigned kUfsSectorBytes=4096, kMaxChunkSectors=28, maxLen=4096*28;
std::mutex controller;
thread_local bool locked=false;
void iceland_ufs_io_lock(){assert(!locked);controller.lock();locked=true;}
void iceland_ufs_io_unlock(){assert(locked);locked=false;controller.unlock();}
std::vector<uint8_t> disk(512*1024);
bool failRead=false;
int writes=0,reads=0;
unsigned failAbove=28;
int opd_ufs_unixnu_read(uint64_t lba,unsigned sectors,uint8_t* data){
    assert(locked && sectors && sectors<=28 && (lba+sectors)*4096<=disk.size());
    ++reads;
    if(failRead || sectors>failAbove)return -1;
    memcpy(data,disk.data()+lba*4096,sectors*4096);return 0;
}
int opd_ufs_unixnu_write(uint64_t lba,unsigned sectors,const uint8_t* data,int){
    assert(locked && sectors && sectors<=28);
    ++writes;memcpy(disk.data()+lba*4096,data,sectors*4096);return 0;
}
struct IOMemoryDescriptor {
    std::vector<uint8_t> b;
    std::function<void()> onCopy;
    int direction=kIODirectionIn;
    bool shortCopy=false;
    explicit IOMemoryDescriptor(size_t n):b(n){}
    size_t getLength(){return b.size();}
    int getDirection(){return direction;}
    size_t readBytes(size_t off,uint8_t* p,size_t n){memcpy(p,b.data()+off,n);return n;}
    size_t writeBytes(size_t off,const uint8_t* p,size_t n){
        if(onCopy)onCopy();
        if(shortCopy)return 0;
        memcpy(b.data()+off,p,n);return n;
    }
};
struct IOStorageCompletion {
    int status=-1; uint64_t bytes=0;
    void* target=this;
    void* parameter=nullptr;
    void (*action)(void*,void*,int,uint64_t)=[](void* obj,void*,int r,uint64_t done){
        assert(!locked);auto c=static_cast<IOStorageCompletion*>(obj);
        assert(c->status==-1);c->status=r;c->bytes=done;
    };
};
struct IcelandUfsWindow {
    uint8_t regular[maxLen]{}, extra[maxLen]{};
    uint8_t *bounce_=regular,*copySlot_=extra;
    bool copying_=false,online_=true;
    uint64_t capacityBlks_=1024,blockBytes_=512;
    uint64_t cachedLba_=0;
    uint32_t cachedSectors_=0;
    struct {bool writable=false;uint64_t offset_bytes=0,size_bytes=512*1024;} spec_;
    IOReturn doAsyncReadWrite(IOMemoryDescriptor*,UInt64,UInt64,IOStorageAttributes*,IOStorageCompletion*);
};
volatile uint32_t gCpuWorkerReady=1,gCpuSleepLocked=0,gBoostWait=0;
volatile uint64_t gInputBoostUntilNs=0,gReadUntilNs=0;
uint64_t now=0;
int wakes=0;
uint64_t nowNs(){return now;}
using event_t=volatile uint32_t*;
void thread_wakeup(event_t){++wakes;}
''' + span(cpu, 'extern "C" void iceland_ufs_read_activity(void) {', 'extern "C" void iceland_input_boost') + span(
    ufs,'IOReturn IcelandUfsWindow::doAsyncReadWrite(', 'extern "C" IOService *iceland_create_ufs_window') + r'''
struct Picker {
    static constexpr unsigned kDirectSlots=4;
    struct Slot { bool surface; unsigned used; } directSlots[4];
    struct Pin {int slot;bool isPinnedSlot(int n){return slot==n;}} snapshotPin;
    int shownSlot,pendingSlot,stagedSlot;
    int pickSlot(int pick=-1){
''' + span(display,'        // A generation change must reuse', '        if(pick<0)return -1;') + r'''
        return pick;
    }
};
static uint32_t gSocMaxTempDeci=360;
static unsigned cpuLevel(unsigned d, unsigned cap, unsigned load, bool bootBoost, bool coolSample,
                         bool inputBoost, bool readHint, bool lpmActive, bool gpuHeavy){
    uint32_t domTarget[2]={18,14}, domCur[2]={1,1}, util[2]={load,load},downHold[2]={};
    const bool utilOk=true, gpuLight=false, wakeQuiet=false;
''' + span(cpu,'        auto pctLvl =','        // Derive ordered thermal limits') + span(
    cpu,'        const uint32_t inputFloor','        bool throttled') + r'''
    thermalCap[d]=cap;
    const uint64_t tNs=100;
    gReadUntilNs=readHint ? 101 : 100;
''' + span(cpu,'            const bool reading = coolSample','            const bool lpmActive') + span(
    cpu,'                uint32_t effCap = thermalCap[d];','                if (want != domCur[d])') + r'''
    return want;
}
static unsigned bandwidth(unsigned want,bool uiActive,bool lpmOn,unsigned smoothBusy,int lastGpuT,int lastBattT){
''' + span(gpu,'        uint32_t minBw = 3u;', '        if (want != cur || bootBwExpired') + r'''
    return minBw;
}
void checkPower(){
    for(unsigned d=0;d<2;++d) {
        unsigned top=d?14:18;
        for(unsigned cap=1;cap<=top;cap++)for(unsigned flags=0;flags<64;flags++)
            for(unsigned load:{0u,12u,35u,55u,70u,100u}){
                auto level=cpuLevel(d,cap,load,flags&1,flags&2,flags&4,flags&8,flags&16,flags&32);
                assert(level>=1 && level<=cap);
                if(flags&16)assert(level<=(d?7u:11u));
            }
        auto idle=cpuLevel(d,top,0,true,true,false,false,false,false);
        auto busy=cpuLevel(d,top,100,true,true,false,false,false,false);
        assert(idle<busy && busy<top);
    }
    assert(cpuLevel(0,18,0,false,true,false,true,false,false)==7);
    assert(cpuLevel(1,14,0,false,true,false,true,false,false)==1);
    assert(cpuLevel(0,18,0,false,false,false,true,false,false)==1);
    assert(bandwidth(1,false,false,0,350,260)==3);
    assert(bandwidth(15,false,false,0,350,260)==11);
    assert(bandwidth(1,true,true,0,350,260)==9);
    assert(bandwidth(15,true,false,100,960,260)==3);
    assert(bandwidth(15,true,false,100,350,445)==3);
    puts("PASS: 12288 CPU policy combinations and GPU idle, busy, thermal and low-power votes");
}
void checkSlots(){
    Picker p{};
    for(int mask=0;mask<16;++mask)for(int pins=0;pins<16;++pins){
        p.shownSlot=pins&1?0:-1;p.pendingSlot=pins&2?1:-1;
        p.stagedSlot=pins&4?2:-1;p.snapshotPin.slot=pins&8?3:-1;
        for(int i=0;i<4;i++)p.directSlots[i]={bool(mask&(1<<i)),unsigned(4-i)};
        int k=p.pickSlot();
        if(pins==15){assert(k==-1);continue;}
        assert(k>=0 && k<4 && !(pins&(1<<k)));
        if(p.directSlots[k].surface)
            for(int j=0;j<4;j++)if(!(pins&(1<<j)))
                assert(p.directSlots[j].surface && p.directSlots[j].used>=p.directSlots[k].used);
        assert(p.pickSlot(k)==k);
    }
}
void checkStorage(){
    IcelandUfsWindow w;
    for(size_t i=0;i<disk.size();++i)disk[i]=uint8_t(i*13+i/4096);
    auto read=[&](int first,int n,bool nested){
        IOMemoryDescriptor b(n*512);
        IOStorageCompletion c;
        if(nested)b.onCopy=[&](){
            assert(!locked);
            std::thread second([&](){
                IOStorageCompletion inner;
                IOMemoryDescriptor concurrent(4096);
                concurrent.onCopy=[](){assert(locked);};
                assert(w.doAsyncReadWrite(&concurrent,912,8,nullptr,&inner)==0);
                assert(inner.status==0 && inner.bytes==4096);
                assert(!memcmp(concurrent.b.data(),disk.data()+912*512,4096));
            });
            second.join();
        };
        assert(w.doAsyncReadWrite(&b,first,n,nullptr,&c)==0);
        assert(c.status==0 && c.bytes==n*512u && !w.copying_);
        assert(!memcmp(b.b.data(),disk.data()+first*512,n*512));
    };
    for(unsigned i=0;i<=8;++i)read(8*i,8,false);
    assert(reads==2);
    read(12,4,false);
    assert(reads==2);
    failAbove=1;
    read(72,8,false);
    assert(reads==4 && w.cachedSectors_==1);
    failAbove=28;
    read(1008,8,false);
    read(1016,8,false);
    assert(w.cachedSectors_==1);
    read(1,500,true);
    read(1023,1,false);
    IOMemoryDescriptor b(512);
    IOStorageCompletion c;
    assert(w.doAsyncReadWrite(&b,1024,1,nullptr,&c)==kIOReturnBadArgument);
    b.direction=kIODirectionOut;
    assert(w.doAsyncReadWrite(&b,0,1,nullptr,&c)==kIOReturnNotWritable && !writes);
    b.direction=kIODirectionIn;
    failRead=true;
    assert(w.doAsyncReadWrite(&b,0,1,nullptr,&c)==0 && c.status==kIOReturnIOError && !c.bytes && w.cachedSectors_==0);
    failRead=false;b.shortCopy=true;
    IOStorageCompletion shortRead;
    assert(w.doAsyncReadWrite(&b,0,1,nullptr,&shortRead)==0 && shortRead.status==kIOReturnIOError && !w.copying_);
    w.copySlot_=nullptr;read(2,480,false);
    w.spec_.writable=true;b.direction=kIODirectionOut;
    auto before=disk;
    IOStorageCompletion written;
    assert(w.doAsyncReadWrite(&b,3,1,nullptr,&written)==0 && writes==1 && written.bytes==512);
    memset(before.data()+3*512,0,512);assert(before==disk);
}
void checkHint(){
    assert(!wakes);
    gInputBoostUntilNs=100000000;now=99000000;iceland_ufs_read_activity();assert(!wakes);
    now=101000000;iceland_ufs_read_activity();assert(wakes==1 && gReadUntilNs==151000000);
    now=105000000;iceland_ufs_read_activity();assert(wakes==1 && gReadUntilNs==151000000);
    now=138000000;iceland_ufs_read_activity();assert(wakes==1 && gReadUntilNs==188000000);
    now=400000000;iceland_ufs_read_activity();assert(wakes==1 && gReadUntilNs==188000000);
    gCpuSleepLocked=1;now=200000000;iceland_ufs_read_activity();assert(wakes==1);
}
int main(){
    checkSlots();checkStorage();checkHint();checkPower();
    puts("PASS: 256 direct slot states, concurrent immutable reads, I/O errors and write bounds, input tail and sleep");
}
'''
with tempfile.TemporaryDirectory() as tmp:
    out=Path(tmp)/'test'
    subprocess.run([os.getenv('CXX','c++'),'-std=c++17','-Wall','-Wextra','-Werror','-O2','-pthread',
                    '-x','c++','-','-o',out],input=code,text=True,check=True)
    subprocess.run([out],timeout=12,check=True)
