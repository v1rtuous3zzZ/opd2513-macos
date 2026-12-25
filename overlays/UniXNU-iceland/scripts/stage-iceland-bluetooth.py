"""Build only the signed macOS Bluetooth services paired with iceland's QcaBluetooth TTY."""
import argparse
import json
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('target', choices=['macos27'])
    parser.add_argument('--os-root', type=Path, required=True)
    parser.add_argument('--component', type=Path)
    args = parser.parse_args()
    # This submodule also supplies qbt_tty.c. The board provides its own
    # WCN786x firmware locally; don't stage sheng's WCN7850 firmware.
    component = Path(__file__).resolve().parents[2] / 'UniXNU-sheng/drivers/QcaBluetooth'
    if args.component and args.component.resolve() != component.resolve():
        parser.error('Use the same QcaBluetooth checkout as the OPD2513 kernel')
    out = args.output.resolve()
    runtime = out / 'userland'
    subprocess.run([sys.executable, component / 'tools/build-userland.py', runtime,
                    '--bluetoothd', args.os_root / 'usr/sbin/bluetoothd', '--os', args.target],
                   check=True)
    report = json.loads((runtime / 'report.json').read_text())
    expected = {'bin/BlueTool', 'bin/bluetoothd', 'lib/QcaBTType0.dylib'}
    if (not report.get('built') or not report.get('native_entitlements_preserved')
            or report['target'] != 'arm64e-apple-macos27.0'
            or report['launchd_job_overrides'] or set(report['files']) != expected):
        raise ValueError('Unexpected macOS Bluetooth runtime')
    items = [item for folder in ('bin', 'lib') for item in (runtime / folder).iterdir()]
    if ({item.relative_to(runtime).as_posix() for item in items} != expected
            or any(item.is_symlink() or not item.is_file() for item in items)):
        raise ValueError('Unexpected Bluetooth runtime entry')
    report['directories'] = {'sbin': 'userland/bin', 'lib': 'userland/lib'}
    (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
