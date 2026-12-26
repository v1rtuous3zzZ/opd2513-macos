#!/usr/bin/env python3
"""Verify the reader against full, partial, wrapped and malformed IORegistry data."""
from pathlib import Path
import struct
import subprocess

reader = Path(__file__).with_name('link52.sh')
def read(next_row, count, *, version=52, width=24, corrupt=False, good=True):
    buf = struct.pack('<4I', version, next_row, count, width)
    buf += b''.join(struct.pack('<24I', i, 0xffffffff, *range(22)) for i in range(128))
    text = buf.hex() if not corrupt else 'x' + buf.hex()[1:]
    data = '  "noise" = <ff>\n  "OPDWifiHistory" = <' + text + '>\n'
    res = subprocess.run(['bash', reader, '--decode'], input=data, capture_output=True, text=True)
    assert (res.returncode == 0) == good, (res.returncode, res.stderr)
    if not good:
        assert not res.stdout
        return
    header, *lines = res.stdout.splitlines()
    assert len(header.split()) == 24 and len(lines) == count
    for j, row in enumerate(lines):
        assert list(map(int, row.split())) == [(next_row-count+j)%128, 0xffffffff, *range(22)]
for n in (0, 1, 17, 127):
    read(n, n)
    read(n, 128)
read(128,128,good=False)
read(0,129,good=False)
read(0,1,good=False)
read(1,1,width=23,good=False)
read(1,1,version=51,good=False)
read(1,1,corrupt=True,good=False)
print("PASS: V52 history decoding, 32-bit counters, wraparound and malformed snapshots")
