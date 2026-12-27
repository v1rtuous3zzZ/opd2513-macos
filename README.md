# OPD2513 macOS source overlays

This repository contains source changes for the OnePlus Pad 3 Pro (OPD2513, SM8850P) with the UniXNU macOS 27.3 profile. The reference device is a 16 GB / 512 GB tablet running ColorOS 17.0.1.200. It uses a 3392 × 2400 display at 144 Hz. The port is experimental.

## What is included

- Pinned upstream revisions in [pins.json](pins.json) and source deltas for the board, UEFI, power management, drivers and storage.
- A RAM boot configuration with the stock boot partition writer excluded, a 2400 MHz CPU ceiling and dynamic GPU frequency control.
- Separate desktop profiles, a temperature observer, a bounded test supervisor and a USB-only Android reboot helper.

The storage geometry assumes a specific test layout with a dedicated `unixnu` partition. Do not apply those bounds to another device without verifying its partition table. The code here does not partition, flash or unlock a device.

## Reproduce the source build

Start in a clean directory on macOS with Xcode 26, Python 3.13, Git, jq, Homebrew LLVM, lld, unifdef, dtc and mtools. The [workflow](.github/workflows/native.yml) gives the executable steps. It checks the desktop and host logic, restores upstream repositories, compiles the Wi-Fi objects and links native XNU for arm64e.

The public job uses [ci-no-firmware.patch](patches/ci-no-firmware.patch) to reserve zero-filled slots for the reference GPU and touch firmware. It uses `--skip-prelink` and exports the native executable, its build record and the ad-hoc signed button agent for one day. These contain no device firmware, Apple kernelcache extensions, personal accounts or volumes. The executable cannot boot a tablet.

For a local device build, use a fresh workspace, omit the CI-only patch, and provide your own matching GPU files in `ws/inputs/gpu-fw/` and touch firmware in `ws/inputs/touch-fw/`. The default recipes check the GPU files against the version-specific digests. Use the original kernelcache corresponding to the OS profile for the prelink step. Keep firmware, operating system images, keys and device-specific files outside the source tree.

## V59 performance candidate

Use the existing CPU policy wait channel as an event counter. Recheck after wait registration so a touch, GPU or read event delivered during the preceding sample is not delayed until the next timeout. Preserve the clock cap, thermal rules, idle periods and low-power mode.

On immutable UFS windows, reuse cached suffixes and let a concurrent reader consume either pinned or spare data while locked. Publish spare data only after a successful read. No extra cache allocation, writable-volume caching or change to physical memory ownership. Host transaction counts do not predict application launch times.

## V58 resume candidate

- Filter the wake key until all buttons have been up for a full debounce interval. Keep short power for display and power then volume up for lock.
- Require a good NT36536 info read with a valid product ID after firmware download. Check for a second suspend at most every 20 ms during the 80/150 ms settling delays. Keep the three-attempt limit.
- Pair each Wi-Fi resume with a sleep notification before clearing scan history and refreshing MSI. Ignore stray or repeated resume messages and preserve user radio state.

Host tests simulate these transitions. This build does not enable cover sensors, change login policy, or select deeper power states. Hardware validation is pending.

## V57 sleep and resume

