"""Host replay of the integrated board paths. Pass a patched iceland checkout."""
import os
import runpy
from pathlib import Path
import subprocess
import sys
import tempfile

pkg = Path(sys.argv[1]) / 'package'
ufs = (pkg / 'IcelandUfs.cpp').read_text()
display = (pkg / 'dp/NativeLegacyDisplay.cpp').read_text()
cpu = (pkg / 'power/IcelandCpuFreqProbe.cpp').read_text()
gpu = (pkg / 'adreno840/IcelandGpuPower.cpp').read_text()


wifi = (pkg / 'wifi/IcelandWifiNet.cpp').read_text()
batt = (pkg / 'power/IcelandBatteryProbe.cpp').read_text()
panel = (pkg / 'power/IcelandBacklight.cpp').read_text()
sleep = (pkg / 'power/IcelandSleep.cpp').read_text()


def span(source, first, end):
    pos = source.index(first)
    return source[pos:source.index(end, pos)]


unixnu = pkg.resolve().parents[1] / 'UniXNU'
patches = pkg.parent / 'patches/xnu-12377'
profile = unixnu / 'profiles/os/macos-27.3-26C5035r/patches/xnu-12377'


def additions(path):
    return ''.join(line[1:] for line in path.read_text().splitlines(True)
                   if line.startswith('+') and not line.startswith('+++'))


identity = additions(patches / 'iceland-platform-identity.patch')
gate_patch = (patches / 'iceland-sleep-ready.patch').read_text()
gate = span(gate_patch, '// Board registration', '@@').replace('\n+', '\n')
matcher = additions(profile / 'macos-vmm-present-proc-filter.patch')
assert sleep.index('iceland_wifi_net_sleep(true)') < sleep.index('iceland_cpufreq_sleep(true)')
assert 'iceland_wifi_net_sleep(false)' in sleep
assert 'iceland_sleep_stats[0] = 2;\n    __atomic_store_n(&iceland_platform_sleep_ready' in sleep
assert 'setProperty(kIOPlatformSerialNumberKey, serial)' in identity
assert 'setProperty("IOMACAddress", address, sizeof(address))' in (pkg / 'ShengEthernet.cpp').read_text()
assert 'mac-address-wifi0' in (pkg / 'wifi/IcelandWifiAddress.h').read_text()
assert 'nw_wifi_m3_request' not in wifi



# Compile the post-image of individual kernel hunks without requiring an XNU SDK.
def post_image(name):
    lines = (patches / (name + '.patch')).read_text().splitlines(True)
    return ''.join(line[1:] for line in lines
                   if line.startswith((' ', '+')) and not line.startswith('+++'))


board = (pkg.parent / 'board.toml').read_text()
assert '"artwork-display-gamut" = "sRGB"' in board and 'artwork-display-gamut' not in identity
assert 'cpufreq-cap=2400' in board and 'iceland-gpu-dcvs=1' in board
assert 'vmm-allow=' not in board and 'vmm-hide=' not in board
dts = (pkg.parent / 'dts/iceland.dts').read_text()
for i, kind in enumerate('EEEEEEPP'):
    assert f'&cpu{i} {{ unixnu,cluster-type = "{kind}"; }};' in dts
series = (patches / 'series').read_text().splitlines()
for name in ('iceland-amp-topology', 'vm-align-user-va-16k', 'darwin26-pipe2-clofork',
             'macos-pac-blocks-thunks', 'arm64-commpage-crypto-isar0', 'vm-4k-reserve-and-shared-cache', 'vm-common-auth'):
    assert series.count(name + '.patch') == 1
auth = additions(patches / 'vm-common-auth.patch')
for check in ('!XNU_VM_GUEST && !HAS_PARAVIRTUALIZED_PAC', 'if (use_ptr_auth)', 'ml_default_jop_pid()',
              'shared_si->si_shared_region = NULL', 'vm_object_reference(shared_si->si_slide_object)',
              'shared_region_common_auth_mappings', 'shared_region_auth_remaps'):
    assert check in auth
amp = post_image('iceland-amp-topology')
assert '#define __ARM_AMP__' in amp and '#define CONFIG_SCHED_EDGE_OPT_OUT' in amp
assert 'ecore_set == NULL || pcore_set == NULL' in amp and 'NO_ECORE' not in amp
for field in ('cluster_type', 'cluster_id', 'l2_cache_size', 'l2_cache_id'):
    assert f'in_processor_info->{field} = cpu->{field};' in amp
assert 'ml_cpu_info->l2_cache_size = cpu->l2_cache_size' in amp
align = post_image('vm-align-user-va-16k')
assert 'vm_map_is_64bit(map)' in align and '!vm_kernel_map_is_kernel(map)' in align
assert 'mask |= SIXTEENK_PAGE_MASK' in align and 'dyld_mask |= SIXTEENK_PAGE_MASK' in align
assert 'vm_map_store_find_space_random(map, range, size, mask, rsv)' in align
for target, slots in (('aslr_page_offset', 'max_aslr_slots'),
                      ('dyld_aslr_page_offset', 'max_dyld_slots'), ('slide', 'max_loader_slots')):
    expr = ' '.join(span(align, f'{target} = {slots}', ';').split())
    assert expr == (f'{target} = {slots} > 1 ? ((random() % ({slots} - 1)) + 1) << aslr_shift : '
                    f'({slots} == 1 ? 1ULL << aslr_shift : 0)')
assert 'range.max_address - min_addr < size' in align
assert '(span == 0) ? 0 : (early_random() % (span + 1))' in align
darwin = post_image('darwin26-pipe2-clofork')
assert 'copyout(' not in darwin and 'F_DUPFD_CLOFORK' in darwin
assert 'AT_UNIQUE' not in darwin and 'FSOPT_RESOLVE_BENEATH' in darwin
assert 'NAMEI_RESOLVE_BENEATH' in darwin and 'FP_CLOFORK) ? FD_CLOFORK' in darwin
pac_raw = (patches / 'macos-pac-blocks-thunks.patch').read_text()
assert 'IOWorkLoop.cpp' not in pac_raw
workloop_post = post_image('iceland-arm64e-ptmf-workloop')
assert (
    '\t} else if (controlG) {\n'
    '#if !__has_builtin(__builtin_load_member_function_pointer) && __has_feature(ptrauth_calls)\n'
    '\t\t/* Without __builtin_load_member_function_pointer on arm64e ptrauth, OSMemberFunctionCast\n'
    '\t\t * returns the shared vfpthunk for virtual methods so ptr1 == ptr2 for every subclass.\n'
    '\t\t * Only treat IOCommandGate as passive; keep all other event sources active on eventChain. */\n'
    '\t\tif (inEventSource->getMetaClass() == controlG->getMetaClass()) {\n'
    '\t\t\tresult = false;\n'
    '\t\t}\n'
    '#else\n'
    '\t\tvoid *  ptr1;\n'
    '\t\tvoid *  ptr2;\n'
    '\n'
    '\t\tif (ptr1 == ptr2) {\n'
    '\t\t\tresult = false;\n'
    '\t\t}\n'
    '#endif\n'
    '\t}\n'
    '\n'
    '\treturn result;\n'
) in workloop_post
pac = post_image('macos-pac-blocks-thunks')
assert 'ptrauth_auth_data(raw_vptr' in pac and 'ptrauth_auth_and_resign(*vtentryp' in pac
assert '0xd503245fu' in pac and '0xd2800011u' in pac
assert 'if (signedDescriptor)' in pac and 'if (signedIsa)' in pac
hot = post_image('iceland-hotpaths')
assert 'UBSAN_MINIMAL_RUNTIME := DEBUG' in hot and 'IOKIT_BASE iotracking' in hot
assert 'ubsan_minimal' not in next(line for line in hot.splitlines() if 'VM_DEV =' in line)
reserve_raw = (patches / 'vm-4k-reserve-and-shared-cache.patch').read_text()
assert 'kern_priv.c' not in reserve_raw
priv_post = ''.join(line[1:] for line in (unixnu / 'patches/xnu-12377/native-priv-work-interval.patch').read_text().splitlines(True)
                    if line.startswith((' ', '+')) and not line.startswith('+++'))
