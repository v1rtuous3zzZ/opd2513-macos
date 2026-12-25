// SPDX-License-Identifier: BSD-2-Clause-Patent
// Keep the translation-unit name used by Iceland's late IOKit registration.
#include "KeyStoreStandIn.cpp"

extern "C" IOService *native_keyevents_allocate(void)
{
    return new AppleKeyStore;
}