This candidate uses the [OPD2513 device sources at ed9dc17](https://github.com/UniXNU/UniXNU-iceland/tree/ed9dc17c91cfc994d755c8bc76c2de70aed3c20d) and the V53 RAM layout. The native job builds the keyboard, button agent and kernel from one checkout. The desktop archive retains the filename `desktop53.tar.gz` for local packaging.

- Clear the previous power-key wake source before each sleep attempt. This also covers a cancellation before the low-level prepare callback. Compare the [same board's cover and dock work](https://github.com/takasugl/UniXNU-iceland/blob/ffc177de5a642780b9cb9b5df40059abd7ebd981/package/power/IcelandSleep.cpp#L253-L256). This build keeps the power key as its wake source.
- If the panel goes back to sleep while the touch controller is settling or retrying, stop the recovery sequence. Allow any operation already in progress to finish.
- When the screen is dark and the GPU is quiet, check a stale pending fence against the [nonblocking driver snapshot](https://github.com/UniXNU/Adreno740/blob/fabdf173f4de125f4e5d09c961539658694e95f6/NativeAdrenoPublish.cpp#L1927-L1947). New work, contention and incomplete frames keep the existing busy policy. See the [Adreno 840 retirement issue on Y700](https://github.com/juniorWee/y700-gen5-macos/blob/a64ad128660f3d0d0d5279dab34c01616503348f/docs/baldur-gpu-display.md#L27-L33).
- Preserve an active Wi-Fi scan, join or connection when the system repeats an ON request. Allow real starts and recovery after OFF or reset. Related patterns appear in [Sheng](https://github.com/UniXNU/UniXNU-sheng/blob/82b9ecf61bb4509fd69581cc8e160cc4a2e81272/package/WifiNet.cpp#L719) and [Baldur](https://github.com/juniorWee/y700-gen5-macos/blob/a64ad128660f3d0d0d5279dab34c01616503348f/src/UniXNU-baldur/package/BaldurWifi/BaldurWifiNet.cpp#L807-L821).
- Cancel held keys, repeat timers and alternate-key popups when the foreground process changes, the screen sleeps or the active session switches. The existing Aqua session and Accessibility permission requirements still apply.

The host tests replay driver state transitions. Device checks still need two consecutive sleep and wake cycles, the first touch after wake, Wi-Fi reconnection, interrupted typing and unplugged standby measurements. No flash or slot switch is part of this release.

## V52 verification

Start with the same RAM-only boot and thermal limits as V51. The macOS build exports `desktop52.tar.gz` alongside the firmware-free native kernel. On-device results are pending.

- On WCN7860, apply a station's 2.4 or 5 GHz limit to its current virtual interface. Honor both channel ceilings. A failed request falls back to radio-wide limits. Reconcile the fallback with any other active interfaces on a later success. The reference is [Baldur's station power patch](https://github.com/juniorWee/y700-gen5-macos/blob/074ea448abd018ac999568c4c433a34c246ae306/src/UniXNU-baldur/package/BaldurWifi/ath12k/0012-ath12k-station-txpower-per-vdev.patch). The existing 6 GHz path and SBS configuration are unchanged.
- Flush standalone receives at the end of the call. Preserve list batching, the interface-specific DLIL counters and the user's radio setting. No reset timer runs on idle links.
- Run `bash /Library/OPD2513/link52.sh` after reconnecting. The existing traffic worker publishes the latest 128 snapshots in RAM, about 10 minutes without transitions. Reboot discards them. The history contains counters and frequency only. `free_before` is the free space at the last RXDMA refill attempt. `posted` is that batch's posted count and `short_total` accumulates missing descriptors. MSI includes empty interrupts. Counters are sampled independently and may wrap. A gap requires two successive samples with new submissions but no DLIL advance in one association. Resumed delivery has no assumed cause.
- Compare screen-on idle, locked but awake, display sleep and system sleep separately. Look for association changes, first inbound frames, ARP, refill progress and DLIL progress. The history does not by itself prove that a silent link is broken.
- The immutable UFS window avoids speculative reads already covered by its peer. Demand reads, DMA geometry and writes are unchanged. The desktop keyboard checks whether a physical HID input exposes alphabetic keys, following [the Erhai pen report](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/5a77dded7b4e46f513cb38a2421d0766660eded7).

## V45 integration

The existing Wi-Fi station worker reports the authorized link's signal quality to XNU, including disconnect and late interface attachment. This follows [Erhai's Wi-Fi policy](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/c5dee36fa8637bc6b558168fc0609f5ae8750547/drivers/soc/wifi/Sm8750Wifi/WifiApple80211.h#L130-L142). This change addresses network availability for push services. Apple Account provisioning remains unverified.

The backlight's screen-off state selects the existing low-power limits for both CPU clusters and the GPU. With `platform-sleep=1` the existing OPD2513 suspend path waits for the power-key interrupt and both power management callbacks before registering its wake source. The desktop agent keeps handling ordered chords. The first release after a power-key wake is consumed. Hardware suspend/resume still requires validation. As in [Erhai's battery mapping](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/c5dee36fa8637bc6b558168fc0609f5ae8750547/drivers/soc/power/PowerSourceMap.h), positive battery current is required before reporting charging. Source negotiation and charge limits are unchanged.

For cold application launches, retain two interleaved immutable read streams in the existing buffers. A concurrent read invalidates the secondary extent before overwriting it. The host replay covers 18 alternating 4 KiB faults, error handling, bounds and a nested request. Measure first visible windows separately on the tablet. [Erhai PR 552](https://github.com/yzddmr6/onepluspad-2pro-macos/pull/552) changes a separate Turnip dylib that this bundle does not load.

## Desktop policy and application launch (V44)

V44 takes the [OnePlus Pad 2 Pro v0.15.0](https://github.com/yzddmr6/onepluspad-2pro-macos/tree/c5dee36fa8637bc6b558168fc0609f5ae8750547) as its main reference. The [release's job list](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/c5dee36fa8637bc6b558168fc0609f5ae8750547/image/disabled-jobs) documents hardware-specific failures. Only the model catalog policy applies here, plus the [development branch's update notification preference](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/f99b98645db8e18ee6d8fb98bd5b01a1d869f067/image/disabled-jobs). Keep the board's security services, watchdog, entropy seeding and activation settings unchanged.

The developer profile releases previously recorded user overrides, restores animation preferences only when still set to the old profile's values, and leaves wallpaper, Dock pins, icon sizes, magnification and sign-in preferences under user control. The two user jobs are listed in [agents.txt](scripts/desktop/agents.txt). The optional administrator script [tablet-defaults.sh](scripts/desktop/tablet-defaults.sh) accepts `status`, `apply` and `restore`. It manages model downloads and automatic OS installation separately from the user agent. It keeps security data and critical updates enabled. No background process is killed.

The board build follows the [Erhai kernel configuration work](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/c5dee36fa8637bc6b558168fc0609f5ae8750547/kernel/patches/xnu-12377.121.6/local/config-strip-DEVELOPMENT-sanitizer-and-debug-tracking-overhe.patch) for a subset of development statistics. It keeps assertions, I/O tracking and UBSan. Small adjacent reads can reuse up to eight sectors from the existing read-only staging slot. No writable window uses speculative reads. Contact replacements skip the movement rate limit. Battery telemetry is published after processing the reply, retaining the original validity and age checks. Verify application launch on the device separately from the host tests.

## Integrated board changes (V43)

Apply the [board delta](scripts/iceland-v43.patch) on top of V42. The kernel job builds these changes together. Keep the same V42 A840 plug-in, CPU ceiling, thermal monitoring, 144 Hz display configuration and boot layout.

* Immutable UFS windows can return data to IOKit while the next read uses the existing controller slot. The driver reserves a separate buffer only on read-only windows. Controller operations, writes, flushes and the writable volume retain their serialization. This is software overlap, with no expansion of the DMA window.
* The display driver now searches all eligible mappings for an empty slot or the least recently used surface. It keeps shown, pending, staged and screenshot-pinned slots untouched. Boot flags are read once, and disabled trace recording incurs no extra fence query. Existing GPU completion checks remain active.
* A short read after touch can request a modest M-cluster floor under the current limits. Boot no longer forces both clusters to the boot ceiling for 25 seconds. Low Power Mode also caps the boot interval. GPU compositing keeps its floor for 96 ms after a burst, with independent input, pending-work and thermal rules.

The design draws on [Erhai I/O wait handling](https://github.com/yzddmr6/onepluspad-2pro-macos/commit/475653fff3f05d32dcf4785e2523919161131dea), [Baldur read concurrency](https://github.com/juniorWee/y700-gen5-macos/blob/13738e0afb5dd783fb7d0486d09628dc616ad9c5/docs/baldur-storage.md), [Baldur load policy](https://github.com/juniorWee/y700-gen5-macos/blob/13738e0afb5dd783fb7d0486d09628dc616ad9c5/src/UniXNU-baldur/package/BaldurPower/LoadPolicy.h) and [iceland display timing](https://github.com/mzakamin-hub/UniXNU-iceland/blob/334d32b4c5a6309c7aceeff61e0f8679e1160a24/drivers/xnu/iokit/Native/GopFramebuffer/NativeLegacyDisplay.cpp).

Run `python3 -B scripts/test-integrated.py /path/to/patched/UniXNU-iceland` with a C++17 compiler. It exercises actual driver sections with a simulated disk and calls the read path concurrently. Recheck sensors and the application workload on hardware before drawing performance conclusions.

## A840 shader cache (V42)

The [Metal job](.github/workflows/metal.yml) builds the OPD2513 arm64e plug-in separately from XNU. It restores the same iceland series, Mesa and NativeMetal compiler as V41. The local [patch](patches/a840-cache.patch) changes cache folder selection and reports folder availability. The compiler tag stays `6a01fead9ae1` because the shader contents and cache format are unchanged.

On macOS 27, asking about a file that does not exist yet can reject a usable app cache. Check the closest existing directory by its canonical path and let the exclusive file probe verify Metal-specific filenames. Existing intermediate directories need no mkdir. File creation still goes through macOS sandbox enforcement. Keep WindowServer's shared directory read-only for clients.

For a host replay run `python3 scripts/test-a840-cache.py work/nm/nm` against the patched sources and `python3 scripts/monitor/test-air-cache.py`. The first test uses real files with a simulated sandbox response. On the tablet, `bash scripts/monitor/air-cache.sh --recent` reads two minutes of existing Metal logs. No applications are launched. The first shader query reports V42 cache availability without file paths. Counters are cumulative per process at query 1 and multiples of 32. A missing checkpoint does not measure a miss. Compare matching processes and query counts before and after a relaunch. The host checks do not establish a speedup on hardware.

## Login without a physical keyboard

Both desktop packages include `/Library/LaunchAgents/org.unixnu.opd2513.login-keyboard.plist`. It runs once in the LoginWindow session, leaves Switch Control alone and requests the system Accessibility Keyboard if it is off. It uses the [Erhai keyboard agent's](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/c5dee36fa8637bc6b558168fc0609f5ae8750547/userland/osk/erhai-osk.m) UniversalAccessCore API. This private interface depends on the OS build. No keyboard input or login credentials are handled by the agent.

The file stays on Data across RAM boots. To remove it, omit it from subsequent payloads and remove that one plist as an administrator before the next login window. Existing Aqua desktop preferences are independent.

## Tablet buttons

Use the matching native driver and button agent together. Stage the signed arm64 helper with `python3 scripts/stage-desktop.py developer OUTPUT --button-agent PATH` and include the generated Library files in the local payload. The build steps are in the workflow. The session agent runs in LoginWindow and Aqua and listens to the built-in driver's property notifications. It exits on older kernels without the button property. It does not watch keyboard or touch input.

With `iceland-a11y=1` and `buttons-sleep` left off, hold Volume Down, then press Volume Up to show the Accessibility Keyboard directly. Release both before the next request. A reversed or simultaneous press does not open it. Hold Power, then press Volume Up to request Control-Command-Q. A short solo power press requests display sleep or wake. The power gesture controls the display while macOS governs idle sleep. Volume taps take effect on release and a hold starts ordinary volume repeat after 250 ms. A slow chord can therefore change volume before the second button arrives.

The event-driven model and debounce timings follow [ErhaiButtons](https://github.com/yzddmr6/onepluspad-2pro-macos/tree/c5dee36fa8637bc6b558168fc0609f5ae8750547/drivers/board/erhai/input/ErhaiButtons). The gestures here are specific to OPD2513. To remove the helper, omit it from future payloads and remove only `/Library/LaunchAgents/org.unixnu.opd2513.buttons.plist` and `/Library/OPD2513/button-agent` before the next session.

## Monitoring and USB behavior

The input driver requests a 200 ms boost when it publishes an active contact report. Holding a finger still does not renew the request on every SPI poll. The duration follows the [Erhai governor](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/c5dee36fa8637bc6b558168fc0609f5ae8750547/drivers/soc/thermal/Governor.h). The OPD2513 frequency ceiling and thermal controls still apply.

On V38 use `bash scripts/monitor/read-temperatures.sh` for a snapshot or append a duration in seconds. The driver publishes the two CPU banks and GPU bank together with a live battery reading. It retries missing TSENS validity up to two times, inspired by the [Erhai sampler](https://github.com/yzddmr6/onepluspad-2pro-macos/blob/c5dee36fa8637bc6b558168fc0609f5ae8750547/drivers/soc/thermal/Sm8750Thermal.cpp). Only hardware-valid samples count. An idle battery worker can request a temperature update between full property sweeps. The reader rejects incomplete banks, simulated data, old kernels and stale samples. It warns at 70 °C and exits on a 75 °C reading sustained for 5 seconds, an 80 °C peak, a 39 °C battery reading or thermal limiting. These are conservative test thresholds.

The observer alone does not control a workload. For a dedicated foreground command, `bash scripts/monitor/guard-test.sh SECONDS /absolute/path/to/test [args]` requires a controller sending one newline per second on standard input. It waits for two fresh, cool readings with advancing battery and die timestamps. It limits the test to 1–30 seconds and stops its own process group on a disconnect, stalled monitor, invalid reading or thermal stop. Keep test children in that group. Do not use it with launch services, existing applications, daemons or detached work. Check sensors and shutdown behavior on the device before running any performance work.

The [ErhaiStatus](https://github.com/yzddmr6/ErhaiStatus) profile displays CPU and memory in the menu bar. The CPU temperature in its panel is the P cluster. Read both clusters when evaluating heat.

The Android helper requires a separately enrolled USB identity and checks the B slot and live thermal HAL data. It requests the standard Android bootloader target at most once. Some ColorOS versions return to Android even when the reboot reason is recorded correctly. Verify native Fastboot independently before any handoff. Never treat fastbootd as native Fastboot.

See [NOTICE.md](NOTICE.md) for third-party credits and licensing.
