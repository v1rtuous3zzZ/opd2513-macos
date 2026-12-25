#!/bin/bash
# Observe only. A numeric GPU value may still be a CPU fallback.
set -eu
export LC_ALL=C
exec /usr/bin/perl - "$@" <<'PERL'
use strict;
use warnings;
use Time::HiRes qw(clock_gettime CLOCK_MONOTONIC sleep alarm);
$|=1;
my $duration = shift // '0';
die "usage: read-temperatures.sh [seconds 0..300]\n"
    unless !@ARGV && $duration =~ /\A[0-9]{1,3}\z/ && $duration <= 300;
my ($since, $last);
my $start = clock_gettime(CLOCK_MONOTONIC);
$SIG{ALRM} = sub { die "temperature sample timed out\n" };
while (1) {
    alarm 2;
    my $data = qx{/usr/sbin/ioreg -r -c AppleSmartBattery -w0};
    die "ioreg failed\n" if $?;
    my $pm = qx{/usr/bin/pmset -g therm};
    die "pmset failed\n" if $?;
    alarm 0;
    my $now = clock_gettime(CLOCK_MONOTONIC);
    die "sampling interrupted\n" if defined $last && $now-$last > 2;
    $last = $now;
    my %r = $data =~ /^[ \t|]*"([a-zA-Z]+)"\s*=\s*([0-9]+)\s*$/mg;
    my ($m,$p,$g,$b,$v,$pct,$a) = @r{qw(CpuMTempDeciC CpuPTempDeciC GpuTempDeciC Temperature Voltage CurrentCapacity InstantAmperage)};
    for ($m,$p) { die "CPU temperature unavailable\n" unless defined && $_>0 && $_<=1500 }
    die "battery temperature unavailable\n" unless $b && $b<=9000 && $v && defined $pct && defined $a
        && !($pct==100 && $v==4350 && $a==0 && $b==3000);
    my $gpu = defined($g) && $g>0 && $g<=1500;
    my $peak = $m>$p ? $m : $p;
    $peak=$g if $gpu && $g>$peak;
    if ($peak>=750) { $since //= $now } else { undef $since }
    my $held = defined($since) ? $now-$since : 0;
    my ($warning) = $pm =~ /Thermal Warning Level\s*=\s*(\d+)/;
    my ($speed) = $pm =~ /CPU_Speed_Limit\s*=\s*(\d+)/;
    my ($sched) = $pm =~ /CPU_Scheduler_Limit\s*=\s*(\d+)/;
    die "thermal limits unavailable\n" unless defined $warning && defined $speed && defined $sched;
    my $stop = $b>=3900 ? 'battery' : $peak>=800 ? 'peak' : $held>=5 ? 'sustained' :
               $warning || $speed<100 || $sched<100 ? 'system' : '';
    my $state = $stop ? "STOP $stop" : $peak>=700 ? 'WARN' : 'OBSERVE';
    printf "%.2fs M %.1f P %.1f GPU %s batt %.1f C %s\n",$now-$start,$m/10,$p/10,
        $gpu ? sprintf('%.1f?',$g/10) : '--',$b/100,$state;
    exit 2 if $stop;
    die "GPU data absent. Observation stopped.\n" if !$gpu && $duration;
    last if $now-$start >= $duration;
    sleep 0.5;
}
PERL