assert priv_post == (
    '#endif\n'
    '\tint error;\n'
    '\n'
    '\t/*\n'
    '\t * CoreAnimation creates its render-server work interval as an ordinary user, and\n'
    '\t * UIKit processes (SpringBoard, apps) abort with "Failed to create work interval"\n'
    '\t * without it. This board loads no Sandbox/AMFI privilege policy that would grant it,\n'
    '\t * and the policy set that is present denies it, so it is decided before the policies.\n'
    '\t */\n'
    '\tif (priv == PRIV_WORK_INTERVAL) {\n'
    '\t\treturn 0;\n'
    '\t}\n'
    '\n'
    '\t/*\n'
    '\t * We first evaluate policies that may deny the granting of\n'
    '\t * privilege unilaterally.\n'
)
reserve = post_image('vm-4k-reserve-and-shared-cache')
assert '((PAGE_SHIFT == 12) ? 512 : 128)' in reserve
assert 'local_fault = *fault_info;' in reserve and '&error_code, FALSE, &local_fault, NULL' in reserve
assert 'local_fault.lo_offset = backing_offset;' in reserve
assert 'local_fault.hi_offset = backing_offset + PAGE_SIZE;' in reserve
assert 'kr == MACH_SEND_INTERRUPTED || kr == KERN_ALREADY_WAITING' in reserve
assert 'int shared_region_unnest_logging = 0;' in reserve
assert ' int shared_region_unnest_logging = 0;' in (patches / 'vm-common-auth.patch').read_text()
assert series.index('vm-4k-reserve-and-shared-cache.patch') < series.index('vm-common-auth.patch')


