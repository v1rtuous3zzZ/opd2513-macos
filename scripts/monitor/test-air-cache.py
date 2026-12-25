#!/usr/bin/env python3
from pathlib import Path
import subprocess

script = Path(__file__).with_name('air-cache.sh')


def summarize(data):
    return subprocess.run(['bash', script, '--stdin'], input=data, text=True,
                          capture_output=True, check=True).stdout


prefix = '2026-12-25 12:00:03.150 Df '
lines = [
    'System Settings[420:123a] [org.unixnu.nativemetal:driver] nmv2-air-dir v42 write=1 metal=1 shared=1',
    'System Settings[420:123b] nmv2-air-cache q=1 writable=0 sys=0 pack=0 seed=0 cold=1 rev=abc',
    'System Settings[420:ab] nmv2-air-cache q=32 writable=8 sys=4 pack=3 seed=1 cold=16 rev=abc',
    'System Settings[420:12] nmv2-air-cache q=1 writable=0 sys=0 pack=0 seed=0 cold=1 rev=abc',
    'System Settings[421:ac] nmv2-air-cache q=1 writable=0 sys=0 pack=0 seed=0 cold=1 diskoff=1 rev=abc',
    'WindowServer[42:cc] nmv2-air-cache q=32 writable=32 sys=1 pack=0 seed=0 cold=0 rev=def',
    'Foo[9] nmv2-air-cache q=bad',
]
s = summarize(''.join(prefix + line + '\n' for line in lines))
assert len(s.splitlines()) == 3 and s.count('Settings[420]') == 1
assert 'hit=50.0% rev=abc write=1 metal=1 shared=1' in s
assert 'diskoff=1 hit=0.0% rev=abc availability=unknown' in s
assert 'hit=n/a rev=def' in s
assert summarize('') == 'No matching AIR checkpoints\n'
print('PASS: snapshots, duplicate counters, separate PIDs, disabled cache, inconsistent totals, empty input')
