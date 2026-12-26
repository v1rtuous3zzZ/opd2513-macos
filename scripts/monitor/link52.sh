#!/bin/bash
# Snapshot only. The kernel owns the rolling buffer; SSH need not stay open.
set -eu
export LC_ALL=C
decode() {
  /usr/bin/awk '
  function word(i, p,k,b,v) {
    p=1+8*i; v=0
    for(k=3;k>=0;k--) {
      b=p+2*k
      v=256*v+16*(index(digits,substr(hex,b,1))-1)+index(digits,substr(hex,b+1,1))-1
    }
    return v
  }
  /"OPDWifiHistory"[[:space:]]*=[[:space:]]*</ {
    hex=tolower($0); sub(/^.*</,"",hex); sub(/>.*/,"",hex)
    digits="0123456789abcdef"
    if(length(hex)!=24608 || hex ~ /[^0-9a-f]/) next
    pos=word(1); count=word(2)
    if(word(0)!=52 || pos>=128 || count>128 || word(3)!=24 || (count<128 && pos!=count)) next
    print "seconds generation state mhz joins losses reason sleeps wakes close_timeout msi ingress submitted dlil_in if_out arp_in arp_out no_mbuf refill_calls free_before posted short_total gaps resumed"
    for(j=0;j<count;j++) {
      at=4+24*((128+pos-count+j)%128)
      for(col=0;col<24;col++) printf "%.0f%s",word(at+col),(col==23?"\n":" ")
    }
    ok=1; exit
  }
  END { if(!ok) exit 1 }'
}
if [[ $# == 1 && $1 == --decode ]]; then decode; exit; fi
date -u
sysctl -n kern.version
sysctl hw.memsize vm.shared_region_common_auth_mappings vm.shared_region_auth_remaps 2>/dev/null || true
pmset -g stats | grep -E 'Sleep Count|Wake Count' || true
if ! /usr/sbin/ioreg -l -w 0 -d 2 | decode; then
  echo "OPDWifiHistory unavailable or invalid; no conclusion about RX progress"
fi
ifconfig en0 | awk '/status:/{print $2}'
netstat -ibn -I en0 | awk '/^en0/ && /<Link#/ {print "rx", $5, "rx_errors", $6, "tx", $8, "tx_errors", $9;exit}'
netstat -s -p tcp | grep -E 'data packet.*retransmitted|retransmit timeout|keepalive timeout' || true
