"""Replay actual V38 little-endian IORegistry samples and Darwin clock readings."""
from pathlib import Path
import os
import struct
import subprocess
import json

src = (Path(__file__).parent / 'read-temperatures.sh').read_text().split("<<'PERL'\n")[1].split('\nPERL')[0]
src = src.replace('my $duration = shift', '''use JSON::PP;
my @trace = @{decode_json($ENV{"TRACE"})};
my $step = [0];
my $duration = shift''')
src = src.replace('clock_gettime(CLOCK_MONOTONIC)', '$step->[0]')
src = src.replace('clock_gettime(8)', '($step->[0]+100)')
src = src.replace('qx{/usr/sbin/ioreg -r -c AppleSmartBattery -w0}', 'do {$step=shift @trace; $step->[1]}')
src = src.replace('qx{/usr/bin/pmset -g therm}', '$step->[2]').replace('sleep 0.5;', 'last unless @trace;')
assert 'qx{' not in src


def row(t=0,m=440,p=450,g=400,b=3000,alert=0,speed=100,sched=100,
        vm=4095,vp=15,vg=2047,vb=1,age=0,b_age=0):
    now = round((t+100)*1000)
    data = struct.pack('<QQ4i4I',now-age,now-b_age,m,p,g,b,vm,vp,vg,vb)
    report = f'  |   "OPDThermalSample" = <{data.hex()}>\n'
    return [t,report,f'Thermal Warning Level = {alert}\n CPU_Scheduler_Limit = {sched}\n CPU_Speed_Limit = {speed}\n']


passed = 0


def check(trace, code, msg):
    global passed
    r=subprocess.run(['perl','-','60'],input=src,text=True,capture_output=True,env=dict(os.environ,TRACE=json.dumps(trace)),timeout=4)
    valid = (r.returncode != 0 and msg in r.stderr) if code is None else (r.returncode==code and msg in r.stdout)
    assert valid, (r.returncode,r.stdout,r.stderr)
    if code==2:
        assert len(r.stdout.splitlines())==len(trace)
    passed += 1


for sensor in ('m','p','g'):
    for temp,code,state in ((749,0,'OBSERVE'), (750,0,'WARN'), (879,0,'WARN'), (880,2,'STOP peak')):
        check([row(**{sensor:temp})],code,state)
check([row(b=3999)],0,'OBSERVE')
check([row(b=4000)],2,'STOP battery')
check([row(t,g=820) for t in [0,1,2,3,4,4.999]],0,'WARN')
check([row(t,g=820) for t in range(6)],2,'STOP sustained')
for hold in (800,810,819):
    check([row(t,p=hold) for t in range(7)],0,'WARN')
    check([row(m=820)] + [row(t,p=hold) for t in range(1,6)],2,'STOP sustained')
# A dip below 80 clears the timer. The hold band cannot restart it.
check([row(t,p=temp) for t,temp in enumerate((820,819,799,800,819,820,810,810,810,810,810))],
      2,'STOP sustained')
check([row(0),row(2.5)],None,'interrupted')
check([row(vb=0)],None,'battery temperature unavailable')
check([row(alert=1)],2,'STOP system')
check([row(speed=88)],2,'STOP system')
check([row(sched=99)],2,'STOP system')
for bad in (0,-1000,1501):
    for name in ('m','p','g'):
        check([row(**{name:bad})],None,'die temperature unavailable')
for bad in (0,-1000,9001):
    check([row(b=bad)],None,'battery temperature unavailable')
for key in ('vm','vp','vg'):
    check([row(**{key:1})],None,'invalid TSENS masks')
check([row(age=1001,b_age=1100)],None,'stale TSENS')
check([row(age=-10)],None,'stale TSENS')
check([row(b_age=2001)],None,'stale battery')
check([row(b_age=-1)],None,'stale battery')
check([row(),row(.5,age=600,b_age=700)],None,'stale TSENS')
check([row(),row(.5,b_age=600)],None,'stale battery')
check([row(),row(.5,age=500,b_age=500)],0,'OBSERVE')
for reason in ('GPU_Speed_Limit = 95', 'Performance Warning Level = 1'):
    system = row()
    system[2] += reason
    check([system], 2, 'STOP system')
old = row()
old[1] = '"GpuTempDeciC" = 471'
check([old],None,'expected one V38')
dup = row()
dup[1] *= 2
check([dup],None,'expected one V38')
print(f'{passed} temperature traces passed')
