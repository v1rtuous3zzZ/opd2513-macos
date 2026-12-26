#include <IOKit/IOKitKeys.h>
#include <IOKit/IOLib.h>
#include <IOKit/IOService.h>
#include <IOKit/IOUserClient.h>
#include <kern/task.h>
#include <libkern/c++/OSBoolean.h>
#include <libkern/c++/OSSymbol.h>
#include <mach/kmod.h>
#include <pexpert/pexpert.h>
#include "IcelandSmcProtocol.h"

extern "C" {
extern kmod_info_t g_kernel_kmod_info;
void iceland_power_log(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
void iceland_smc_static_init(void) __asm__("__GLOBAL__sub_I_IcelandSmcBridge.cpp");
void iceland_smc_publish(IOService *platform);
uint32_t iceland_smc_charge_limit(void);
}

namespace {
IcelandSmc::ChargeState gCharge;

bool entitled(task_t task, const char *name) {
    OSObject *value = IOUserClient::copyClientEntitlement(task, name);
    const bool held = value == kOSBooleanTrue;
    OSSafeReleaseNULL(value);
    return held;
}
}

uint32_t iceland_smc_charge_limit(void) {
    return gCharge.read() & 0xffu;
}

class AppleSMC : public IOService {
    OSDeclareDefaultStructors(AppleSMC)
    IOReturn openClient(task_t, void *, UInt32, OSDictionary *, IOUserClient **);
public:
    IOReturn newUserClient(task_t task, void *security, UInt32 type, OSDictionary *properties,
                           IOUserClient **handler) override {
        return openClient(task, security, type, properties, handler);
    }
    IOReturn newUserClient(task_t task, void *security, UInt32 type, IOUserClient **handler) override {
        return openClient(task, security, type, nullptr, handler);
    }
};
OSDefineMetaClassAndStructors(AppleSMC, IOService)

class AppleSMCClient : public IOUserClient {
    OSDeclareDefaultStructors(AppleSMCClient)
public:
    bool start(IOService *provider) override {
        if (!OSDynamicCast(AppleSMC, provider) || !IOUserClient::start(provider)) return false;
        setProperty(kIOUserClientDefaultLockingKey, kOSBooleanTrue);
        return true;
    }

    IOReturn clientClose() override {
        terminate();
        return kIOReturnSuccess;
    }

    void free() override { IOUserClient::free(); }

    IOReturn externalMethod(uint32_t selector, IOExternalMethodArguments *args,
                            IOExternalMethodDispatch *, OSObject *, void *) override {
        if (!args) return kIOReturnBadArgument;
        if (isInactive()) return kIOReturnNotAttached;
        const auto status = gCharge.call(selector, *args);
        if (status == IcelandSmc::Status::Unsupported) return kIOReturnUnsupported;
        return status == IcelandSmc::Status::Ok ? kIOReturnSuccess : kIOReturnBadArgument;
    }
};
OSDefineMetaClassAndStructors(AppleSMCClient, IOUserClient)

IOReturn AppleSMC::openClient(task_t task, void *security, UInt32 type, OSDictionary *properties,
                              IOUserClient **handler) {
    if (!handler) return kIOReturnBadArgument;
    *handler = nullptr;
    const bool platform = task && task_get_platform_binary(task) != 0;
    const auto status = IcelandSmc::openStatus(type, platform,
        platform && entitled(task, "com.apple.private.iokit.soc-limit"),
        platform && entitled(task, "com.apple.private.applesmc.user-access"));
    if (status == IcelandSmc::Status::Unsupported) return kIOReturnUnsupported;
    if (status != IcelandSmc::Status::Ok) return kIOReturnNotPrivileged;

    AppleSMCClient *client = OSTypeAlloc(AppleSMCClient);
    if (!client) return kIOReturnNoMemory;
    if (!client->initWithTask(task, security, type, properties) || !client->attach(this)) {
        client->release();
        return kIOReturnError;
    }
    if (!client->start(this)) {
        client->detach(this);
        client->release();
        return kIOReturnError;
    }
    *handler = client;
    return kIOReturnSuccess;
}

void iceland_smc_publish(IOService *platform) {
    uint32_t enabled = 1u;
    (void)PE_parse_boot_argn("icesmc", &enabled, sizeof(enabled));
    if (!enabled || !platform) return;

    const OSSymbol *name = OSSymbol::withCStringNoCopy("AppleSMC");
    if (!name) return;
    const bool exists = OSMetaClass::getMetaClassWithName(name) != nullptr;
    name->release();
    if (exists) return;

    void *handle = OSMetaClass::preModLoad(g_kernel_kmod_info.name);
    if (!handle) return;
    iceland_smc_static_init();
    if (OSMetaClass::postModLoad(handle) != 0) {
        iceland_power_log("[smc] registration failed\n");
        return;
    }

    AppleSMC *service = OSTypeAlloc(AppleSMC);
    if (!service) return;
    if (service->init() && service->setProperty("IOUserClientClass", "AppleSMCClient") &&
        service->attach(platform)) {
        if (service->start(platform)) service->registerService();
        else service->detach(platform);
    }
    service->release();
}