code = r'''
#include <cassert>
#include <cerrno>
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <functional>
#include <string>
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
''' + span(ufs, '    struct Span {', '    bool online_') + r'''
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
''' + span(cpu, 'static inline void notifyCpuPolicy()', 'uint64_t nowNs()') + span(cpu, 'extern "C" void iceland_ufs_read_activity(void) {', 'extern "C" void iceland_input_boost') + span(
    ufs,'IOReturn IcelandUfsWindow::doAsyncReadWrite(', 'extern "C" IOService *iceland_create_ufs_window') + r'''

namespace waitTest {
uint32_t handled=0;
bool queued=false, simulatedWake=false;
unsigned blocked=0, deadlines=0, cleared=0, requested=0, samples=0;
enum {THREAD_UNINT, THREAD_AWAKENED, THREAD_CONTINUE_NULL, NSEC_PER_MSEC=1000000};
int current_thread(){return 7;}
void clock_interval_to_deadline(unsigned ms, int, uint64_t *to){*to=ms;requested=ms;}
int assert_wait_deadline(event_t e,int how,uint64_t ms){
    assert(!queued && e==&gBoostWait && how==THREAD_UNINT && ms==requested);
    queued=true;
    if(simulatedWake){notifyCpuPolicy();queued=false;}
    return 0;
}
void clear_wait(int t,int reason){
    assert(t==7 && reason==THREAD_AWAKENED);
    queued=false;++cleared;
}
void thread_block(int){++blocked;if(queued)++deadlines;queued=false;}
void active(bool wakeFresh,bool atIdle){
    do {
''' + span(cpu,'            if (!wakeFresh) {','            const uint64_t tNs = nowNs();') + r'''
        ++samples;
    } while(false);
    assert(!queued);
}
void park(){
''' + span(cpu,'                    uint64_t sleepDl = 0;', '                }\n                __atomic_store_n(&gCpuSleepParked') + r'''
    assert(!queued);
}
void run(){
    gCpuSleepLocked=0;
    handled=gBoostWait;
    active(false,true);
    assert(requested==150 && blocked==1 && deadlines==1);
    notifyCpuPolicy();notifyCpuPolicy();active(false,true);
    assert(cleared==1 && blocked==1 && handled==gBoostWait);
    active(false,false);
    assert(requested==25 && blocked==2 && deadlines==2);
    simulatedWake=true; active(false,true); simulatedWake=false;
    assert(cleared==2 && blocked==2);
    gBoostWait=handled=0xffffffffu;
    notifyCpuPolicy();active(false,false);
    assert(!handled && cleared==3 && deadlines==2);
    unsigned prior=samples;
    gCpuSleepLocked=1;active(false,true);
    assert(samples==prior && cleared==4);
    park();assert(requested==200 && deadlines==3);
    gCpuSleepLocked=0;park();assert(cleared==5 && deadlines==3);
    active(true,false);assert(samples==prior+1 && blocked==3);
    puts("PASS: CPU pre-wait notification, coalescing, wrap, timeout, sleep and resume");
}
}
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
                         bool inputBoost, bool readHint, bool lpmActive, bool gpuHeavy, bool sensorsLive=true){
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
static unsigned bandwidth(unsigned want,bool uiActive,bool lpmOn,unsigned smoothBusy,int lastGpuT,int lastBattT,bool sensorsLive=true,bool active=true){
''' + span(gpu,'        uint32_t minBw = 3u;', '        if (want != cur || bootBwExpired') + r'''
    return minBw;
}
using ifnet_t=int;
enum {NW_STA_IDLE,NW_STA_AUTH,NW_STA_UP};
struct nw_wifi_status {int state,signal_dbm;};
int lqm=-1,events=0;
int ifnet_link_quality(int){return lqm;}
int ifnet_set_link_quality(int, int q){++events;lqm=q;return 0;}
uint32_t gSystemAsleep,gDisplayOff,gClamshellDark;
''' + span(wifi,'void sync_link_quality(', '#endif') + span(
    batt,'struct BatterySnapshot {','struct IcelandBattmgr {') + span(
    panel,'extern "C" bool iceland_panel_dark(void) {','extern "C" void iceland_backlight_sleep') + r'''
namespace radioTest {
bool gPower=true, gSleepRadioOff=false, gLinkSuppressed=false;
''' + span(wifi,'struct RadioEvents {','int gAssocResult') + r'''

constexpr int NW_STA_OFF=9, kEvPowerChanged=1;
int gAir, delay, waited, wakes;
unsigned gScanning=0;
int gCachedScan=1;
void thread_call_cancel(int){}
uint32_t cycleEnabled=1;
void PE_parse_boot_argn(const char*,uint32_t *v,size_t){*v=cycleEnabled;}
std::vector<int> steps;
void disconnect_user(){assert(gPower);gLinkSuppressed=true;steps.push_back(1);}
void nw_wifi_power(int enabled){steps.push_back(enabled ? 4 : 2);}
void sheng_wifi_wake(){++wakes;}
void IOSleep(int ms){assert(ms==10);waited+=ms;assert(waited<=2000);}
void nw_wifi_status_get(nw_wifi_status *st){st->state=waited>=delay ? NW_STA_OFF : NW_STA_IDLE;}
void log(int,const char*){assert(waited==2000);}
void refresh(){assert(gAir==0);steps.push_back(3);}
void (*iceland_wifi_runtime_wake)()=refresh;
void post_event(int event,void*,int){assert(event==kEvPowerChanged && !gLinkSuppressed);steps.push_back(5);}
void post_driver_available(bool ready){assert(ready);steps.push_back(6);}
''' + wifi[wifi.index('extern "C" void iceland_wifi_net_sleep(bool asleep) {'):] + r'''
void run(){
    for(int ms:{0,30,2000,2010}){
        delay=ms;waited=wakes=0;gAir=7;steps.clear();
        iceland_wifi_net_sleep(true);iceland_wifi_net_sleep(true);
        assert(gPower && gSleepRadioOff && gLinkSuppressed);
        assert(waited==std::min(ms,2000) && wakes==1+waited/10);
        assert(gRadio.timeouts==unsigned(ms>2000));
        assert(gRadio.sleeps==gRadio.wakes+1);
        iceland_wifi_net_sleep(false);
        assert(!gSleepRadioOff && !gLinkSuppressed && gPower && wakes==2+waited/10);
        assert(gRadio.sleeps==gRadio.wakes && gRadio.generation==2*gRadio.wakes);
        assert(steps==std::vector<int>({1,2,3,4,5,6}));
    }
    steps.clear();cycleEnabled=0;
    iceland_wifi_net_sleep(true);iceland_wifi_net_sleep(false);
    assert(steps==std::vector<int>({3}));
    cycleEnabled=1;
    steps.clear();gPower=false;
    iceland_wifi_net_sleep(true);iceland_wifi_net_sleep(false);
    assert(steps==std::vector<int>({3}));
    steps.clear();gPower=true;delay=waited=0;
    iceland_wifi_net_sleep(true);gPower=false;iceland_wifi_net_sleep(false);
    assert(!gSleepRadioOff && steps==std::vector<int>({1,2,3}));
    puts("PASS: radio close, timeout, MSI before reopen, power events and user OFF");
}
}
namespace identityTest {
const char *kIOPlatformSerialNumberKey="IOPlatformSerialNumber";
int gIODTPlane;
struct Object { virtual ~Object()=default; };
struct OSData:Object {
    std::vector<unsigned char> bytes;
    unsigned getLength(){return bytes.size();}
    const void *getBytesNoCopy(){return bytes.data();}
};
struct OSString:Object {
    std::string text;
    unsigned getLength(){return text.size();}
    static OSString *withCString(const char *s){auto *v=new OSString;v->text=s;return v;}
    void release(){delete this;}
};
struct IORegistryEntry {
    OSData raw,chip,hpr,version,gamut;
    OSString serial;
    static IORegistryEntry *fromPath(const char*,int);
    void release(){}
    Object *getProperty(const char *key){
        if(!strcmp(key,kIOPlatformSerialNumberKey))return serial.text.empty()?nullptr:&serial;
        if(!strcmp(key,"serial-number"))return &raw;
        if(!strcmp(key,"unique-chip-id"))return &chip;
        auto *v=!strcmp(key,"artwork-display-gamut")?&gamut:!strcmp(key,"insecure_hpr")?&hpr:&version;
        return v->bytes.empty()?nullptr:v;
    }
    void setProperty(const char *key,void *ptr,unsigned len){
        auto &v=!strcmp(key,"artwork-display-gamut")?gamut:!strcmp(key,"insecure_hpr")?hpr:version;
        auto *p=static_cast<unsigned char*>(ptr);
        v.bytes.assign(p,p+len);
    }
    void setProperty(const char *key,OSString *v){
        assert(!strcmp(key,kIOPlatformSerialNumberKey));serial.text=v->text;
    }
} defaults,chosen,product;
IORegistryEntry *IORegistryEntry::fromPath(const char *path,int){
    if(!strcmp(path,"/product"))return &product;
    assert(!strcmp(path,"/defaults") || !strcmp(path,"/chosen"));
    return !strcmp(path,"/defaults")?&defaults:&chosen;
}
using OSObject = Object;
#define OSDynamicCast(T,v) dynamic_cast<T*>(v)
''' + span(identity, 'static void\nicelandSerial', '\t\tOSData *data = OSDynamicCast(OSData, getProvider()') + r'''
struct Process { int pid; const char *name; };
struct sysctl_req { Process *p; int oldfunc; };
struct sysctl_oid {};
constexpr int sysctl_old_user = 1;
int dt_vmm_present = 1;
extern "C" int IODTGetDefault(const char *key, void *infoAddr, unsigned int infoSize){
    assert(!strcmp(key,"vmm-present") && infoSize==sizeof(int));
    memcpy(infoAddr,&dt_vmm_present,sizeof(int));
    return 0;
}
int proc_pid(Process *p){return p->pid;}
const char *proc_best_name(Process *p){return p->name;}
#define SYSCTL_OUT(req,p,len) (*(p))
#define TUNABLE_STR(var,n,arg,value) char var[n] = value
#define __arm64__ 1
''' + span(matcher, 'volatile uint32_t native_vmm_hide_hits', '\tif (vmm_present') + span(
    identity, 'int\nsysctl_req_is_user', '#if XNU_KERNEL_PRIVATE') + span(
    identity, 'static TUNABLE_STR', '#else').replace('__unused', '[[maybe_unused]]') + r'''
#undef __arm64__
#undef TUNABLE_STR
#undef SYSCTL_OUT
void run(){
    auto query=[](const char *name, int pid=1, int user=1){
        Process p{pid,name};
        sysctl_req req{&p,user};
        return sysctl_vmm_present(nullptr,nullptr,0,&req);
    };
    for(auto name:{"WindowServer","watchdogd"})assert(query(name)==1);
    assert(query("Sandbox",0)==1 && query("Finder",42,0)==1 && native_vmm_hide_hits==0);
    dt_vmm_present = 0;
    assert(query("WindowServer")==0 && query("Sandbox",0)==0 && native_vmm_hide_hits==0);
    dt_vmm_present = 1;
    for(auto name:{"System Settings","AboutExtension","AppleIDSettings","adid","akd","cdpd",
                   "TrustedPeersHelper","bluetoothd","BlueTool","corebrightnessd","AppStore",
                   "ManagedClient","Finder","Safari","codex","sysctl","WindowServerX",""}){
        auto hits=native_vmm_hide_hits;
        assert(query(name)==0 && native_vmm_hide_hits==hits+1);
    }
    strcpy(vmm_allow,"Finder,sysctl");
    assert(query("Finder") && !query("WindowServer") && !query("Find"));
    strcpy(vmm_hide,"Finder,WindowServer");
    for(auto opt:{"all","*"}){
        strcpy(vmm_allow,opt);
        assert(query("corebrightnessd") && !query("Finder") && !query("WindowServer"));
    }
    for(auto opt:{"0","none"}){
        strcpy(vmm_allow,opt);
        assert(!query("watchdogd") && query("watchdogd",0));
    }
    IORegistryEntry root;
    // Publishing platform identity must leave the panel's declared gamut alone.
    using Bytes = std::vector<unsigned char>;
    for (const auto &gamut : {Bytes{}, Bytes{'s','R','G','B'}, Bytes{'s','R','G','B',0}, Bytes{'P','3',0}}) {
        product.gamut.bytes=gamut;
        icelandPublishIdentity(&root);
        assert(product.gamut.bytes==gamut);
    }
    assert(defaults.hpr.bytes==std::vector<unsigned char>({1,0,0,0}));
    assert(defaults.version.bytes==std::vector<unsigned char>({2,0,0,0}));
    assert(root.serial.text.size()==12);
    defaults.version.bytes[0]=9;
    root.raw.bytes={'A','B','C'};
    root.serial.text="SUPPLIED";
    icelandPublishIdentity(&root);
    assert(root.serial.text=="SUPPLIED" && defaults.version.bytes[0]==9);
    root.serial.text.clear();
    icelandPublishIdentity(&root);
    assert(root.serial.text=="ABC");
    root.raw.bytes={0};
    char serial[13],again[13],last[13]={};
    for(uint64_t chip:{0ULL,1ULL,0x1234567890abcdefULL,~0ULL}){
        icelandSerial(chip,serial);icelandSerial(chip,again);
        chosen.chip.bytes.resize(8);
        memcpy(chosen.chip.bytes.data(),&chip,8);
        root.serial.text.clear();
        icelandPublishIdentity(&root);
        assert(root.serial.text==serial);
        assert(strlen(serial)==12 && !strcmp(serial,again) && strcmp(last,serial));
        assert(strspn(serial,"ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")==12);
        memcpy(last,serial,sizeof last);
    }
    puts("PASS: VMM exact process names, opt-out and deterministic platform serial");
}
}
namespace suspendTest {
volatile uint32_t iceland_platform_sleep_ready;
bool arm64_platform_sleep_hook_present;
int platformSleepArg;
bool PE_parse_boot_argn(const char*,uint32_t *out,size_t){*out=platformSleepArg;return true;}
bool allowed(){
    void *arm64_platform_sleep_hook=arm64_platform_sleep_hook_present ? &platformSleepArg : nullptr;
    int err=0,kPMConfigPreventSystemSleep=1,gSleepDisabledFlag=1;
    do {
''' + gate + r'''
        }
    } while(false);
    return !err && !gSleepDisabledFlag;
}
int flags,tries,registered,removed,iceland_sleep_stats[8];
int gBoard,sleepWakeInterest,capabilityChange;
void IOSleep(int ms){assert(ms==250);++tries;}
struct IOService {static bool getPMRootDomain(){return flags&1;}};
bool irq(){return (flags&2) && tries>=2;}
bool (*iceland_buttons_irq_ready)()=irq;
bool (*iceland_buttons_sleep_check)()=irq;
struct IONotifier {void remove(){++removed;}} note;
IONotifier* registerSleepWakeInterest(int,void*,void*){return flags&4 ? &note : nullptr;}
IONotifier* registerPrioritySleepWakeInterest(int,void*,void*){return flags&8 ? &note : nullptr;}
int armcpu_sleep_register(int*){++registered;return flags&16 ? 0 : -1;}
void iceland_power_log(const char*,...){}
void thread_terminate(int){}
int current_thread(){return 0;}
void prepare(){
''' + span(sleep,'    auto wakeReady =', '    iceland_power_log("[sleep] READY:') + r'''
}
// XNU can send both power-on notifications after WillSleep was cancelled,
// without ever running the low-level sleepPrepare callback.
namespace wakeCycle {
''' + span(sleep, 'enum WakeSource : int', '\n') + r'''
volatile int gWakeSource = WakeNone;
constexpr unsigned kPowerIntid = 778, kWakeSource = 1;
struct Root {
    int claimed = 0, active = 0;
    void claimSystemWakeEvent(Root*, unsigned, const char*) { ++claimed; }
    void requestUserActive(Root*, const char*) { ++active; }
};
''' + span(sleep, 'int sleepShouldWake(', 'void sleepRestore()') + r'''
void cycle(Root *root, bool power){
    ''' + span(sleep, 'case kIOMessageSystemWillSleep: {', '        const bool pwrArmed').split('{',1)[1] + r'''
    if (power) assert(sleepShouldWake(kPowerIntid));
    ''' + span(sleep, 'case kIOMessageSystemWillPowerOn:', '        break;').split(':',1)[1] + r'''
    ''' + span(sleep.split('case kIOMessageSystemHasPoweredOn: {',1)[1],
               'if (root && gWakeSource == WakePower)', '        if (iceland_backlight_sleep)') + r'''
}
void check(){
    Root root;
    flags=2; tries=2;
    cycle(&root, true);
    assert(root.claimed==1 && root.active==1);
    cycle(&root, false);
    assert(root.claimed==1 && root.active==1);
    cycle(&root, true);
    assert(root.claimed==2 && root.active==2);
    puts("PASS: cancelled sleep does not replay the previous power key");
}
}
void run(){
    for(flags=0;flags<32;++flags){
        tries=registered=removed=iceland_sleep_stats[0]=0;
        iceland_platform_sleep_ready=0;
        prepare();
        for(int mask=0;mask<4;++mask){
            arm64_platform_sleep_hook_present=mask&1;platformSleepArg=mask>>1;
            assert(allowed()==(flags==31 && mask==3));
        }
        assert(tries==((flags&3)==3 ? 2 : 240));
        assert(registered==((flags&15)==15));
        assert((iceland_sleep_stats[0]==2)==(flags==31));
        assert(removed==((flags&3)==3 && flags!=31 ? !!(flags&4)+!!(flags&8) : 0));
    }
    puts("PASS: 32 sleep registration states including late IRQ and failed notification cleanup");
    wakeCycle::check();
}
}
void checkServices(){
    for(int state:{NW_STA_IDLE,NW_STA_AUTH,NW_STA_UP}){
        for(int signal:{0,-50,-75,-76,-82,-83,-100}){
            int expected=state!=NW_STA_UP ? -2 : signal<-82 ? 20 : signal<-75 ? 50 : 100;
            sync_link_quality(1,{state,signal});
            int count=events;
            sync_link_quality(1,{state,signal});
            assert(lqm==expected && events==count);
        }
    }
    sync_link_quality(1,{NW_STA_IDLE,-40});assert(lqm==-2);
    for(int mask=0;mask<8;++mask){
        gSystemAsleep=mask&1;gDisplayOff=mask&2;gClamshellDark=mask&4;
        assert(iceland_panel_dark()==(mask!=0));
    }
    gSystemAsleep=gDisplayOff=gClamshellDark=0;assert(!iceland_panel_dark());
    for(int mask=0;mask<128;++mask)for(int current:{-713,0,158}){
        BatterySnapshot s{};
        s.external=mask&1;s.present=mask&2;s.status_known=mask&4;s.external_known=mask&8;
        s.fully_charged=mask&16;s.charging=mask&32;s.current_ma=current;
        assert(s.isCharging(mask&64)==((mask&31)==15 && (mask&96)!=0 && current>0));
    }
    puts("PASS: Wi-Fi signal thresholds and disconnect, screen power, 384 charge states");
}
namespace gpuIdleTest {
struct Ring {
    uint32_t submitted = 0, cached = 0;
    uint32_t lastSubmitted() const { return submitted; }
    uint32_t completedFence() const { return cached; }
} gRing;
unsigned queries;
uint32_t issued, retired, ringDone;
bool known, submitDuringRead;
bool native_adreno_fences_detail(uint32_t *out, uint32_t *complete, uint32_t *detail) {
    ++queries;
    if (submitDuringRead) ++gRing.submitted;
    *out=issued; *complete=retired; detail[0]=ringDone;
    return known;
}
void absolutetime_to_nanoseconds(uint64_t n, uint64_t *out) { *out=n; }
bool sample(uint32_t previous, unsigned percent, bool expectPulse, bool burst=false) {
    const uint64_t NSEC_PER_MSEC=1000000, t=100*NSEC_PER_MSEC, ns=100, busyNs=percent;
    const uint64_t gentleWakeTicks=48*NSEC_PER_MSEC, uiBurstTicks=96*NSEC_PER_MSEC;
    uint32_t lastSubmitted=previous;
    uint64_t lastSubmitT=burst?t-NSEC_PER_MSEC:1, sinceSubmit=0, uiBurstUntil=0;
    uint64_t wakeUntil=previous==gRing.submitted?t+1:0;
''' + span(gpu,'        const uint32_t submitted = gRing.lastSubmitted();','        const uint32_t busyPct =') + r'''
    assert((wakeUntil>t)==expectPulse);
    if (burst) assert(uiBurstUntil==t+uiBurstTicks);
    if (newSubmission && !burst) assert(wakeUntil==t+gentleWakeTicks);
    return active;
}
void run(){
    gRing={43,42}; issued=retired=ringDone=43; known=true;
    assert(sample(42,0,true) && queries==0);  // normal display
    assert(sample(42,0,false,true) && queries==0);
    gDisplayOff=1;
    assert(sample(42,0,true) && queries==0); // new submission
    assert(sample(43,2,true) && queries==0); // busy at the 2% boundary
    assert(!sample(43,1,false) && queries==1);
    assert(gRing.cached==42); // governor must not retire jobs
    known=false; assert(sample(43,0,true));
    known=true; retired=42; assert(sample(43,0,true));
    retired=43; ringDone=42; assert(sample(43,0,true));
    ringDone=43; issued=44; assert(sample(43,0,true));
    issued=43; submitDuringRead=true; assert(sample(43,0,true));
    submitDuringRead=false; queries=0;
    gRing={44,44}; assert(!sample(44,0,false) && queries==0);
    assert(!sample(43,0,true) && queries==0);
    gRing={1,UINT32_MAX}; issued=retired=ringDone=1;
    assert(!sample(1,0,false) && queries==1);
    gDisplayOff=0;
    assert(sample(UINT32_MAX,0,true) && queries==1);
    puts("PASS: dark-frame boost, delayed retirement, unavailable fences and concurrent submission");
}
}
void checkPower(){
    gpuIdleTest::run();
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
    assert(bandwidth(1,true,true,0,350,260,true,false)==3);
    assert(bandwidth(15,true,false,100,350,260,false,true)==3);
    assert(cpuLevel(1,14,100,false,false,true,false,false,false,false)<14);
    assert(bandwidth(15,true,false,100,350,260,true,false)==3);
    assert(bandwidth(2,true,false,1,350,260)==9);
    assert(bandwidth(2,true,false,8,350,260)==11);
    assert(cpuLevel(1,14,0,false,true,true,false,false,false)<14);
    assert(cpuLevel(1,14,80,false,true,true,false,false,false)==14);
    assert(cpuLevel(0,18,0,false,false,true,false,false,false)==1);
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
    for(unsigned i=0;i<=28;++i)read(8*i,8,false);
    assert(reads==2 && w.current_.count==28);
    read(12,4,false);
    assert(reads==2);
    failAbove=1;
    read(29*8,8,false);
    assert(reads==4 && w.current_.count==1);
    failAbove=28;
    read(1008,8,false);
    read(1016,8,false);
    assert(w.current_.count==1);
    const int first=reads;
    for(int j=0;j<9;j++){read((20+j)*8,8,false);read((70+j)*8,8,false);}
    assert(reads-first==4);
    // A nested request overwrites the secondary buffer. Returning its
    // previous contents after the concurrent copy would corrupt the caller.
    read(78*8,8,true);
    read(28*8,8,false);
    assert(reads-first==6);
    read(1,500,true);
    read(1023,1,false);
    IOMemoryDescriptor b(512);
    IOStorageCompletion c;
    assert(w.doAsyncReadWrite(&b,1024,1,nullptr,&c)==kIOReturnBadArgument);
    b.direction=kIODirectionOut;
    assert(w.doAsyncReadWrite(&b,0,1,nullptr,&c)==kIOReturnNotWritable && !writes);
    b.direction=kIODirectionIn;
    failRead=true;
    assert(w.doAsyncReadWrite(&b,0,1,nullptr,&c)==0 && c.status==kIOReturnIOError && !c.bytes && w.current_.count==0);
    failRead=false;
    read(8,8,false);
    read(16,8,false);
    assert(w.current_.lba==2 && w.current_.count==28);
    read(29*8+1,16,false);
    assert(w.current_.lba==30 && w.current_.count==28);
    b.shortCopy=true;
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

namespace kernelTest {
struct Cpu { uint32_t phys_id, l2_cache_size=0, l2_cache_id=0; int type=0; };
struct Iterator { Cpu *next, *end; };
constexpr int kSuccess=0, ML_READPROP_MANDATORY=-1;
int SecureDTInitEntryIterator(Iterator entry,Iterator *iter){*iter=entry;return kSuccess;}
int SecureDTIterateEntries(Iterator *iter,Cpu **child){
    if(iter->next==iter->end)return -1;
    *child=iter->next++;return kSuccess;
}
uint32_t ml_readprop(Cpu *c,const char *key,int){
    return !strcmp(key,"reg")?c->phys_id:c->type;
}
void parse(std::vector<Cpu> &cpus){
    Iterator entry{cpus.data(),cpus.data()+cpus.size()},iter=entry;
    Cpu *child;
    int err;
''' + span(amp, 'bool low_affinity', '#endif') + r'''
    while(SecureDTIterateEntries(&iter,&child)==kSuccess){
        Cpu *cpu=child;
        int cluster_type=cpu->type;
''' + span(amp, 'const bool prime', '#endif') + r'''
        cpu->type=cluster_type;
    }
}
using proc_t=int;
struct pipe2_args { int flags; };
enum { O_CLOEXEC=1,O_CLOFORK=2,O_NONBLOCK=4,FD_CLOFORK=2,FP_CLOFORK=2,
       DTYPE_KQUEUE=10,DTYPE_NETPOLICY,DTYPE_CHANNEL,DTYPE_NEXUS };
int pipe_common(proc_t,int flags,int32_t *retval){
    retval[0]=23;retval[1]=24;return flags==7?0:1;
}
int
''' + span(darwin, 'pipe2(proc_t', '\nstatic int') + r'''
#define FILEGLOB_DTYPE(x) (x)
int setfd(int flags,int arg,int dtype=0,int guard=0,int error=0){
    struct File {int fp_flags,fp_guard_attrs,fp_glob;} file{flags,guard,dtype}, *fp=&file;
    struct Args {int arg;} args{arg}, *uap=&args;
''' + span(darwin, 'if (!error)', 'goto out;') + r'''
    return fp->fp_flags;
}
using vm_map_offset_t=uint64_t;
using vm_map_size_t=uint64_t;
#define os_add_overflow __builtin_add_overflow
constexpr int KERN_NO_SPACE=0;
uint64_t place(uint64_t lo,uint64_t hi,uint64_t size,uint64_t mask,uint64_t seed){
    struct {uint64_t min_address,max_address;} range{lo,hi};
    auto early_random=[&](){return seed;};
''' + span(align, 'vm_map_offset_t min_addr;', 'assert(VM_MAP_PAGE_ALIGNED') + r'''
    uint64_t address;
''' + span(align, 'vm_map_offset_t offset = (span', 'slot = vm_map_store_lookup') + r'''
    return address;
}
constexpr int ID_AA64ISAR0_EL1_AES_MASK=0xf0,ID_AA64ISAR0_EL1_AES_EN=0x10,
    ID_AA64ISAR0_EL1_AES_PMULL_EN=0x20,ID_AA64ISAR0_EL1_SHA1_MASK=0xf00,
    ID_AA64ISAR0_EL1_SHA1_EN=0x100,ID_AA64ISAR0_EL1_SHA2_MASK=0xf000,
    ID_AA64ISAR0_EL1_SHA2_EN=0x1000,kHasARMv8Crypto=1;
int capabilities(uint64_t isar0){
    int bits=0;
    bool gARM_FEAT_AES,gARM_FEAT_PMULL,gARM_FEAT_SHA1,gARM_FEAT_SHA256;
''' + additions(patches / 'arm64-commpage-crypto-isar0.patch').split('#else\n')[1] + r'''
    return bits;
}
using _ptf_t = uintptr_t;
enum { ptrauth_key_function_pointer=1, ptrauth_key_cxx_vtable_pointer=2 };
uintptr_t last_vptr_auth = 0;
const void *ptrauth_strip(const void *p, int){ return p; }
uintptr_t ptrauth_blend_discriminator(const void *p, uint16_t d){ return (reinterpret_cast<uintptr_t>(p) & 0xffffu) ^ (uintptr_t(d) << 16); }
const void *ptrauth_auth_data(const void *p, int key, uintptr_t auth){
    assert(key == ptrauth_key_cxx_vtable_pointer);
    last_vptr_auth = auth;
    return p;
}
_ptf_t ptrauth_auth_and_resign(_ptf_t v, int k1, uintptr_t auth, int k2, uintptr_t disc){
    assert(k1 == ptrauth_key_function_pointer && k2 == ptrauth_key_function_pointer && disc == 0x1234u);
    return v ^ (auth << 32);
}
#define ptrauth_function_pointer_type_discriminator(T) 0x1234u
_ptf_t resolve_vfpthunk(const void *self, _ptf_t pfn){
''' + span(pac, '\tif (self && pfn)', '#endif\n\treturn pfn;') + r'''
    return pfn;
}
#undef ptrauth_function_pointer_type_discriminator
void run(){
    std::vector<_ptf_t> vt(300, 0);
    vt[0x878 / 8] = 0xdeadbeefULL;
    vt[0x040 / 8] = 0xcafebabeULL;
    const void *obj = vt.data();
    const uint32_t llvm22_thunk[] = {
        0xd503245fu, 0xf9400010u, 0xaa0003f1u, 0xf2f9b431u, 0xdac11a30u,
        0xd2810f11u, 0x8b110210u, 0xf9400208u, 0xaa1003e2u, 0xaa0803f0u,
        0xaa0203f1u, 0xf2f0ca91u, 0xd71f0a11u
    };
    const uint32_t llvm18_thunk[] = {
        0xf9400010u, 0xaa0003f1u, 0xf2f9b431u, 0xdac11a30u, 0xaa1003f1u,
        0xdac147f1u, 0xeb11021fu, 0x54000040u, 0xd4388e40u, 0x91010211u,
        0xf9402208u, 0xaa1103f0u, 0xf2f0ca90u, 0xd71f0910u
    };
    last_vptr_auth = 0;
    auto r22 = resolve_vfpthunk(&obj, reinterpret_cast<_ptf_t>(llvm22_thunk));
    assert(last_vptr_auth == ptrauth_blend_discriminator(&obj, 0xcda1u));
    assert(r22 == (0xdeadbeefULL ^ (ptrauth_blend_discriminator(&vt[0x878 / 8], 0x8654u) << 32)));
    last_vptr_auth = 0;
    auto r18 = resolve_vfpthunk(&obj, reinterpret_cast<_ptf_t>(llvm18_thunk));
    assert(last_vptr_auth == ptrauth_blend_discriminator(&obj, 0xcda1u));
    assert(r18 == (0xcafebabeULL ^ (ptrauth_blend_discriminator(&vt[0x040 / 8], 0x8654u) << 32)));
    const uint32_t plain_fn[] = { 0xd503245fu, 0xd65f03c0u };
    assert(resolve_vfpthunk(&obj, reinterpret_cast<_ptf_t>(plain_fn)) == reinterpret_cast<_ptf_t>(plain_fn));
    std::vector<Cpu> sm{{0},{0x100},{0x200},{0x300},{0x400},{0x500},{0x10000},{0x10100}};
    parse(sm);
    for(unsigned i=0;i<8;++i){
        assert(sm[i].type==(i<6?'E':'P') && sm[i].l2_cache_id==(i<6?0u:1u));
        assert(sm[i].l2_cache_size==12*1024*1024);
    }
    std::vector<Cpu> qemu{{0}}, explicitDT{{0,4096,7,'P'},{0x10000,0,0,'E'}};
    parse(qemu);parse(explicitDT);
    assert(qemu[0].type=='E' && !qemu[0].l2_cache_size);
    assert(explicitDT[0].type=='P' && explicitDT[0].l2_cache_id==7 && explicitDT[1].type=='E');
    int32_t fds[2]={};
    pipe2_args args{8};
    assert(pipe2(0,&args,fds)==EINVAL && !fds[0]);
    args.flags=7;
    assert(pipe2(0,&args,fds)==0 && fds[0]==23 && fds[1]==24);
    assert(setfd(1,2)==3 && setfd(3,0)==1 && setfd(3,0,0,1)==3 && setfd(1,2,0,0,1)==1);
    for(auto kind:{DTYPE_KQUEUE,DTYPE_NETPOLICY,DTYPE_CHANNEL,DTYPE_NEXUS})
        assert(setfd(3,0,kind)==3);
    for(auto mask:{0x3fffu,0xffffu}){
        assert(!place(UINT64_MAX-10,UINT64_MAX,4096,mask,0));
        assert(!place(0x1001,0x4000,4096,mask,0));
        assert(place(0x1001,mask+1+4096,4096,mask,42)==mask+1);
        for(unsigned seed=0;seed<1000000;seed+=4093){
            auto va=place(0x1001,0x100000,4096,mask,seed);
            assert(va>=0x1001 && va+4096<=0x100000 && !(va & mask));
        }
    }
    assert(capabilities(0x1120) && capabilities(0x2120));
    for(auto partial:{0,0x1110,0x1020,0x120})assert(!capabilities(partial));
    puts("PASS: V47 identity, topology, pipe2, CLOFORK, VA alignment and ISAR0");
}
}
int main(){
    kernelTest::run();
    checkSlots();checkStorage();checkHint();waitTest::run();checkPower();checkServices();suspendTest::run();radioTest::run();identityTest::run();
    puts("PASS: 256 direct slot states, concurrent immutable reads, I/O errors and write bounds, input tail and sleep");
}
'''
with tempfile.TemporaryDirectory() as tmp:
    out=Path(tmp)/'test'
    subprocess.run([os.getenv('CXX','c++'),'-std=c++17','-Wall','-Wextra','-Werror','-O2','-pthread',
                    '-x','c++','-','-o',out],input=code,text=True,check=True)
    subprocess.run([out],timeout=12,check=True)


