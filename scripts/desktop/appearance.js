// Migrate the old lean desktop once. Leave Dock pins, icon sizes and login preferences alone.
ObjC.import('Foundation')

function run(argv) {
    const [folder] = argv
    const old = $.NSDictionary.dictionaryWithContentsOfFile(folder + '/desktop.plist')
    const ud = $.NSUserDefaults.standardUserDefaults
    if (!old.isNil()) {
        // Release only keys that still have the values written by the old profile.
        const owned = {
            'com.apple.universalaccess': {reduceMotion: true},
            'com.apple.Accessibility': {ReduceMotionEnabled: true},
            'NSGlobalDomain': {NSAutomaticWindowAnimationsEnabled: false, NSScrollAnimationEnabled: false},
            'com.apple.dock': {launchanim: false, mineffect: 'scale', 'show-recents': false},
            'com.apple.finder': {DisableAllAnimations: true},
            'com.apple.assistant.support': {'Assistant Enabled': false},
            'com.apple.Siri': {StatusMenuVisible: false},
            'com.apple.WindowManager': {StandardHideWidgets: true, StageManagerHideWidgets: true}
        }
        for (const domain of Object.keys(owned)) {
            const before = old.objectForKey(domain)
            const now = ud.persistentDomainForName(domain)
            if (before.isNil() || now.isNil()) continue
            const set = $.NSMutableDictionary.alloc.init
            const remove = $.NSMutableArray.alloc.init
            for (const key of Object.keys(owned[domain])) {
                const current = now.objectForKey(key)
                if (current.isNil() || !current.isEqual($(owned[domain][key]))) continue
                const saved = before.objectForKey(key)
                if (saved.isNil()) remove.addObject(key)
                else set.setObjectForKey(saved, key)
            }
            if (+set.count === 0 && +remove.count === 0) continue
            const target = domain === 'NSGlobalDomain' ? $.kCFPreferencesAnyApplication : $(domain)
            $.CFPreferencesSetMultiple(set, remove, target, $.kCFPreferencesCurrentUser, $.kCFPreferencesAnyHost)
            if (!$.CFPreferencesSynchronize(target, $.kCFPreferencesCurrentUser, $.kCFPreferencesAnyHost))
                throw Error('Preference synchronization failed for ' + domain)
        }
    }
}
