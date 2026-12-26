#!/bin/bash
# On demand only. No navigation, window titles or raw log output.
set -euo pipefail
export LC_ALL=C PATH=/usr/bin:/bin:/usr/sbin:/sbin
events() {
    case "$1" in
        --stdin) cat ;;
        5m|15m|30m|60m|90m)
            /usr/bin/log show --last "$1" --style compact --predicate \
              'process == "Safari" AND (eventMessage == "AppSandbox" OR eventMessage CONTAINS "makeWindowControllers" OR eventMessage CONTAINS "WebProcessProxy::didFinishLaunching" OR eventMessage CONTAINS "applicationDidFinishLaunching" OR eventMessage CONTAINS "Not restoring last session")' ;;
        *) exit 64 ;;
    esac
}
events "${1:-30m}" | /usr/bin/perl -MTime::Local=timegm -ne '
    next unless /^(\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d)\.(\d\d\d)\d*\s+\S+\s+Safari\[(\d+):/;
    my ($y,$mo,$day,$h,$m,$s,$ms,$pid)=($1,$2,$3,$4,$5,$6,$7,$8);
    my $t=eval{1000*timegm($s,$m,$h,$day,$mo-1,$y)+$ms};
    next unless defined($t);
    if (/\(libsystem_secinit.dylib\) AppSandbox\s*$/) {
        $data{$pid}={start=>$t,label=>"$h:$m:$s.$ms"};
        next;
    }
    my $v=$data{$pid} or next;
    my $elapsed=$t-$v->{start};
    if ($elapsed<0 || $elapsed>60000) { delete $data{$pid}; next }
    $v->{web}//=$elapsed if /WebProcessProxy::didFinishLaunching:/;
    $v->{window}//=$elapsed if /:StatePersistence\] makeWindowControllers\s*$/;
    $v->{restore}="no" if /:StatePersistence\] Not restoring last session/;
    if (/:LaunchQuit\] applicationDidFinishLaunching\s*$/) {
        printf "%s pid=%d web_ms=%s controllers_ms=%s launch_ms=%d restored=%s\n",
            $v->{label},$pid,($v->{web}//"-"),($v->{window}//"-"),$elapsed,($v->{restore}//"unknown");
        delete $data{$pid};
        ++$completed;
    }
    END { print "complete=",0+$completed,"\n" }
'