# Reuse the pinned IOKit doubles and the real NativeAES provider. On Linux
# supply the same CBC primitive via OpenSSL, leaving mode handling in the driver.
suite = runpy.run_path(str(unixnu / 'tests/macos/test_software_aes_selectors.py'))
headers = suite['HARNESS_HEADERS']
headers['pexpert/pexpert.h'] = 'inline bool PE_parse_boot_argn(const char*,void*,size_t){return false;}'
main = suite['HARNESS_MAIN']
libs = []
if sys.platform.startswith('linux'):
    headers['libkern/crypto/sha2.h'] = '#include <openssl/sha.h>\n'
    main = main.replace(span(main, '#include <CommonCrypto/', '#include <cassert>'), r'''
#include <openssl/aes.h>
#include <openssl/sha.h>
#include <cstring>
using CC_SHA256_CTX = SHA256_CTX;
#define CC_SHA256_Init SHA256_Init
#define CC_SHA256_Update SHA256_Update
#define CC_SHA256_Final SHA256_Final
using CCCryptorStatus = int;
constexpr int kCCEncrypt=0, kCCDecrypt=1, kCCAlgorithmAES=0, kCCSuccess=0;
int CCCrypt(int op,int,int,const void *key,size_t len,const void *iv,
            const void *in,size_t bytes,void *out,size_t capacity,size_t *moved) {
    if (bytes > capacity || bytes % 16) return -1;
    AES_KEY ctx;
    unsigned char chain[16];
    memcpy(chain,iv,16);
    auto setup = op == kCCEncrypt ? AES_set_encrypt_key : AES_set_decrypt_key;
    if (setup(static_cast<const unsigned char *>(key),len*8,&ctx)) return -1;
    AES_cbc_encrypt(static_cast<const unsigned char *>(in), static_cast<unsigned char *>(out),
                    bytes,&ctx,chain,op == kCCEncrypt ? AES_ENCRYPT : AES_DECRYPT);
    *moved=bytes;
    return 0;
}
''')
    main = main.replace(span(main, 'static_assert(sizeof(CC_SHA256_CTX)', 'static void setChipU64'), '')
    libs = ['-lcrypto']

