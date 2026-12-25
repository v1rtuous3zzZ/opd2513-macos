#!/usr/bin/env bash
# Build kernel Wi-Fi objects from pinned public sources in a fresh workspace.
set -euo pipefail
RUNNER_TEMP="$(cd "${1:?parent of ws/ required}" && pwd)"
GITHUB_WORKSPACE="$(cd "$(dirname "$0")/.." && pwd)"
export UNIXNU_XNU_ARCH=arm64e UNIXNU_IOS_VERSION=27.0
ATH_DIR="$RUNNER_TEMP/ws/checkouts/UniXNU-sheng/drivers/Ath12kWifi"
SHENG="$RUNNER_TEMP/ws/checkouts/UniXNU-sheng"
test "$(git -C "$ATH_DIR" rev-parse HEAD)" = 61c3fac122ccfdc54c4adc70eae93c545918928c
git -C "$SHENG" apply "$GITHUB_WORKSPACE/scripts/iceland-wifi.patch"
# WCN7860 hw2.0 patches apply after preparation. The pinned 61c3fac has no AWDL RX hook.
PEACH_SRC="$RUNNER_TEMP/peach-source"
PEACH_REV=a265cd91e8c7e2fa91e17a23e35970b850ce392b
git init -q "$PEACH_SRC"
git -C "$PEACH_SRC" remote add origin https://github.com/ixame/wuji.git
git -C "$PEACH_SRC" fetch -q --filter=blob:none --depth=1 origin "$PEACH_REV"
test "$(git -C "$PEACH_SRC" rev-parse FETCH_HEAD)" = "$PEACH_REV"
git -C "$PEACH_SRC" checkout -q FETCH_HEAD -- patches/Ath12kWifi
PEACH="$PEACH_SRC/patches/Ath12kWifi"
grep -E '^000[12356]-.*[.]patch$' "$PEACH/series" > "$RUNNER_TEMP/peach-series"
test "$(wc -l < "$RUNNER_TEMP/peach-series" | tr -d ' ')" = 5
cp "$RUNNER_TEMP/peach-series" "$PEACH/series"
FBSD_COMMIT=$(jq -r '.freebsd.commit' "$ATH_DIR/tools/source-lock.json")
FBSD_URL=$(jq -r '.freebsd.url' "$ATH_DIR/tools/source-lock.json")
if [ ! -d "$ATH_DIR/deps/freebsd/.git" ]; then
  mkdir -p "$ATH_DIR/deps/freebsd"
  git -C "$ATH_DIR/deps/freebsd" init -q
  git -C "$ATH_DIR/deps/freebsd" remote add origin "$FBSD_URL"
  git -C "$ATH_DIR/deps/freebsd" sparse-checkout init --cone
  git -C "$ATH_DIR/deps/freebsd" sparse-checkout set sys/compat/linuxkpi sys/net80211 sys/sys
  git -C "$ATH_DIR/deps/freebsd" fetch -q --depth 1 --filter=blob:none origin "$FBSD_COMMIT"
  git -C "$ATH_DIR/deps/freebsd" checkout -q --force FETCH_HEAD
fi
PYTHONPATH="$RUNNER_TEMP/ws/checkouts/UniXNU/scripts" \
  python3 "$RUNNER_TEMP/ws/checkouts/UniXNU-sheng/scripts/build-ath12k-wifi.py" \
    "$ATH_DIR" \
    "$RUNNER_TEMP/ws/ath12k-wifi-macos27" "$PEACH"
grep -q 'PCI_VDEVICE(QCOM, WCN7860_DEVICE_ID)' "$ATH_DIR/out/ath12k-src/wifi7/pci.c"
grep -q 'WCN7860/hw2.0' "$ATH_DIR/out/ath12k-src/wifi7/hw.c"
