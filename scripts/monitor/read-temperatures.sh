#!/bin/bash
# V38 raw physical banks and battery reply, published as one IORegistry data value.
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
my ($since, $last, $prev_ts, $prev_batt);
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
    # Darwin CLOCK_UPTIME_RAW (8) has the same origin as mach_absolute_time.
    my $ms = int(1000 * clock_gettime(8));
    die "sampling interrupted\n" if defined $last && $now-$last > 2;
    $last = $now;
    my @samples = $data =~ /"OPDThermalSample"\s*=\s*<([0-9a-fA-F]{96})>/g;
    die "expected one V38 raw thermal sample\n" unless @samples == 1;
    my ($ts,$bt,$m,$p,$g,$b,$vm,$vp,$vg,$vb) = unpack('Q<Q<l<4V4',pack('H*',$samples[0]));
    die "stale TSENS sample\n" unless $ts && $ts <= $ms && $ms-$ts <= 1000 &&
        (!defined $prev_ts || ($ts >= $prev_ts && $ts-$prev_ts <= 1500));
    die "stale battery sample\n" unless $bt && $bt <= $ts && $ms-$bt <= 2000 &&
        (!defined $prev_batt || ($bt >= $prev_batt && $bt-$prev_batt <= 2000));
    ($prev_ts,$prev_batt) = ($ts,$bt);
    die sprintf("invalid TSENS masks M=%x P=%x GPU=%x\n",$vm,$vp,$vg)
        unless $vm == 0xfff && $vp == 0xf && $vg == 0x7ff;
    for ($m,$p,$g) { die "die temperature unavailable\n" unless $_>0 && $_<=1500 }
    die "battery temperature unavailable\n" unless $vb==1 && $b>0 && $b<=9000;
    my $peak = $m>$p ? $m : $p;
    $peak=$g if $g>$peak;
    $since //= $ts if $peak>=820;
    undef $since if $peak<800;
    my $held = defined($since) ? $ts-$since : 0;
    my ($warning) = $pm =~ /Thermal Warning Level\s*=\s*(\d+)/;
    my ($speed) = $pm =~ /CPU_Speed_Limit\s*=\s*(\d+)/;
    my ($sched) = $pm =~ /CPU_Scheduler_Limit\s*=\s*(\d+)/;
    my ($gpu_limit) = $pm =~ /GPU_Speed_Limit\s*=\s*(\d+)/;
    my ($perf) = $pm =~ /Performance Warning Level\s*=\s*(\d+)/;
    die "thermal limits unavailable\n" unless defined $warning && defined $speed && defined $sched;
    my $stop = $b>=4000 ? 'battery' : $peak>=880 ? 'peak' : $held>=5000 ? 'sustained' :
               $warning || $perf || $speed<100 || $sched<100 ||
               (defined $gpu_limit && $gpu_limit<100) ? 'system' : '';
    my $state = $stop ? "STOP $stop" : $peak>=750 ? 'WARN' : 'OBSERVE';
    printf "%.2fs M %.1f P %.1f GPU %.1f batt %.2f C TSENS=%d BATTMGR=%d %s\n",
        $now-$start,$m/10,$p/10,$g/10,$b/100,$ts,$bt,$state;
    exit 2 if $stop;
    last if $now-$start >= $duration;
    sleep 0.5;
}
PERL