kat = r'''
  // NIST SP 800-38A F.1 and F.5, including a carry across the counter's low byte.
  IOAESKeyData raw = {128, {0x2b,0x7e,0x15,0x16,0x28,0xae,0xd2,0xa6,
                            0xab,0xf7,0x15,0x88,0x09,0xcf,0x4f,0x3c}, 0};
  unsigned char msg[] = {0x6b,0xc1,0xbe,0xe2,0x2e,0x40,0x9f,0x96,0xe9,0x3d,0x7e,0x11,0x73,0x93,0x17,0x2a,
                         0xae,0x2d,0x8a,0x57,0x1e,0x03,0xac,0x9c,0x9e,0xb7,0x6f,0xac,0x45,0xaf,0x8e,0x51};
  const unsigned char ecb[] = {0x3a,0xd7,0x7b,0xb4,0x0d,0x7a,0x36,0x60,0xa8,0x9e,0xca,0xf3,0x24,0x66,0xef,0x97,
                               0xf5,0xd3,0xd5,0x85,0x03,0xb9,0x69,0x9d,0xe7,0x85,0x89,0x5a,0x96,0xfd,0xba,0xaf};
  const unsigned char ctr[] = {0x87,0x4d,0x61,0x91,0xb6,0x20,0xe3,0x26,0x1b,0xef,0x68,0x64,0x99,0x0d,0xb6,0xce,
                               0x98,0x06,0xf6,0x6b,0x79,0x70,0xfd,0xff,0x86,0x17,0x18,0x7b,0xb9,0xff,0xfd,0xff};
  IOAESIV counter{};
  for(unsigned i=0;i<16;i++) counter.bytes[i]=0xf0+i;
  unsigned char out[32], back[32];
  auto run = [&](unsigned op,void *in,void *dest,IOAESIV *v,IOAESKeyData *k){
    return provider->performAES(in,dest,kernel_task,sizeof msg,v,static_cast<IOAESOperation>(op),k,nullptr,nullptr);
  };
  assert(!run(2,msg,out,nullptr,&raw) && !memcmp(out,ecb,32));
  assert(!run(3,out,back,nullptr,&raw) && !memcmp(back,msg,32));
  assert(!run(0,msg,out,nullptr,&raw) && !memcmp(out,ecb,16));
  assert(!run(1,out,back,nullptr,&raw) && !memcmp(back,msg,32));
  iv=counter;
  assert(!run(4,msg,out,&iv,&raw) && !memcmp(out,ctr,32));
  assert(iv.bytes[14]==0xff && iv.bytes[15]==1);
  iv=counter;
  assert(!run(5,out,back,&iv,&raw) && !memcmp(back,msg,32));
  assert(!run(4,msg,out,nullptr,&raw));
  iv={};
  assert(!run(4,msg,back,&iv,&raw) && !memcmp(out,back,32));
  assert(run(6,msg,out,nullptr,&raw)==kIOReturnUnsupported);
  for(unsigned bits:{128u,256u}){
    raw.bits=bits;
    raw.selector=0x89c;
    setChipU64(0);
    assert(!provider->isKeySupported(raw.selector));
    assert(run(2,msg,out,nullptr,&raw)==kIOReturnUnsupported);
    setChipU64(kChip);
    assert(provider->isKeySupported(raw.selector) && !run(2,msg,out,nullptr,&raw));
    assert(!run(3,out,back,nullptr,&raw) && !memcmp(msg,back,32));
    raw.selector=0x89d;
    assert(provider->isKeySupported(raw.selector) && !run(2,msg,back,nullptr,&raw));
    assert(memcmp(out,back,32));
    for(unsigned extra:{0x835u,0x839u,0x89bu,0x8a0u,0x8a3u}){
      unsigned char eout[32], eback[32];
      raw.selector=extra;
      assert(provider->isKeySupported(extra) && !run(2,msg,eout,nullptr,&raw));
      assert(memcmp(eout,out,32) && memcmp(eout,back,32));
      assert(!run(3,eout,eback,nullptr,&raw) && !memcmp(msg,eback,32));
    }
    for(unsigned denied:{2000u,2001u,0x8a1u,1001u}){
      raw.selector=denied;
      assert(!provider->isKeySupported(denied) && run(2,msg,out,nullptr,&raw)==kIOReturnUnsupported);
    }
  }
  extendedModes=0;
  assert(!provider->isKeySupported(0x89c) && provider->getSupportedOptions()==1);
  assert(run(2,msg,out,nullptr,&raw)==kIOReturnBadArgument);
  puts("PASS: SoftwareAES ECB/CTR vectors, nullable IV and 0x89c/0x89d separation");
'''
main = main.replace('  provider->release();', kat + '  provider->release();')
with tempfile.TemporaryDirectory() as tmp:
    for name, content in headers.items():
        path = Path(tmp) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    out = Path(tmp) / 'aes'
    subprocess.run([os.getenv('CXX', 'c++'), '-std=c++17', '-DNATIVE_AES_DARWIN26=1',
                    '-Wno-deprecated-declarations', '-Wno-unknown-pragmas', '-I', tmp,
                    '-I', suite['AES_DIR'], '-x', 'c++', '-', '-o', out, *libs],
                   input=main, text=True, check=True)
    subprocess.run([out], timeout=12, check=True)


