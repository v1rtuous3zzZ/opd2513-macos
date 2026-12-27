#!/usr/bin/env bash
# Reconstructs the complete verified OnePlus Pad 3 Pro (OPD2513 / iceland)
# UniXNU macOS 27.3 workspace on any Linux/WSL2/macOS host from the pinned revisions and source changes.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK_DIR="${1:-$REPO_ROOT/workspace}"
CHECKOUTS_DIR="$WORK_DIR/checkouts"
mkdir -p "$CHECKOUTS_DIR" "$WORK_DIR/inputs"

clone_pinned() {
  local name="$1"
  local url="$2"
  local commit="$3"
  local dst="$CHECKOUTS_DIR/$name"
  if [[ -d "$dst/.git" ]]; then
    echo "== $name already exists at $dst, fetching $commit =="
    git -C "$dst" fetch --depth 1 origin "$commit"
  else
    echo "== Cloning $name ($url @ ${commit:0:12}) =="
    git clone --depth 1 "$url" "$dst"
    git -C "$dst" fetch --depth 1 origin "$commit"
  fi
  git -C "$dst" checkout --detach "$commit"
  test "$(git -C "$dst" rev-parse HEAD)" = "$commit"
  # Compatibility symlink at $WORK_DIR/<name> -> checkouts/<name> (if not already a real directory)
  if [[ ! -e "$WORK_DIR/$name" || -L "$WORK_DIR/$name" ]]; then
    ln -sfn "checkouts/$name" "$WORK_DIR/$name"
  fi
}

clone_pinned "UniXNU" "https://github.com/UniXNU/UniXNU.git" "7b1237932be1c66c85b39ddb702e1473deb1cc3b"
git -C "$CHECKOUTS_DIR/UniXNU" submodule update --init --depth 1 drivers/DarwinBoot drivers/QcomGeniSpi drivers/SoftwareAES
git -C "$CHECKOUTS_DIR/UniXNU/drivers/SoftwareAES" apply "$REPO_ROOT/scripts/software-aes.patch"
clone_pinned "UniXNU-iceland" "https://github.com/zhangxucheng018/UniXNU-iceland.git" "ed9dc17c91cfc994d755c8bc76c2de70aed3c20d"
git -C "$CHECKOUTS_DIR/UniXNU-iceland" submodule update --init --recursive --depth 1
clone_pinned "UniXNU-sm8850-common" "https://github.com/Sunshineix/UniXNU-sm8850-common.git" "01dc053d5bc4a8590b4f66a65761bbb998de8066"
clone_pinned "uefi-iceland" "https://github.com/Project-Silicium/Mu-Silicium.git" "08427148f2f344615b0106922aefdfaea6f1269c"
if [[ "${SKIP_UEFI_SUBMODULES:-0}" != "1" ]]; then
  git -C "$CHECKOUTS_DIR/uefi-iceland" submodule update --init --depth 1 \
    Common/Mu Common/Mu_OEM_Sample Silicium-ACPI Silicon/Silicium/OpensslPkg/Library/OpensslLib/openssl
fi
clone_pinned "UniXNU-sheng" "https://github.com/UniXNU/UniXNU-sheng.git" "632d260efe314b07a481d260367b4d4984a2c4b2"
git -C "$CHECKOUTS_DIR/UniXNU-sheng" submodule update --init --depth 1 \
  drivers/Ath12kWifi drivers/ShengHidInput drivers/QcaBluetooth drivers/QcomDwc3
clone_pinned "NativeMetal" "https://github.com/UniXNU/NativeMetal.git" "83ab115eccccf2b8f8c9e325257232f54fc6b5ea"

# OPD2513 has no Apple SEP. Import just the tested 26C5035r software service
# and its license, keeping Iceland's IOKit registration and hardware drivers.
aks="$CHECKOUTS_DIR/UniXNU-iceland/drivers/AppleKeyStoreState"
src="$CHECKOUTS_DIR/erhai-keystore"
rev=$(jq -er '.macos_keystore.commit' "$REPO_ROOT/pins.json")
url=$(jq -er '.macos_keystore.url' "$REPO_ROOT/pins.json")
digest=$(jq -er '.macos_keystore.source_sha256' "$REPO_ROOT/pins.json")
git init -q "$src"
git -C "$src" config remote.origin.url "$url"
git -C "$src" fetch -q --filter=blob:none --depth=1 origin "$rev"
test "$(git -C "$src" rev-parse FETCH_HEAD)" = "$rev"
git -C "$src" checkout -q FETCH_HEAD -- LICENSE drivers/common/platform/KeyStoreStandIn.cpp
mkdir -p "$aks"
cp "$src"/{LICENSE,drivers/common/platform/KeyStoreStandIn.cpp} "$aks/"
echo "$digest  $aks/KeyStoreStandIn.cpp" | shasum -a 256 -c -
git -C "$CHECKOUTS_DIR/UniXNU-iceland" apply --directory=drivers/AppleKeyStoreState "$REPO_ROOT/scripts/keystore-26C5035r.patch"

