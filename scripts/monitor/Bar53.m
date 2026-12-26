// SPDX-License-Identifier: MIT
#import <AppKit/AppKit.h>
#import <IOKit/IOKitLib.h>
#import <mach/mach.h>
#include <time.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <math.h>

// OPDThermalSample: two 64-bit monotonic timestamps, four temperatures,
// four validity masks, all little-endian. Never substitute GPU or battery.
typedef struct {
    uint64_t ts, batteryTs;
    int32_t m,p,gpu,battery;
    uint32_t validM,validP,validGPU,validBattery;
} Sample;
_Static_assert(sizeof(Sample)==48, "V38 sample layout");
static int hottest(const Sample *s,uint64_t now) {
    if (!s->ts || s->ts>now || now-s->ts>1000 ||
        s->validM!=0xfff || s->validP!=0xf ||
        s->m<=0 || s->m>1500 || s->p<=0 || s->p>1500) return -1;
    return s->m>s->p ? s->m : s->p;
}
static int temperature(Sample *s) {
    static io_service_t battery=IO_OBJECT_NULL;
    if (!battery) battery=IOServiceGetMatchingService(kIOMainPortDefault,IOServiceMatching("AppleSmartBattery"));
    if (!battery) return -1;
    NSData *data=CFBridgingRelease(IORegistryEntryCreateCFProperty(battery,CFSTR("OPDThermalSample"),kCFAllocatorDefault,0));
    if (![data isKindOfClass:NSData.class] || data.length!=sizeof(*s)) {
        IOObjectRelease(battery); battery=IO_OBJECT_NULL; return -1;
    }
    memcpy(s,data.bytes,sizeof(*s));
    return hottest(s,clock_gettime_nsec_np(CLOCK_UPTIME_RAW)/1000000);
}
static host_t hostPort(void) {
    static host_t port=MACH_PORT_NULL;
    if (!port) port=mach_host_self();
    return port;
}
static int cpuPercent(void) {
    static host_cpu_load_info_data_t prev;
    static BOOL ready=NO;
    host_cpu_load_info_data_t cur={0};
    mach_msg_type_number_t count=HOST_CPU_LOAD_INFO_COUNT;
    if (host_statistics(hostPort(),HOST_CPU_LOAD_INFO,(host_info_t)&cur,&count)!=KERN_SUCCESS) {
        ready=NO; return -1;
    }
    uint64_t all=0,idle=0;
    for(int k=0;k<CPU_STATE_MAX;k++) {
        const uint32_t d=(uint32_t)(cur.cpu_ticks[k]-prev.cpu_ticks[k]);
        all+=d;
        if(k==CPU_STATE_IDLE) idle=d;
    }
    prev=cur;
    if (!ready) { ready=YES; return -1; }
    return all ? (int)llround(100.0*(all-idle)/all) : -1;
}
static int memoryPercent(uint64_t *used,uint64_t total) {
    vm_statistics64_data_t v={0};
    mach_msg_type_number_t count=HOST_VM_INFO64_COUNT;
    if (!total || host_statistics64(hostPort(),HOST_VM_INFO64,(host_info64_t)&v,&count)!=KERN_SUCCESS) return -1;
    uint64_t pages=(uint64_t)v.wire_count+v.compressor_page_count;
    if (v.internal_page_count>v.purgeable_count) pages+=v.internal_page_count-v.purgeable_count;
    *used=pages*(uint64_t)vm_page_size;
    return *used<=total ? (int)llround(100.0*(*used)/total) : -1;
}
static NSString *percent(int n) {
    return n<0 ? @"—" : [NSString stringWithFormat:@"%d%%",n];
}
@interface Bar : NSObject
@property(strong) NSStatusItem *item;
@property(strong) NSMenuItem *cpu,*temp,*mem;
@property(copy) NSString *previous;
@property uint64_t total;
@end
@implementation Bar
- (void)start {
    self.total=NSProcessInfo.processInfo.physicalMemory;
    self.item=[NSStatusBar.systemStatusBar statusItemWithLength:NSVariableStatusItemLength];
    NSMenu *menu=[[NSMenu alloc] initWithTitle:@""];
    self.cpu=[menu addItemWithTitle:@"" action:NULL keyEquivalent:@""];
    self.temp=[menu addItemWithTitle:@"" action:NULL keyEquivalent:@""];
    self.mem=[menu addItemWithTitle:@"" action:NULL keyEquivalent:@""];
    [menu addItem:NSMenuItem.separatorItem];
    [menu addItemWithTitle:@"退出" action:@selector(terminate:) keyEquivalent:@""];
    self.item.menu=menu;
    self.item.button.font=[NSFont monospacedDigitSystemFontOfSize:13 weight:NSFontWeightRegular];
    [self tick:nil];
    NSTimer *timer=[NSTimer timerWithTimeInterval:3.0 target:self selector:@selector(tick:) userInfo:nil repeats:YES];
    timer.tolerance=0.4;
    [NSRunLoop.mainRunLoop addTimer:timer forMode:NSRunLoopCommonModes];
}
- (void)tick:(NSTimer *)timer {
    @autoreleasepool {
        Sample s={0};
        int cpu=cpuPercent(),temp=temperature(&s);
        uint64_t bytes=0;
        int mem=memoryPercent(&bytes,self.total);
        NSString *heat=temp<0 ? @"—°C" : [NSString stringWithFormat:@"%d°C",(temp+5)/10];
        NSString *title=[NSString stringWithFormat:@"CPU %@  %@  内存 %@",percent(cpu),heat,percent(mem)];
        if (![title isEqualToString:self.previous]) {
            self.item.button.title=title;
            self.previous=title;
        }
        self.cpu.title=[NSString stringWithFormat:@"CPU 占用    %@",percent(cpu)];
        self.temp.title=temp<0 ? @"CPU 温度    暂无有效读数" :
            [NSString stringWithFormat:@"CPU 温度    %.1f°C   ·   %.1f°C",s.m/10.,s.p/10.];
        self.mem.title=mem<0 ? @"内存    —" : [NSString stringWithFormat:@"内存    %.1f / %.1f GiB",bytes/1073741824.,self.total/1073741824.];
    }
}
@end
int main(int argc,const char **argv) {
    @autoreleasepool {
        if (argc==2 && !strcmp(argv[1],"--test")) {
            Sample s={.ts=600,.m=431,.p=502,.gpu=901,.battery=3200,.validM=0xfff,.validP=15};
            if(hottest(&s,700)!=502 || hottest(&s,1601)>=0 || hottest(&s,599)>=0) return 1;
            s.m=587; if(hottest(&s,700)!=587) return 2;
            s.validP=7; if(hottest(&s,700)>=0) return 3;
            s.validP=15;s.validM=255; if(hottest(&s,700)>=0) return 4;
            s.validM=4095;s.p=0; if(hottest(&s,700)>=0) return 5;
            puts("THERMAL_OK"); return 0;
        }
        if (argc==2 && !strcmp(argv[1],"--sample")) {
            cpuPercent(); [NSThread sleepForTimeInterval:1.0];
            Sample s={0}; uint64_t used=0, total=NSProcessInfo.processInfo.physicalMemory;
            int cpu=cpuPercent(),temp=temperature(&s),mem=memoryPercent(&used,total);
            printf("cpu=%d temp=%.1f M=%.1f P=%.1f mem=%d used=%llu total=%llu ts=%llu\n",cpu,temp/10.,s.m/10.,s.p/10.,mem,(unsigned long long)used,(unsigned long long)total,(unsigned long long)s.ts);
            return (cpu<0 || temp<0 || mem<0) ? 1 : 0;
        }
        if (argc!=1) return 64;
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
        Bar *bar=[Bar new];
        [bar start];
        [NSApp run];
    }
    return 0;
}
