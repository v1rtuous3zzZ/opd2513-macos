"""Replay temperature reports offline, with monotonic time independent of host speed."""
from pathlib import Path
import os
import subprocess
import json

src = (Path(__file__).parent / 'read-temperatures.sh').read_text().split("<<'PERL'\n")[1].split('\nPERL')[0]
src = src.replace('my $duration = shift', '''use JSON::PP;
my @trace = @{decode_json($ENV{"TRACE"})};
my $step = [0];
my $duration = shift''')
src = src.replace('clock_gettime(CLOCK_MONOTONIC)', '$step->[0]')
src = src.replace('qx{/usr/sbin/ioreg -r -c AppleSmartBattery -w0}', 'do {$step=shift @trace; $step->[1]}')
src = src.replace('qx{/usr/bin/pmset -g therm}', '$step->[2]').replace('sleep 0.5;', 'last unless @trace;')
assert 'qx{' not in src

def row(t=0,m=440,p=450,g=400,b=3000,alert=0,speed=100,mock=False):
    data={'CpuMTempDeciC':m,'CpuPTempDeciC':p,'GpuTempDeciC':g,'Temperature':b,
          'Voltage':4350 if mock else 3811,'CurrentCapacity':100 if mock else 39,'InstantAmperage':0 if mock else 40}
    report=''.join(f'  |   "{k}" = {v}\n' for k,v in data.items() if v is not None)
    return [t,report,f'Thermal Warning Level = {alert}\n CPU_Scheduler_Limit = 100\n CPU_Speed_Limit = {speed}\n']

def check(trace,code,msg):
    r=subprocess.run(['perl','-','60'],input=src,text=True,capture_output=True,env=dict(os.environ,TRACE=json.dumps(trace)),timeout=4)
    # Perl die can return the OS errno. Diagnostics must fail closed.
    valid = (r.returncode != 0 and msg in r.stderr) if code is None else (r.returncode==code and msg in r.stdout)
    assert valid, (r.returncode,r.stdout,r.stderr)
    if code==2:
        assert len(r.stdout.splitlines())==len(trace)

check([row(p=699)],0,'OBSERVE')
check([row(p=700)],0,'WARN')
check([row(m=799)],0,'WARN')
check([row(m=800)],2,'STOP peak')
check([row(p=800)],2,'STOP peak')
check([row(g=800)],2,'STOP peak')
check([row(b=3899)],0,'OBSERVE')
check([row(b=3900)],2,'STOP battery')
check([row(t,g=750) for t in [0,1,2,3,4,4.99]],0,'WARN')
check([row(t,g=750) for t in range(6)],2,'STOP sustained')
check([row(t,p=749 if t==3 else 751) for t in range(7)],0,'WARN')
check([row(0),row(2.5)],None,'interrupted')
check([row(mock=True)],None,'battery temperature unavailable')
check([row(alert=1)],2,'STOP system')
check([row(speed=88)],2,'STOP system')
for invalid in (None,0,18446744073709550616):
    check([row(g=invalid)],None,'GPU data absent')
    check([row(m=invalid)],None,'CPU temperature unavailable')
    check([row(b=invalid)],None,'battery temperature unavailable')
print('24 temperature traces passed')
