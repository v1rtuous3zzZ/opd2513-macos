#pragma once

#include <stddef.h>
#include <stdint.h>
#include <string.h>

namespace IcelandSmc {
struct SmcKeyData {
    uint32_t key;
    uint8_t vers[6];
    uint16_t pLimitEmpty;
    uint32_t pLimitHeader; // Version and length precede the three limits.
    uint32_t pLimit[3];
    uint32_t keyInfoSize, keyInfoType;
    uint8_t keyInfoAttr, keyInfoRes;
    uint16_t keyInfoPad;
    uint8_t result, status, data8, pad;
    uint32_t data32;
    uint8_t bytes[32];
};
static_assert(sizeof(SmcKeyData) == 0x50);
static_assert(offsetof(SmcKeyData, keyInfoSize) == 0x1c && offsetof(SmcKeyData, result) == 0x28 &&
              offsetof(SmcKeyData, data8) == 0x2a && offsetof(SmcKeyData, bytes) == 0x30);

enum class Status { Ok, BadArgument, Unsupported, NotPrivileged };

inline Status openStatus(uint32_t type, bool platform, bool soc, bool access) {
    if (type > 1) return Status::Unsupported;
    return platform && soc && access ? Status::Ok : Status::NotPrivileged;
}

// Store both CHLS bytes in one atomic word so readers see a consistent pair.
struct ChargeState {
    uint32_t value = 100;

    uint32_t read() const { return __atomic_load_n(&value, __ATOMIC_RELAXED); }

    // Accept IOExternalMethodArguments or its host-test equivalent.
    template<class Args>
    Status call(uint32_t selector, Args &args) {
        if (args.scalarInputCount || args.scalarOutputCount ||
            args.structureInputDescriptor || args.structureOutputDescriptor)
            return Status::BadArgument;
        const auto size = args.structureInputSize;
        if (selector < 2)
            return size || args.structureOutputSize ? Status::BadArgument : Status::Ok;
        if (selector != 2) return Status::Unsupported;
        if (!args.structureInput || !args.structureOutput || size != args.structureOutputSize ||
            (size != sizeof(SmcKeyData) && size != 0xa8)) return Status::BadArgument;

        SmcKeyData in, out{};
        memcpy(&in, args.structureInput, sizeof(in));
        memset(args.structureOutput, 0, size);
        out.data8 = in.data8;
        if (in.data8 == 8) {
            out.result = 0xb8; // No enumerable keys.
        } else {
            if (in.data8 != 5 && in.data8 != 6 && in.data8 != 9) return Status::Unsupported;
            out.key = in.key;
            if (in.key != 0x43484c53u) { // CHLS
                out.result = 0x84;
            } else {
                out.keyInfoSize = 2;
                if (in.data8 == 9) {
                    out.keyInfoType = 0x75693136u; // ui16
                    out.keyInfoAttr = 0xd0;
                } else if (in.keyInfoSize < 2) {
                    return Status::BadArgument;
                } else if (in.data8 == 5) {
                    const uint32_t state = read();
                    out.bytes[0] = uint8_t(state);
                    out.bytes[1] = uint8_t(state >> 8);
                } else {
                    const uint32_t limit = in.bytes[0] ? in.bytes[0] : 100u;
                    if (limit < 50 || limit > 100) return Status::BadArgument;
                    __atomic_store_n(&value, limit | (uint32_t(in.bytes[1]) << 8), __ATOMIC_RELAXED);
                }
            }
        }
        memcpy(args.structureOutput, &out, sizeof(out));
        args.structureOutputSize = size;
        return Status::Ok;
    }
};
} // namespace IcelandSmc
