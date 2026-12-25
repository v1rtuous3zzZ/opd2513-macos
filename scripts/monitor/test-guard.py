"""Guard integration tests use a sleeping child and synthetic data, never a tablet."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import time

with tempfile.TemporaryDirectory() as tmp:
    here = Path(tmp)
    shutil.copyfile(Path(__file__).with_name('guard-test.sh'), here / 'guard-test.sh')
    sensor = here / 'read-temperatures.sh'
    marker = here / 'created'
    def run(mode, expected):
        marker.unlink(missing_ok=True)
        sensor.write_text('''#!/bin/bash
for ((i=1;i<=50;i++)); do
  mode=OBSERVE
  if [[ "$CASE" = warm ]]; then mode=WARN; fi
  if ((i >= 5)); then
    case "$CASE" in
      lost) exit 1;;
      hot) echo '2.0s STOP peak'; exit 2;;
      malformed) echo 'garbage'; exit 2;;
      frozen) sleep 3; exit 2;;
    esac
  fi
  echo "0.00s M 45 P 44 GPU 40 batt 31 C TSENS=$i BATTMGR=$i $mode"
  sleep 0.1
done
''')
        test = 'echo $$ > created; exec /bin/sleep 20'
        if mode == 'ok':
            test = 'echo $$ > created; exit 0'
        cmd = ['bash', 'guard-test.sh','1' if mode == 'timeout' else '4','/bin/sh','-c',test]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              cwd=here, env=dict(os.environ,CASE=mode)) as p:
            p.stdin.write(b'\n')
            p.stdin.flush()
            if mode == 'disconnect':
                for _ in range(100):
                    if marker.exists() and marker.read_text().strip().isdigit():
                        break
                    time.sleep(.01)
                p.stdin.close()
            if mode not in ('no-heartbeat', 'disconnect'):
                deadline = time.monotonic() + 6
                while p.poll() is None and time.monotonic() < deadline:
                    try:
                        p.wait(timeout=.3)
                    except subprocess.TimeoutExpired:
                        try:
                            p.stdin.write(b'\n')
                            p.stdin.flush()
                        except BrokenPipeError:
                            break
            p.wait(timeout=5)
            output = p.stdout.read().decode()
            assert (p.returncode == 0) == (mode == 'ok'), (mode,p.returncode,output)
            assert expected in output or (mode == 'timeout' and 'STOP timeout' in output), (mode,output)
            if mode == 'warm':
                assert not marker.exists()
            else:
                pid = int(marker.read_text())
                try:
                    os.kill(pid,0)
                except ProcessLookupError:
                    pass
                else:
                    raise AssertionError(f'{mode}: test {pid} survived')
    for pair in [('warm','warm before test'),('ok','OBSERVE'),('hot','STOP peak'),('lost','observer lost'),
                 ('malformed','invalid observer'),('disconnect','disconnected'),('frozen','stalled'),
                 ('timeout','STOP ALRM'),('no-heartbeat','missing heartbeat')]:
        run(*pair)
print('9 test guard scenarios passed')
