// LoginWindow only. Follow the native UniversalAccessCore call used by Erhai.
// https://github.com/yzddmr6/onepluspad-2pro-macos/blob/c5dee36fa8637bc6b558168fc0609f5ae8750547/userland/osk/erhai-osk.m
function run(argv) {
    ObjC.import('Foundation')
    ObjC.bindFunction('dlopen', ['void *', ['char *', 'int']])
    const core = '/System/Library/PrivateFrameworks/UniversalAccess.framework/Frameworks/UniversalAccessCore.framework/UniversalAccessCore'
    $.dlopen(core, 0x2 | 0x8) // RTLD_NOW | RTLD_GLOBAL
    ObjC.bindFunction('UAVirtualKeyboardIsEnabled', ['bool', []])
    ObjC.bindFunction('UAVirtualKeyboardSetEnabled', ['void', ['bool', 'bool', 'bool', 'bool']])
    ObjC.bindFunction('UASwitchControlIsEnabled', ['bool', []])
    if (argv.length) return
    if (!$.UASwitchControlIsEnabled() && !$.UAVirtualKeyboardIsEnabled()) {
        $.UAVirtualKeyboardSetEnabled(true, false, true, true)
    }
}
