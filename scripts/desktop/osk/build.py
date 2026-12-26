#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-2-Clause-Patent
"""Build, sign and stage the on-screen keyboard and the LaunchAgent that decides between it and the system's."""
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys



# The system takes only an identifier with .inputmethod. in it for an input method's.
IDENTIFIER = 'org.erhai.inputmethod.touchkeyboard'
NAME = 'ErhaiTouchKeyboard'
APP = f'Library/Input Methods/{NAME}.app'
TITLE = {'en': 'On-Screen Keyboard', 'zh-Hans': '屏幕键盘'}


def build(work):
    source = Path(__file__).resolve().parent
    root = work / 'install'
    work.mkdir(parents=True, exist_ok=True)
    sdk = subprocess.check_output(['xcrun','--sdk','macosx','--show-sdk-path'], text=True).strip()
    cc, ld = 'clang', 'ld'

    def link(program, target, *frameworks):
        obj = work / f'{program}.o'
        target.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([cc, '-target', 'arm64e-apple-macos14.0', '-isysroot', sdk, '-Wall', '-Wextra', '-O2',
                        '-fobjc-arc', '-fblocks',
                        f'-DTOUCH_KEYBOARD_ID="{IDENTIFIER}"', f'-DTOUCH_KEYBOARD_PRODUCT="{NAME}"', f'-DTOUCH_KEYBOARD_APP="/{APP}"',
                        '-c', source / f'{program}.m', '-o', obj], check=True)
        subprocess.run([ld, '-arch', 'arm64e', '-platform_version', 'macos', '14.0', '26.1', '-syslibroot', sdk, '-o', target, obj,
                        *(v for f in ('Carbon', 'CoreFoundation', 'CoreGraphics', 'Foundation', 'IOKit', *frameworks)
                          for v in ('-framework', f)), '-lobjc', '-lSystem'], check=True)
        target.chmod(0o755)

    def sign(target, entitlement, *options):
        rights = work / f'{target.name}.entitlements.plist'
        rights.write_bytes(plistlib.dumps({entitlement: True}))
        subprocess.run(['codesign', '-f', '-s', '-', *options, '--entitlements', rights, target], check=True)
        subprocess.run(['codesign', '--verify', '--strict', target], check=True)

    agent = root / 'usr/local/libexec/erhai-osk'
    link('erhai-osk', agent, 'AppKit')
    sign(agent, 'com.apple.private.accessibility.visuals', '--identifier', 'org.erhai.osk')
    launch = root / 'Library/LaunchAgents/org.erhai.osk.plist'
    launch.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source / launch.name, launch)
    launch.chmod(0o644)

    app = root / APP
    if app.exists(): raise FileExistsError(app)
    link('TouchKeyboard', app / 'Contents/MacOS' / NAME, 'AppKit', 'InputMethodKit', 'QuartzCore')
    info = dict(CFBundleDevelopmentRegion='en', CFBundleDisplayName=TITLE['en'], CFBundleExecutable=NAME, CFBundleIdentifier=IDENTIFIER,
                CFBundleName=TITLE['en'], CFBundlePackageType='APPL', LSMinimumSystemVersion='14.0', LSUIElement=True,
                InputMethodType='palette', ComponentInvisibleInSystemUI=True, InputMethodConnectionName=f'{IDENTIFIER}_Connection',
                InputMethodServerControllerClass='TouchKeyboardController', tsInputMethodCharacterRepertoireKey=['Latn'])
    info.update(CFBundleVersion='52', CFBundleShortVersionString='1.0')
    (app / 'Contents/Info.plist').write_bytes(plistlib.dumps(info))
    for language, title in TITLE.items():
        strings = app / f'Contents/Resources/{language}.lproj/InfoPlist.strings'
        strings.parent.mkdir(parents=True)
        strings.write_bytes(plistlib.dumps({'CFBundleDisplayName': title, 'CFBundleName': title}))
    sign(app, 'com.apple.developer.hid.virtual.device')


if __name__ == '__main__':
    build(Path(sys.argv[1]))
