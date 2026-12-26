"""Offline compact-log replay. No macOS session or browser required."""
from pathlib import Path
import subprocess
tool=Path(__file__).with_name('safari53.sh')
def replay(data,mode='--stdin'):
    return subprocess.run(['bash',tool,mode],input=data,text=True,capture_output=True)
begin='(libsystem_secinit.dylib) AppSandbox'
finish='[com.apple.Safari:LaunchQuit] applicationDidFinishLaunching'
data=f"""2026-12-26 04:25:59.923 A  Safari[576:f16] {begin}
2026-12-26 04:26:01.223 Df Safari[576:f16] https://example.invalid/private
2026-12-26 04:26:03.388 Df Safari[576:f16] WebProcessProxy::didFinishLaunching:
2026-12-26 04:26:03.408 Df Safari[576:f16] WebProcessProxy::didFinishLaunching:
2026-12-26 04:26:03.575 Df Safari[576:f16] [com.apple.Safari:StatePersistence] Not restoring last session
2026-12-26 04:26:03.609 Df Safari[576:f16] [com.apple.Safari:StatePersistence] makeWindowControllers
2026-12-26 04:26:04.100 Df Safari[77:f16] {finish}
2026-12-26 04:26:05.565 Df Safari[576:f16] {finish}
2026-12-26 04:26:05.585 Df Safari[576:f16] {finish}
2026-12-26 23:59:59.811 A Safari[77:0] {begin}
2026-12-27 00:00:00.011 Df Safari[77:0] {finish}
"""
r=replay(data)
assert not r.returncode,r.stderr
assert r.stdout.splitlines()==[
 '04:25:59.923 pid=576 web_ms=3465 controllers_ms=3686 launch_ms=5642 restored=no',
 '23:59:59.811 pid=77 web_ms=- controllers_ms=- launch_ms=200 restored=unknown',
 'complete=2'],r.stdout
assert replay(data.replace('Safari[','Other[')).stdout=='complete=0\n'
assert replay(data.replace('04:26:05','04:30:05')).stdout.endswith('complete=1\n')
assert replay('', 'invalid').returncode != 0
print('Safari launch replay: complete, incomplete, interleaved, duplicate, midnight, stale, privacy, invalid range passed')
