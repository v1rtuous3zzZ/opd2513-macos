# OPD2513 macOS source overlays

This repository contains source changes for the OnePlus Pad 3 Pro (OPD2513, SM8850P) with the UniXNU macOS 27.3 profile. The reference device is a 16 GB / 512 GB tablet running ColorOS 17.0.1.200. It uses a 3392 × 2400 display at 144 Hz. The port is experimental.

## What is included

- Pinned upstream revisions in [pins.json](pins.json) and source deltas for the board, UEFI, power management, drivers and storage.
- A RAM boot configuration with the stock boot partition writer excluded, a 2400 MHz CPU ceiling and dynamic GPU frequency control.
- Separate desktop profiles, a temperature observer, and a USB-only Android reboot helper.

The storage geometry assumes a specific test layout with a dedicated `unixnu` partition. Do not apply those bounds to another device without verifying its partition table. The code here does not partition, flash or unlock a device.

## Reproduce the source build

Start in a clean directory on macOS with Xcode 26, Python 3.13, Git, jq, Homebrew LLVM, lld, unifdef, dtc and mtools. The [workflow](.github/workflows/native.yml) gives the executable steps. It checks the desktop and host logic, restores upstream repositories, compiles the Wi-Fi objects and links native XNU for arm64e.

The public job uses [ci-no-firmware.patch](patches/ci-no-firmware.patch) to reserve zero-filled slots for the reference GPU and touch firmware. It uses `--skip-prelink` and exports only the native executable and its build record for one day. These contain no device firmware, Apple kernelcache extensions, personal accounts or volumes. The executable cannot boot a tablet.

For a local device build, use a fresh workspace, omit the CI-only patch, and provide your own matching GPU files in `ws/inputs/gpu-fw/` and touch firmware in `ws/inputs/touch-fw/`. The default recipes check the GPU files against the version-specific digests. Use the original kernelcache corresponding to the OS profile for the prelink step. Keep firmware, operating system images, keys and device-specific files outside the source tree.

## Monitoring and USB behavior

Use `bash scripts/monitor/read-temperatures.sh` on macOS for a snapshot, or add a duration in seconds. The observer warns at 70 °C and exits on a 75 °C reading sustained for 5 seconds, an 80 °C peak, a 39 °C battery reading or thermal limiting. These are test thresholds. A GPU reading marked with a question mark can come from CPU fallback. The observer cannot verify sensor freshness or supervise other processes.

The [ErhaiStatus](https://github.com/yzddmr6/ErhaiStatus) profile displays CPU and memory in the menu bar. The CPU temperature in its panel is the P cluster. Read both clusters when evaluating heat.

The Android helper requires a separately enrolled USB identity and checks the B slot and live thermal HAL data. It requests the standard Android bootloader target at most once. Some ColorOS versions return to Android even when the reboot reason is recorded correctly. Verify native Fastboot independently before any handoff. Never treat fastbootd as native Fastboot.

See [NOTICE.md](NOTICE.md) for third-party credits and licensing.