# V50 board integration and user-client ABI.
power = pkg / 'power'
bridge = (power / 'IcelandSmcBridge.cpp').read_text()
for token in ('#include "IcelandSmcProtocol.h"', 'task_get_platform_binary(task)',
              'com.apple.private.iokit.soc-limit', 'com.apple.private.applesmc.user-access',
              'IcelandSmc::openStatus(type, platform,', 'gCharge.call(selector, *args)',
              'service->attach(platform)', 'service->registerService()'):
    assert token in bridge, token
build = (power / 'build_power.py').read_text()
assert "compile_cpp(power_dir / 'IcelandSmcBridge.cpp', smc_o, inc_flags)" in build
assert "make_late(objcopy, smc_o, smc_late, 'IcelandSmcBridge.cpp')" in build
assert 'smc_late' in span(build, 'objs = [', ']')
assert 'iceland_smc_publish(platform);' in (power / 'IcelandThermalLevel.cpp').read_text()

wake = span(sleep, 'IOReturn sleepWakeInterest(', 'iceland_wifi_net_sleep(false)')
assert 'iceland_backlight_sleep(false)' in wake and 'iceland_touch_sleep(false)' in wake
hardware = span(panel, 'bool applyHardwareLevel(', 'class IcelandBacklight')
assert 'verify = force || shown == 0u || gLastShown <= 0' in hardware
retry = span(hardware, 'for (unsigned attempt = 0; !icOk && attempt <= 3u;', 'if (!icOk || !verify) continue;')
assert 'if (attempt) setupBusPins(kBuses[i]);' in retry
for reg in ('kRegBrtLsb', 'kRegBrtMsb', 'kRegBlEnable'):
    assert f'ktzWriteReg(kBuses[i], {reg},' in retry
    assert f'ktzReadReg(kBuses[i], {reg},' in hardware