# Keep the RAM-only build free of the boot_b writer and raw input logs.
git -C "$CHECKOUTS_DIR/UniXNU-iceland" apply "$REPO_ROOT/scripts/iceland-ram-boot.patch"
git -C "$CHECKOUTS_DIR/UniXNU-iceland" apply "$REPO_ROOT/scripts/iceland-runtime.patch"
git -C "$CHECKOUTS_DIR/UniXNU-iceland" apply "$REPO_ROOT/scripts/iceland-buttons.patch"
# Use the 26C5035r single-layer scaler without moving the GOP presenter or its ABI.
geometry="$CHECKOUTS_DIR/UniXNU-iceland/package/dp/NativeLegacyRequest.h"
curl --fail --silent --show-error --location --retry 3 \
  https://raw.githubusercontent.com/UniXNU/GopFramebuffer/932e30f1003983b61f7a7d20a31e99be495ef28e/NativeLegacyRequest.h \
  -o "$geometry"
echo "c4492cab45b7ca13f27574b33916bd0b8256f46910a28e752f63b0f78f430a2b  $geometry" | shasum -a 256 -c -
git -C "$CHECKOUTS_DIR/UniXNU-sheng/drivers/ShengHidInput" apply "$REPO_ROOT/scripts/iceland-accessibility.patch"

for kit in UniXNU UniXNU-iceland UniXNU-sm8850-common uefi-iceland; do
    git -C "$CHECKOUTS_DIR/$kit" apply "$REPO_ROOT/patches/$kit.patch"
done
git -C "$CHECKOUTS_DIR/UniXNU-iceland" apply "$REPO_ROOT/scripts/iceland-v43.patch"
git -C "$CHECKOUTS_DIR/UniXNU-iceland" apply "$REPO_ROOT/scripts/iceland-v44.patch"
git -C "$CHECKOUTS_DIR/UniXNU-iceland" apply "$REPO_ROOT/scripts/iceland-v45.patch"
git -C "$CHECKOUTS_DIR/UniXNU-iceland" apply "$REPO_ROOT/scripts/iceland-v46.patch"
git -C "$CHECKOUTS_DIR/UniXNU-iceland" apply "$REPO_ROOT/scripts/iceland-v47.patch"
git -C "$CHECKOUTS_DIR/UniXNU-iceland" apply "$REPO_ROOT/scripts/iceland-v50.patch"
git -C "$CHECKOUTS_DIR/UniXNU-iceland" apply "$REPO_ROOT/scripts/iceland-v51.patch"
git -C "$CHECKOUTS_DIR/UniXNU-iceland" apply "$REPO_ROOT/scripts/iceland-v52.patch"
git -C "$CHECKOUTS_DIR/UniXNU-iceland" apply "$REPO_ROOT/scripts/iceland-storage52.patch"
git -C "$CHECKOUTS_DIR/UniXNU-iceland" apply "$REPO_ROOT/scripts/iceland-v57.patch"
git -C "$CHECKOUTS_DIR/UniXNU-iceland" apply "$REPO_ROOT/scripts/iceland-touch57.patch"
git -C "$CHECKOUTS_DIR/UniXNU-iceland" apply "$REPO_ROOT/scripts/iceland-wifi57.patch"
git -C "$CHECKOUTS_DIR/UniXNU-iceland" apply "$REPO_ROOT/scripts/iceland-v58.patch"
git -C "$CHECKOUTS_DIR/UniXNU-iceland" apply "$REPO_ROOT/scripts/iceland-v59.patch"
cp -a "$REPO_ROOT/overlays/UniXNU/." "$CHECKOUTS_DIR/UniXNU/"
cp -a "$REPO_ROOT/overlays/UniXNU-iceland/." "$CHECKOUTS_DIR/UniXNU-iceland/"
cp "$CHECKOUTS_DIR/UniXNU-iceland/package/power/OpdButtons.h" "$CHECKOUTS_DIR/UniXNU-sheng/drivers/ShengHidInput/"
cp -a "$REPO_ROOT/overlays/UniXNU-sm8850-common/." "$CHECKOUTS_DIR/UniXNU-sm8850-common/"
cp -a "$REPO_ROOT/overlays/uefi-iceland/." "$CHECKOUTS_DIR/uefi-iceland/"
