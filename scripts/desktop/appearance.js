// Apply only the selected user's desktop preferences. Never change display modes.
ObjC.import('AppKit')

const prefs = {
    'com.apple.universalaccess': {reduceMotion: true},
    'com.apple.Accessibility': {ReduceMotionEnabled: true},
    'NSGlobalDomain': {NSAutomaticWindowAnimationsEnabled: false, NSScrollAnimationEnabled: false},
    'com.apple.dock': {launchanim: false, magnification: false, mineffect: 'scale', 'show-recents': false},
    'com.apple.finder': {DisableAllAnimations: true},
    'com.apple.loginwindow': {TALLogoutSavesState: false, LoginwindowLaunchesRelaunchApps: false},
    'com.apple.assistant.support': {'Assistant Enabled': false},
    'com.apple.Siri': {StatusMenuVisible: false},
    'com.apple.WindowManager': {StandardHideWidgets: true, StageManagerHideWidgets: true}
}
const unpin = new Set([
    'MobileSMS','mail','Maps','Photos','FaceTime','mobilephone','iCal','AddressBook',
    'reminders','TV','Music','games','ScreenContinuity','podcasts','iBooks','News',
    'weather','stocks','Chess','Home','Freeform','PhotoBooth','Siri'
].map(name => 'com.apple.' + name))
const still = '/System/Library/Desktop Pictures/.wallpapers/Sonoma Horizon/Sonoma Horizon.heic'
const ws = $.NSWorkspace.sharedWorkspace
const ud = $.NSUserDefaults.standardUserDefaults
const dock = 'com.apple.dock'
const pins = 'persistent-apps'

function get(domain, key) {
    const dict = ud.persistentDomainForName(domain)
    return has(dict) ? dict.objectForKey(key) : dict
}
function has(value) { return !value.isNil() }
function id(tile) {
    const data = tile.objectForKey('tile-data')
    return has(data) ? ObjC.unwrap(data.objectForKey('bundle-identifier')) : null
}
function keys(domain) {
    return Object.keys(prefs[domain]).concat(domain === dock ? [pins] : [])
}
function backup(file, screen) {
    const original = $.NSMutableDictionary.alloc.init
    for (const domain of Object.keys(prefs)) {
        const values = $.NSMutableDictionary.alloc.init
        for (const key of keys(domain)) {
            const value = get(domain, key)
            if (has(value)) values.setObjectForKey(value, key)
        }
        original.setObjectForKey(values, domain)
    }
    original.setObjectForKey(ws.desktopImageURLForScreen(screen).path, 'wallpaper')
    if (!original.writeToFileAtomically(file, true)) throw Error('Could not save original preferences')
}
function leanDock(tiles) {
    const keep = $.NSMutableArray.alloc.init
    for (let i=0; i<tiles.count; i++) {
        const tile = tiles.objectAtIndex(i)
        if (!unpin.has(id(tile))) keep.addObject(tile)
    }
    return keep
}
function run(argv) {
    const [profile, file] = argv
    const apply = profile === 'developer'
    if (!apply && profile !== 'full') throw Error('Invalid profile')
    const screen = $.NSScreen.mainScreen
    if (!has(screen)) throw Error('No desktop session')
    const tiles = get(dock, pins)
    if (apply && (!has(tiles) || !+tiles.count)) throw Error('Dock not initialized')
    if (!$.NSFileManager.defaultManager.fileExistsAtPath(file)) {
        if (!apply) return
        backup(file, screen)
    }
    const original = $.NSDictionary.dictionaryWithContentsOfFile(file)
    if (!has(original)) throw Error('Unreadable desktop backup')
    const path = apply ? still : original.objectForKey('wallpaper').js
    const url = $.NSURL.fileURLWithPath(path)
    if (!$.NSFileManager.defaultManager.fileExistsAtPath(path)) throw Error('Missing wallpaper')
    if (ws.desktopImageURLForScreen(screen).path.js !== path &&
        !ws.setDesktopImageURLForScreenOptionsError(url, screen, $.NSDictionary.dictionary, Ref()))
        throw Error('Wallpaper change failed')
    for (const domain of Object.keys(prefs)) {
        const values = original.objectForKey(domain)
        if (!has(values)) throw Error('Missing backup domain ' + domain)
        const changes = $.NSMutableDictionary.alloc.init
        const removed = $.NSMutableArray.alloc.init
        for (const key of keys(domain)) {
            let next = values.objectForKey(key)
            if (apply) {
                if (key === pins) {
                    next = leanDock(tiles)
                } else {
                    const v = prefs[domain][key]
                    next = typeof v === 'boolean' ? $.NSNumber.numberWithBool(v) : $(v)
                }
            }
            if (has(next)) changes.setObjectForKey(next, key)
            else removed.addObject(key)
        }
        const target = domain === 'NSGlobalDomain' ? $.kCFPreferencesAnyApplication : $(domain)
        $.CFPreferencesSetMultiple(changes, removed, target,
            $.kCFPreferencesCurrentUser, $.kCFPreferencesAnyHost)
        if (!$.CFPreferencesSynchronize(target,
            $.kCFPreferencesCurrentUser, $.kCFPreferencesAnyHost)) throw Error('Could not write ' + domain)
    }
}
