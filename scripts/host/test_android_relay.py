"""No USB hardware required."""
import hashlib
import subprocess
from unittest.mock import patch
from android_relay import request_bootloader

digest = hashlib.sha256(b'tablet').hexdigest()
for case in ('ok', 'probe', 'wrong-id', 'changed', 'wrong-slot', 'wrong-board', 'not-usb',
             'multiple', 'hot', 'no-live', 'missing-gpu', 'throttled', 'battery'):
    commands = []
    def respond(args, **kwargs):
        cmd = args[1:]
        if cmd == ['devices', '-l']:
            data = 'tablet device transport_id:2'
            if case == 'wrong-id':
                data = 'other device transport_id:2'
            if case == 'multiple':
                data += '\nother device transport_id:3'
        elif cmd == ['-d', 'get-serialno']:
            data = 'other' if case == 'not-usb' else 'tablet'
        else:
            assert cmd[:2] == ['-t', '2']
            method = cmd[2:]
            if method[:2] == ['shell', 'getprop']:
                data = {'sys.boot_completed': '1', 'ro.product.model': 'OPD2513',
                        'ro.product.device': 'OP6547L1', 'ro.board.platform': 'other' if case == 'wrong-board' else 'canoe',
                        'ro.boot.slot_suffix': '_a' if case == 'wrong-slot' else '_b'}[method[2]]
            elif method == ['shell', 'dumpsys', 'thermalservice']:
                status = 2 if case == 'throttled' else 0
                data = f'Thermal Status: {status}\nCached temperatures:\nTemperature{{mValue=99.6, mType=0, mName=CPU0, mStatus=0}}\n'
                if case != 'no-live':
                    data += 'Current temperatures from HAL:\n'
                for name in [f'CPU{i}' for i in range(8)] + [f'GPU{i}' for i in range(11)] + ['battery']:
                    if case == 'missing-gpu' and name == 'GPU1':
                        continue
                    value = 80 if case == 'hot' and name == 'CPU0' else 28
                    if case == 'battery' and name == 'battery':
                        value = 39
                    data += f'Temperature{{mValue={value}, mType=0, mName={name}, mStatus=0}}\n'
            elif method == ['get-serialno']:
                data = 'other' if case == 'changed' else 'tablet'
            else:
                assert method == ['reboot', 'bootloader']
                commands.append(method)
                data = ''
        return subprocess.CompletedProcess(args, 0, data.encode())
    with patch('subprocess.run', side_effect=respond):
        try:
            request_bootloader('adb', digest, timeout=3, check=case == 'probe')
        except RuntimeError:
            assert case not in ('ok', 'probe'), case
        else:
            assert case in ('ok', 'probe'), case
    assert len(commands) == int(case == 'ok'), case
print('13 Android handoff checks passed')
