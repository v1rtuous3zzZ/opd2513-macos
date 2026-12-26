"""Fetch a pinned, MIT-licensed OpenOSK tree and apply the tablet integration patch."""
from pathlib import Path
import argparse, hashlib, io, json, plistlib, subprocess, tarfile, urllib.request
REV = '92555b12711bf06d0306504c9c23dd8841405044'
DIGEST = 'fee0713833d187c2b71c940d05f36d20e7d44215ab8cc7a6b37c6d0a5ca96600'
URL = 'https://codeload.github.com/secondtruth/open-osk/tar.gz/' + REV
HERE = Path(__file__).resolve().parent
JOB = 'org.erhai.osk'
EXE = '/Library/OPD2513/OpenOSK.app/Contents/MacOS/OpenOSK'

def launch_job():
    # Replace the V52 job in place so both controllers cannot run together.
    return plistlib.dumps(dict(Label=JOB, ProgramArguments=[EXE], LimitLoadToSessionType=['Aqua'],
                               RunAtLoad=True, KeepAlive={'SuccessfulExit':False}, ThrottleInterval=15))

def prepare(work, archive):
    if hashlib.sha256(archive).hexdigest() != DIGEST:
        raise ValueError('unexpected OpenOSK source digest')
    work.mkdir(parents=True,exist_ok=False)
    with tarfile.open(fileobj=io.BytesIO(archive),mode='r:gz') as tar:
        for entry in tar:
            if entry.isdir(): continue
            parts=entry.name.split('/')
            if not entry.isfile() or parts[0]!='open-osk-'+REV or any(
                    v in ('.','..','') or '\\' in v or ':' in v for v in parts[1:]):
                raise ValueError(entry.name)
            path=work.joinpath(*parts[1:])
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as f: f.write(tar.extractfile(entry).read())
    patch=HERE/'openosk53.patch'
    # Apply outside the source checkout. Verify the expected files changed.
    # Restore unified diff's single space on empty context lines for BSD patch.
    diff=patch.read_text(encoding='utf-8').splitlines()
    data='\n'.join(line or ' ' for line in diff)+'\n'
    subprocess.run(['patch','-p1','-f','-F','0'], input=data.encode(), cwd=work, check=True)
    verify(work)

def verify_interrupted_input(control, view, popup):
    # The keyboard is nonactivating. A new frontmost PID can keep the same
    # layout and focused text role, so neither hide nor rebuild is guaranteed.
    observed=control.split('private func observeEnvironment()',1)[1].split('@objc private func frontmostAppChanged',1)[0]
    assert 'inputTargetPID = workspace.frontmostApplication?.processIdentifier' in observed
    for event in ('willSleepNotification','screensDidSleepNotification','sessionDidResignActiveNotification'):
        assert 'NSWorkspace.'+event in observed
    assert 'workspace.notificationCenter.addObserver(' in observed
    assert '#selector(workspaceSuspended(_:)), name: name' in observed
    suspended=control.split('func workspaceSuspended(',1)[1].split('private func observeEnvironment()',1)[0]
    assert 'cancelPendingInput()' in suspended
    activation=control.split('func frontmostAppChanged(',1)[1].split('if !isSelf',1)[0]
    assert 'if let pid = app?.processIdentifier, pid != inputTargetPID {' in activation
    assert activation.index('inputTargetPID = pid') < activation.index('cancelPendingInput()')
    cancel=control.split('private func cancelPendingInput()',1)[1].split('}',1)[0]
    assert 'keyboardView?.cancelTouches()' in cancel and 'variantPopup.dismiss()' in cancel
    touches=view.split('func cancelTouches()',1)[1].split('private func layoutKeys()',1)[0]
    assert 'keyViews.forEach { $0.cancelPress() }' in touches and 'suggestionBar.cancelDwell()' in touches
    assert 'buttons.forEach { $0.cancelDwell() }' in view and 'dwellTimer?.invalidate()' in view
    assert 'guard sender.superview === self, window?.isVisible == true' in view
    select=popup.split('view.onPress =',1)[1].split('view.frame =',1)[0]
    assert select.index('self.panel === panel, panel.isVisible') < select.index('onSelect(variant)')
    assert 'forEach { $0.cancelPress() }' in popup.split('func dismiss()',1)[1]
    press=view.split('func cancelPress()',1)[1].split('}',1)[0]
    for action in ('stopRepeating()', 'longPressTimer?.invalidate()', 'cancelDwell()', 'longPressTriggered = true'):
        assert action in press
    assert 'if firesOnMouseUp, !longPressTriggered' in view

