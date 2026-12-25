#!/bin/bash
# Last observed per-process counters, not a sum of cumulative checkpoints.
set -euo pipefail
case $#:${1:-} in
  1:--stdin) ;;
  1:--recent) ;;
  *) echo "usage: bash air-cache.sh --recent | --stdin" >&2; exit 2 ;;
esac
read_events() {
    if [[ $1 == --stdin ]]; then
        cat
    else
        /usr/bin/perl -e 'alarm 8; exec @ARGV or die $!' /usr/bin/log show \
          --last 2m --style compact --predicate \
          'subsystem == "org.unixnu.nativemetal" AND (eventMessage BEGINSWITH "nmv2-air-cache q=" OR eventMessage BEGINSWITH "nmv2-air-dir ")'
    fi
}
read_events "$1" | /usr/bin/perl -we '
    use strict;
    my (%dir, %latest);
    while (<STDIN>) {
        next unless /\b(\d{2}:\d{2}:\d{2}(?:\.\d+)?)\s+\w+\s+(.+?)\[(\d+)(?::[[:xdigit:]]+)?\]/;
        my ($t, $proc) = ($1, "$2\[$3\]");
        if (/nmv2-air-dir v42 write=([01]) metal=([01]) shared=([01])/) {
            $dir{$proc} = "write=$1 metal=$2 shared=$3";
        } elsif (/nmv2-air-cache q=(\d+) writable=(\d+) sys=(\d+) pack=(\d+) seed=(\d+) cold=(\d+)( diskoff=1)? rev=([a-zA-Z0-9._-]+)/) {
            my ($q,$w,$s,$p,$seed,$cold,$off,$rev) = ($1,$2,$3,$4,$5,$6,$7,$8);
            my $hit = $w+$s+$p+$seed;
            my $ratio = $q && $hit+$cold==$q ? sprintf("%.1f%%",100*$hit/$q) : "n/a";
            next if exists $latest{$proc} && $latest{$proc}[0] > $q;
            $latest{$proc} = [$q, "$t $proc q=$q writable=$w sys=$s pack=$p seed=$seed cold=$cold".($off // "")." hit=$ratio rev=$rev"];
        }
    }
    for my $proc (sort keys %latest) {
        print $latest{$proc}[1], " ", ($dir{$proc} // "availability=unknown"), "\n";
    }
    print "No matching AIR checkpoints\n" unless keys %latest;
'