assert 'icOk = rbOk && rbLvl == shown && (rbEn & 1u) == en;' in hardware
assert 'wakeTimer = IOTimerEventSource::timerEventSource(this, &IcelandBacklight::wakeFired)' in panel
fired = span(panel, 'static void wakeFired(', 'static void fadeStep(')
assert 'gDisplayOff' not in fired and 'self->applyCurrentChecked(true)' in fired
failure = fired.split('else if (__atomic_load_n(&gWakeHwRetries, __ATOMIC_ACQUIRE) < 4u) {')[1].split('}')[0]
assert '__atomic_add_fetch(&gWakeHwRetries, 1u,' in failure and 'sender->setTimeoutMS(' in failure

rx = span(wifi, 'void flush_rx() {', '\n}')
assert 'ifnet_input(gIf, packets, nullptr)' in rx
assert 'ifnet_stat_increment_in' not in rx and 'gRxPendingBytes' not in wifi
assert series.count('iceland-dlil-progress.patch') == 1
dlil = additions(patches/'iceland-dlil-progress.patch')
assert dlil.count('if (opd_dlil_owns_stats(ifp))')==2
assert 'if (!gCachedScan) return ENOMEM;' in wifi
runtime = (pkg / "wifi/IcelandWifiRuntime.cpp").read_text()
for hook in ('boot_cpu_kick', 'boot_kthread_report', 'gStall.kicked'):
    assert hook not in wifi and hook not in runtime
