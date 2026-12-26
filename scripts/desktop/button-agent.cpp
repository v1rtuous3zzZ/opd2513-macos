// SPDX-License-Identifier: BSD-2-Clause-Patent
// Listen only to OPD2513 board actions. No key or pointer event capture.
#include <CoreFoundation/CoreFoundation.h>
#include <CoreGraphics/CoreGraphics.h>
#include <IOKit/IOKitLib.h>
#include <IOKit/IOMessage.h>
#include <IOKit/pwr_mgt/IOPMLib.h>
#include <dlfcn.h>
#include <spawn.h>
#include <unistd.h>
#include <sys/wait.h>
#include <cerrno>
#include <cstring>
#include "OpdButtons.h"

extern char **environ;
namespace {
using Get = Boolean (*)();
using Set = void (*)(Boolean, Boolean, Boolean, Boolean);
Get enabled = nullptr, switching = nullptr;
Set setEnabled = nullptr;

bool keyboardAPI() {
    void *lib = dlopen("/System/Library/PrivateFrameworks/UniversalAccess.framework/Frameworks/"
                       "UniversalAccessCore.framework/UniversalAccessCore", RTLD_NOW | RTLD_LOCAL);
    if (!lib) return false;
    enabled = reinterpret_cast<Get>(dlsym(lib, "UAVirtualKeyboardIsEnabled"));
    switching = reinterpret_cast<Get>(dlsym(lib, "UASwitchControlIsEnabled"));
    setEnabled = reinterpret_cast<Set>(dlsym(lib, "UAVirtualKeyboardSetEnabled"));
    return enabled && switching && setEnabled;
}

void display() {
    CGDirectDisplayID id = CGMainDisplayID();
    if (!id) return;
    if (CGDisplayIsAsleep(id)) {
        static IOPMAssertionID activity = kIOPMNullAssertionID;
        IOPMAssertionDeclareUserActivity(CFSTR("OPD2513 power button"), kIOPMUserActiveLocal, &activity);
        return;
    }
    char tool[] = "/usr/bin/pmset", op[] = "displaysleepnow";
    char *args[] = {tool, op, nullptr};
    pid_t pid;
    if (!posix_spawn(&pid, tool, nullptr, nullptr, args, environ)) {
        while (waitpid(pid, nullptr, 0) == -1 && errno == EINTR) {}
    }
}

bool readAction(io_service_t service, uint32_t &value) {
    CFTypeRef property = IORegistryEntryCreateCFProperty(service, CFSTR("OPDButtonAction"), kCFAllocatorDefault, 0);
    if (!property) return false;
    int64_t raw = 0;
    bool ok = CFGetTypeID(property) == CFNumberGetTypeID() &&
              CFNumberGetValue(static_cast<CFNumberRef>(property), kCFNumberSInt64Type, &raw);
    CFRelease(property);
    if (ok) value = static_cast<uint32_t>(raw);
    return ok;
}

void changed(void *context, io_service_t service, natural_t message, void *) {
    if (message == kIOMessageServiceIsTerminated) {
        CFRunLoopStop(CFRunLoopGetCurrent());
        return;
    }
    if (message != kIOMessageServicePropertyChange) return;
    uint32_t &last = *static_cast<uint32_t *>(context);
    uint32_t value;
    if (!readAction(service,value) || value == last) return;
    last = value;
    if ((value & 255) == opd::Keyboard) {
        if (access("/Library/Input Methods/ErhaiTouchKeyboard.app/Contents/MacOS/ErhaiTouchKeyboard", X_OK) == 0) {
            CFNotificationCenterPostNotification(CFNotificationCenterGetDistributedCenter(),
                CFSTR("org.opd2513.toggle"), nullptr, nullptr, true);
        } else if (setEnabled && enabled && switching && !switching() && !enabled())
            setEnabled(true, false, true, true);
    } else if ((value & 255) == opd::Display) {
        display();
    }
}
}

int main(int argc, char **argv) {
    const bool available = keyboardAPI();
    if (argc == 2 && !std::strcmp(argv[1],"--probe")) return available ? 0 : 1;
    if (argc != 1) return 2;
    io_service_t service = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("NativeHidInput"));
    if (!service) return 0;
    uint32_t last = 0;
    if (!readAction(service,last)) { IOObjectRelease(service); return 0; }
    IONotificationPortRef port = IONotificationPortCreate(kIOMainPortDefault);
    if (!port) { IOObjectRelease(service); return 1; }
    io_object_t registration = IO_OBJECT_NULL;
    IOReturn rc = IOServiceAddInterestNotification(port, service, kIOGeneralInterest, changed, &last, &registration);
    if (rc == kIOReturnSuccess) {
        CFRunLoopAddSource(CFRunLoopGetCurrent(), IONotificationPortGetRunLoopSource(port), kCFRunLoopDefaultMode);
        CFRunLoopRun();
        IOObjectRelease(registration);
    }
    IONotificationPortDestroy(port);
    IOObjectRelease(service);
    return rc == kIOReturnSuccess ? 0 : 1;
}
