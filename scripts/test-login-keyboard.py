"""Check the login-only launchd job and the keyboard decision without changing a session."""
from pathlib import Path
import plistlib
import runpy
import subprocess
import sys

root = Path(__file__).resolve().parent
stage = runpy.run_path(str(root / 'stage-desktop.py'))
name, raw = stage['login_keyboard']()
for profile in ('developer', 'full'):
    assert stage['entries'](profile)[name] == raw
job = plistlib.loads(raw)
assert name == f"Library/LaunchAgents/{job['Label']}.plist"
assert job['LimitLoadToSessionType'] == 'LoginWindow'
assert job['RunAtLoad'] is True and 'KeepAlive' not in job
args = job['ProgramArguments']
assert args[:4] == ['/usr/bin/osascript', '-l', 'JavaScript', '-e'] and len(args)==5
mock = """
const assert = require('node:assert/strict')
const ObjC = {import() {}, bindFunction() {}}
let enabled=false, switching=false
const calls = []
const $ = {
    dlopen() {},
    UASwitchControlIsEnabled: () => switching,
    UAVirtualKeyboardIsEnabled: () => enabled,
    UAVirtualKeyboardSetEnabled: (...values) => { calls.push(values); enabled = true }
}
""" + args[4] + """
run(['probe'])
switching=true
run([])
assert.equal(calls.length, 0)
switching=false
run([])
run([])
assert.deepEqual(calls, [[true, false, true, true]])
"""
subprocess.run(['node','-e',mock],check=True)
if sys.platform == 'darwin':
    # Resolve framework symbols without requesting any UI change.
    subprocess.run([*args, 'probe'],check=True,timeout=10)
print('LoginWindow job, probe, switch control and one-shot keyboard checks passed')
