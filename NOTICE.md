# Source and licensing

Original additions use the terms of the [BSD-2-Clause-Patent license](LICENSE). Existing upstream files and their modified portions retain the applicable upstream notices and terms. This tree distributes changes against the revisions in [pins.json](pins.json). Consult those source trees for file-specific licenses.

- [UniXNU](https://github.com/UniXNU/UniXNU) and [SM8850 common support](https://github.com/Sunshineix/UniXNU-sm8850-common) supply the build system and platform support.
- [UniXNU-iceland](https://github.com/zhangxucheng018/UniXNU-iceland) provides the OPD2513 source baseline. [UniXNU-sheng](https://github.com/UniXNU/UniXNU-sheng) and [wuji](https://github.com/ixame/wuji) supply Wi-Fi and HID work.
- [OnePlus Pad 2 Pro macOS](https://github.com/yzddmr6/onepluspad-2pro-macos) provides a software service used when restoring the workspace. The script fetches its license alongside the pinned source.
- The Metal job uses the [iceland A840 series](https://github.com/mzakamin-hub/iceland-gpu-userland/tree/6919371c360a52ae1aa6c866b32cea29edb5f33f) and [Y700 Gen 5 build script](https://github.com/juniorWee/y700-gen5-macos/blob/13738e0afb5dd783fb7d0486d09628dc616ad9c5/tools/build-nm-bundle.sh). Our cache patch follows the [Y700 sandbox investigation](https://github.com/juniorWee/y700-gen5-macos/blob/13738e0afb5dd783fb7d0486d09628dc616ad9c5/patches/nm/0001-shader-cache-in-sandboxed-processes.patch), the OnePlus Pad 2 Pro cache checks and [NativeMetal #114](https://github.com/UniXNU/NativeMetal/pull/114).
- [Apple XNU](https://github.com/apple-oss-distributions/xnu) is subject to its upstream licenses, including the Apple Public Source License. No proprietary Apple system image or Qualcomm or panel firmware is bundled.
- The UEFI changes target [Mu-Silicium](https://github.com/Project-Silicium/Mu-Silicium). Its license follows.

Copyright (c) Andrei Warkentin. All rights reserved.
Copyright (c) Apple Inc. All rights reserved.
Copyright (c) ARM Limited. All rights reserved.
Copyright (c) Bingxing Wang. All rights reserved.
Copyright (c) DuoWoA authors. All rights reserved.
Copyright (c) Intel Corporation. All rights reserved.
Copyright (c) Linaro Limited. All rights reserved.
Copyright (c) Microsoft Corporation. All rights reserved.
Copyright (c) Samuel Tulach. All rights reserved.
Copyright (c) The Android Open Source Project. All rights reserved.
Copyright (c) The Linux Foundation. All rights reserved.
Copyright (c) Travis Geiselbrecht. All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions
are met:

* Redistributions of source code must retain the above copyright
  notice, this list of conditions and the following disclaimer.
* Redistributions in binary form must reproduce the above copyright
  notice, this list of conditions and the following disclaimer in
  the documentation and/or other materials provided with the
  distribution.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
"AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS
FOR A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE
COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT,
INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING,
BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT
LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN
ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
POSSIBILITY OF SUCH DAMAGE.

## V51

The fixed-key shared-region patch and adapted desktop keyboard are from
[onepluspad-2pro-macos at 99d7077](https://github.com/yzddmr6/onepluspad-2pro-macos/tree/99d7077fe9ae0889d7c428395dc91a27b5b6fb83).
See scripts/erhai-license.txt and scripts/desktop/osk/LICENSE.txt. The original
kernel patch is vm-share-authenticated-cache-mappings-with-fixed-native-PAC-.patch.
The OPD2513 port adds floating placement, size presets, a collapsed button and
hardware-key notifications. The keyboard and wake setting are separate from the
RAM kernel. The RAM picker requires an intact stock Android boot path on reset.
Never install the temporary picker over that slot.