def verify(work):
    src=work/'Sources'
    assert 'MIT License' in (work/'LICENSE').read_text()
    prefs=(src/'OpenOSKCore/Preferences.swift').read_text()
    assert 'Keys.layoutID: "qwerty-us"' in prefs and 'Keys.autoShowOnTextFocus: true' in prefs
    for key in ['learningEnabled','showCurrentText','terminalCompletionsEnabled','predictionsEnabled']:
        assert 'Keys.'+key+': false' in prefs
    layout_path=src/'OpenOSKCore/Resources/Layouts/qwerty-us.json'
    layout=json.loads(layout_path.read_bytes())
    keys=[k for row in layout['rows'] for k in row]
    assert set('abcdefghijklmnopqrstuvwxyz0123456789') <= {k.get('base') for k in keys}
    assert {'space','delete','return','left','right','up','down'} <= {k.get('special') for k in keys}
    assert [k['macro']['steps'] for k in keys if k.get('label')=='中/英']==[[{'shortcut':'ctrl+space'}]]
    assert 'QWERTY_OK' in (src/'OpenOSK/main.swift').read_text()
    assert 'Contents/Resources/OpenOSK_OpenOSKCore.bundle' in (src/'OpenOSKCore/LayoutStore.swift').read_text()
    assert 'Contents/Resources/OpenOSK_OpenOSK.bundle' in (src/'OpenOSK/L10n.swift').read_text()
    for target in ('LayoutStore','WordPredictor','ShellCompleter'):
        assert 'Bundle.module.url' not in (src/'OpenOSKCore'/(target+'.swift')).read_text()
    assert 'acceptsFirstMouse(for event: NSEvent?) -> Bool { true }' in (src/'OpenOSK/KeyboardView.swift').read_text()
    panel=(src/'OpenOSK/KeyboardPanel.swift').read_text()
    assert '.nonactivatingPanel' in panel and 'canBecomeKey: Bool { false }' in panel
    control=(src/'OpenOSK/KeyboardController.swift').read_text()
    verify_interrupted_input(control, (src/'OpenOSK/KeyboardView.swift').read_text(),
                             (src/'OpenOSK/VariantPopup.swift').read_text())
    assert 'injector.pressKey(resolved.keyCode' in control and 'visibleFrame.contains(restoredFrame)' in control
    assert 'guard preferences.terminalCompletionsEnabled && !loadedShell' in control
    assert 'injector.pressKey(SpecialKey.space.keyCode, flags: .maskControl)' in control
    assert 'self.generation == current' in (src/'OpenOSK/FocusWatcher.swift').read_text()
    start=(src/'OpenOSK/AppDelegate.swift').read_text()
    assert 'promptIfNeeded: true' not in start and 'TISDeselectInputSource(source)' in start
    menu=(src/'OpenOSK/StatusBarController.swift').read_text()
    assert 'promptIfNeeded: true' in menu and 'guard !startingSafari' in menu
    assert 'runningApplications(withBundleIdentifier: id).isEmpty' in menu
    assert 'UserDefaults' not in menu and 'quickSafari()' not in start
    assert 'if !trusted { menu.addItem(fallback) }' in menu
    assert 'keyboard.button?.action = #selector(toggleKeyboard)' in menu
    assert 'statusItem.menu = menu' in menu and 'keyboard.menu =' not in menu
    assert 'helper.arguments = ["--toggle-keyboard"]' in menu
    button=(HERE/'button-agent.cpp').read_text()
    assert '--toggle-keyboard' in button and 'toggleKeyboard() ? 0 : 1' in button
    assert 'toggleKeyboard' not in button.split('void changed(')[1].split('int main(')[0]
    driver=(HERE.parent/'iceland-accessibility.patch').read_text()
    assert 'event==opd::Accessibility ? opd::accessibilityMenu : opd::lockScreen' in driver
    assert 'if(event==opd::Display)' in driver and 'opd::releaseShortcut' in driver
    assert 'org.opd2513.toggle' not in button and 'ErhaiTouchKeyboard.app' not in button
    assert 'switching()' in button and 'geteuid() != 0' in button
    job=plistlib.loads(launch_job())
    assert job['ProgramArguments']==[EXE] and job['LimitLoadToSessionType']==['Aqua']
    print('OpenOSK source, QWERTY layout, permission path and Aqua job checked')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('work',type=Path)
    parser.add_argument('--archive',type=Path)
    parser.add_argument('--job',type=Path)
    args=parser.parse_args()
    if not __debug__: raise SystemExit('checks require assertions')
    if args.archive:
        data=args.archive.read_bytes()
    else:
        with urllib.request.urlopen(URL,timeout=60) as f:
            data=f.read(16*1024*1024)
    prepare(args.work,data)
    if args.job:
        args.job.parent.mkdir(parents=True,exist_ok=True)
        args.job.write_bytes(launch_job())
