#!/usr/bin/env bash
# Build kernel Wi-Fi objects from pinned public sources in a reusable workspace.
set -euo pipefail
RUNNER_TEMP="$(cd "${1:?parent of ws/ required}" && pwd)"
GITHUB_WORKSPACE="$(cd "$(dirname "$0")/.." && pwd)"
export UNIXNU_XNU_ARCH=arm64e UNIXNU_IOS_VERSION=27.0
ATH_DIR="$RUNNER_TEMP/ws/checkouts/UniXNU-sheng/drivers/Ath12kWifi"
SHENG="$RUNNER_TEMP/ws/checkouts/UniXNU-sheng"
test "$(git -C "$ATH_DIR" rev-parse HEAD)" = 61c3fac122ccfdc54c4adc70eae93c545918928c
apply_once() {
  if ! git -C "$1" apply --reverse --check "$2" 2>/dev/null; then
    git -C "$1" apply "$2"
  fi
}
apply_once "$SHENG" "$GITHUB_WORKSPACE/scripts/iceland-wifi.patch"
apply_once "$ATH_DIR" "$GITHUB_WORKSPACE/scripts/ath12k-power.patch"
apply_once "$ATH_DIR" "$GITHUB_WORKSPACE/scripts/ath12k-rx52.patch"
python3 -B "$GITHUB_WORKSPACE/scripts/test-wifi57.py" "$RUNNER_TEMP/ws/checkouts/UniXNU-iceland" "$ATH_DIR"
python3 -B "$GITHUB_WORKSPACE/scripts/test-rx52.py" "$ATH_DIR"
# WCN7860 hw2.0 patches apply after preparation. The pinned 61c3fac has no AWDL RX hook.
PEACH_SRC="$RUNNER_TEMP/peach-source"
PEACH_REV=a265cd91e8c7e2fa91e17a23e35970b850ce392b
if [[ ! -d "$PEACH_SRC/.git" ]]; then
  git init -q "$PEACH_SRC"
  git -C "$PEACH_SRC" remote add origin https://github.com/ixame/wuji.git
fi
if ! git -C "$PEACH_SRC" cat-file -e "$PEACH_REV^{commit}" 2>/dev/null; then
  git -C "$PEACH_SRC" fetch -q --filter=blob:none --depth=1 origin "$PEACH_REV"
fi
git -C "$PEACH_SRC" checkout -q "$PEACH_REV" -- patches/Ath12kWifi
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
fi
if ! git -C "$ATH_DIR/deps/freebsd" cat-file -e "$FBSD_COMMIT^{commit}" 2>/dev/null; then
  git -C "$ATH_DIR/deps/freebsd" fetch -q --depth 1 --filter=blob:none origin "$FBSD_COMMIT"
fi
git -C "$ATH_DIR/deps/freebsd" checkout -q --detach "$FBSD_COMMIT"
PYTHONPATH="$RUNNER_TEMP/ws/checkouts/UniXNU/scripts" \
  python3 "$RUNNER_TEMP/ws/checkouts/UniXNU-sheng/scripts/build-ath12k-wifi.py" \
    "$ATH_DIR" \
    "$RUNNER_TEMP/ws/ath12k-wifi-macos27" "$PEACH"
grep -q 'PCI_VDEVICE(QCOM, WCN7860_DEVICE_ID)' "$ATH_DIR/out/ath12k-src/wifi7/pci.c"
grep -q 'WCN7860/hw2.0' "$ATH_DIR/out/ath12k-src/wifi7/hw.c"

grep -q opd_wifi_refill "$ATH_DIR/out/ath12k-src/dp_rx.c"
grep -q ath12k_mac_apply_link_power "$ATH_DIR/out/ath12k-src/mac.c"
grep -q opd_sta_fallback "$ATH_DIR/out/ath12k-src/core.h"
python3 -B "$GITHUB_WORKSPACE/scripts/test-txpower52.py" --prepared "$ATH_DIR/out/ath12k-src/mac.c"
