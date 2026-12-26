#!/bin/bash
# Bounded read-only snapshot. No SSIDs, addresses, key material or packet contents.
set -eu
export LC_ALL=C
date -u
sysctl -n kern.version
sysctl hw.memsize vm.shared_region_common_auth_mappings vm.shared_region_auth_remaps 2>/dev/null || true
pmset -g stats | grep -E 'Sleep Count|Wake Count' || true
for i in 1 2 3; do
    date -u +%s
    ifconfig en0 | awk '/status:/{print $2}'
    netstat -ibn -I en0 | awk '/^en0/ && /<Link#/ {print "rx", $5, "rx_errors", $6, "tx", $8, "tx_errors", $9;exit}'
    if [[ "$i" != 3 ]]; then sleep 2; fi
done
netstat -s -p tcp | grep -E 'data packet.*retransmitted|retransmit timeout|keepalive timeout' || true
/usr/bin/log show --style compact --last 10m --predicate 'process == "kernel" AND (eventMessage CONTAINS "wifi-net: input moves" OR eventMessage CONTAINS "wifi-net: kick" OR eventMessage CONTAINS "radio close timeout" OR eventMessage CONTAINS "tx queue full")' 2>/dev/null | tail -10