# Exercise the production owner predicate, delayed callback and stall policy.
watch = r"""
#include <cstdint>
#include <cassert>
#include <cstring>
#include <cstdio>
uint32_t gRxFrames;
struct If { unsigned if_capabilities; } device={1},other={1},legacy={0};
using ifnet_t=If*;
constexpr unsigned IFCAP_SKYWALK=1;
ifnet_t gIf=&device;
struct ifnet_stats_param { uint64_t packets_in, packets_out; };
uint64_t received;
bool failed;
int ifnet_stat(ifnet_t, ifnet_stats_param *p){p->packets_in=received;return failed;}
struct IOService {
  static IOService *getServiceRoot(){static IOService s;return &s;}
  void setProperty(const char *k,void *,unsigned n){assert(!strcmp(k,"OPDWifiHistory") && n==12304);}
};
constexpr unsigned NW_STA_UP=3;
struct nw_wifi_status {uint32_t state, freq_mhz;};
uint32_t gRxNoBuffer;
uint32_t opd_wifi_msi_count(){return 12;}
uint64_t continuous_ms(){return 77000;}
using thread_call_param_t=void*;
bool gPower=true,gSleepRadioOff=false;
unsigned gScanning, completions;
const int kEvScanDone=1;
void post_event(int,void*,int){++completions;}
""" + span(wifi,'extern "C" ifnet_t opd_wifi_direct_ifnet(void) {','// Called once the module') + span(dlil,'static inline bool','}') + "}\n" + span(wifi,'void cached_scan_done(', 'void on_connect_done(') + r"""
""" + span(wifi, 'struct RadioEvents {', 'int gAssocResult') + span(wifi, 'struct Kinds {', '// Receive measurements') + span(wifi,'struct InputProgress {', '// IOKit') + span(wifi,'extern "C" void opd_wifi_refill(uint32_t freeBefore, uint32_t posted, uint32_t missing) {','// Rows for the board log') + r"""
int main(){
    assert(opd_dlil_owns_stats(&device) && !opd_dlil_owns_stats(&other) && opd_dlil_owns_stats(&legacy));
    gScanning=1;cached_scan_done(nullptr,nullptr);assert(gScanning && !completions);
    gScanning=0;cached_scan_done(nullptr,nullptr);assert(completions==1);
    gSleepRadioOff=true;cached_scan_done(nullptr,nullptr);assert(completions==1);
    gSleepRadioOff=false;
    nw_wifi_status up{NW_STA_UP,5240};
    for(unsigned n=0;n<15;++n)sample_input(up,n,gRadio.generation);
    assert(gHistory.count==3 && !gHistory.data[2][22]);
    ++gRxFrames;sample_input(up,16,gRadio.generation);
    ++gRxFrames;sample_input(up,17,gRadio.generation);
    assert(gHistory.count==4 && gHistory.data[3][22]==1);
    assert(!gHistory.data[3][23]);
    ++received;sample_input(up,20,gRadio.generation);
    assert(gHistory.data[4][23]==1);
    InputProgress q{};
    q.observe(true,1,1,0); q.observe(true,1,2,0); q.observe(true,2,3,0);
    assert(!q.gaps && !q.streak);
    q.observe(true,2,4,0); q.observe(false,2,5,0); q.observe(true,2,6,0);
    assert(!q.gaps && !q.streak);
    q.observe(true,2,UINT32_MAX,0);q.observe(true,2,1,0);
    assert(!q.gaps && !q.streak);
    for(int i=0;i<20;i++){q.observe(true,2,2+i,0);q.observe(true,2,2+i,0);}
    assert(!q.gaps);
    q.observe(true,2,100,0);q.observe(true,2,101,0);
    q.observe(true,2,101,0);q.observe(true,2,101,2);
    assert(q.gaps==1 && q.resumed==1);
    sample_input(up,25,999);assert(gHistory.count==5);
    failed=true;sample_input(up,25,gRadio.generation);assert(gHistory.count==5);failed=false;
    uint8_t frame[42]={};frame[12]=8;frame[13]=6;
    for(unsigned n=0;n<14;++n)note_frame(frame,n,false);
    note_frame(frame,42,true);note_frame(frame,42,false);
    frame[13]=0;frame[14]=0x45;frame[23]=17;frame[35]=67;frame[37]=68;
    note_frame(frame,41,false);note_frame(frame,42,false);
    assert(gKindsIn.dhcp==1 && gKindsIn.arp==1 && gKindsOut.arp==1);
    opd_wifi_refill(127,23,2);opd_wifi_refill(99,21,0);
    radioBoundary();sample_input(up,26,gRadio.generation);
    assert(gHistory.count==6 && gHistory.data[5][1]==1 && gHistory.data[5][3]==5240);
    assert(gHistory.data[5][18]==2 && gHistory.data[5][19]==99 && gHistory.data[5][21]==2);
    for(unsigned n=0;n<132;n++){gRxFrames=n;sample_input(up,n*5,gRadio.generation);}
    assert(gHistory.count==128 && gHistory.next<128);
    assert(gHistory.data[(gHistory.next+127)%128][12]==131);
    puts("PASS: independent DLIL progress, inactivity, disconnect, counter reset, refill and history wrap");
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp)/'watch'
    subprocess.run([os.getenv('CXX','c++'),'-std=c++17','-x','c++','-','-o',exe], input=watch, text=True, check=True)
    subprocess.run([exe],check=True)
ath = Path(__file__).with_name('ath12k-power.patch').read_text()
for name, targets in [('dp-peer-id-zero', '"dp_peer.c"'), ('dp-bank-profile-null', '"dp.c"'),
                      ('fast-scan-no-11d', '"mac.c", "wmi.c"')]:
    filename = f'ath12k-{name}.patch'
    assert f'("{filename}", [{targets}])' in ath and f'+++ b/tools/patches/{filename}' in ath

smc = r'''
#include "IcelandSmcProtocol.h"
#include <cassert>
#include <cstdio>
#include <initializer_list>
using namespace IcelandSmc;
static_assert(sizeof(SmcKeyData) == 0x50);
static_assert(offsetof(SmcKeyData, keyInfoSize) == 0x1c && offsetof(SmcKeyData, result) == 0x28);
static_assert(offsetof(SmcKeyData, data8) == 0x2a && offsetof(SmcKeyData, bytes) == 0x30);

struct Args {
    unsigned scalarInputCount, scalarOutputCount;
    bool structureInputDescriptor, structureOutputDescriptor;
    unsigned structureInputSize, structureOutputSize;
    const void *structureInput;
    void *structureOutput;
};

int main() {
    for (unsigned type : {0u, 1u, 2u, UINT32_MAX})
        for (unsigned flags = 0; flags < 8; ++flags)
            assert(openStatus(type, flags & 1, flags & 2, flags & 4) ==
                   (type >= 2 ? Status::Unsupported : flags == 7 ? Status::Ok : Status::NotPrivileged));

    ChargeState state;
    Args empty{};
    assert(state.call(3, empty) == Status::Unsupported);
    for (unsigned sel : {0u, 1u, 2u}) {
        assert(state.call(sel, empty) == (sel == 2 ? Status::BadArgument : Status::Ok));
        for (unsigned n = 0; n < 6; ++n) {
            Args bad{n == 0, n == 1, n == 2, n == 3, n == 4, n == 5, nullptr, nullptr};
            assert(state.call(sel, bad) == Status::BadArgument);
        }
    }

    struct Buffer { SmcKeyData key; uint8_t tail[0xa8 - 0x50]; } input{}, output{};
    auto &in = input.key;
    const auto &out = output.key;
    in.data8 = 8;
    for (unsigned size : {0x4fu, 0x50u, 0x51u, 0xa8u, 0xa9u}) {
        Args args{0, 0, false, false, size, size, &input, &output};
        if (size != 0x50 && size != 0xa8) {
            assert(state.call(2, args) == Status::BadArgument);
            continue;
        }
        auto bad = args;
        bad.structureOutputSize = size == 0x50 ? 0xa8 : 0x50;
        assert(state.call(2, bad) == Status::BadArgument);
        bad = args;
        bad.structureOutput = nullptr;
        assert(state.call(2, bad) == Status::BadArgument);
        bad = args;
        bad.structureInput = nullptr;
        assert(state.call(2, bad) == Status::BadArgument);

        auto call = [&](unsigned cmd, unsigned result = 0) {
            in.data8 = cmd;
            memset(&output, 0xa5, sizeof(output));
            assert(state.call(2, args) == Status::Ok && args.structureOutputSize == size);
            assert(out.result == result && out.data8 == cmd);
            for (auto byte : output.tail) assert(byte == (size == 0x50 ? 0xa5 : 0));
        };
        in = {};
        in.data32 = UINT32_MAX;
        call(8, 0xb8);
        for (unsigned cmd : {5, 6, 9}) call(cmd, 0x84);
        in.key = 0x43484c53;
        call(8, 0xb8);
        call(9);
        assert(out.key == in.key && out.keyInfoSize == 2 && out.keyInfoType == 0x75693136 &&
               out.keyInfoAttr == 0xd0);
        in.keyInfoSize = 1;
        for (unsigned cmd : {5, 6}) {
            in.data8 = cmd;
            assert(state.call(2, args) == Status::BadArgument);
        }
        in.keyInfoSize = 2;
        unsigned expected = 100, high = 0;
        for (unsigned limit = 0; limit <= 255; ++limit) {
            in.bytes[0] = limit;
            in.bytes[1] = limit + 1;
            if (!limit || (limit >= 50 && limit <= 100)) {
                call(6);
                expected = limit ? limit : 100;
                high = limit + 1;
            } else {
                in.data8 = 6;
                assert(state.call(2, args) == Status::BadArgument);
            }
            call(5);
            assert(out.keyInfoSize == 2 && out.bytes[0] == expected && out.bytes[1] == high);
        }
    }
    puts("PASS: V50 SMC access, ABI, selectors and all CHLS limits in both layouts");
}
'''
with tempfile.TemporaryDirectory() as tmp:
    binary = Path(tmp) / 'smc'
    subprocess.run([os.getenv('CXX', 'c++'), '-std=c++17', '-Wall', '-Wextra', '-Werror',
                    '-I', power, '-x', 'c++', '-', '-o', binary], input=smc, text=True, check=True)
    subprocess.run([binary], check=True)
