#!/bin/bash
# Only for a foreground test process that keeps its children in its own group.
# The controller must send one newline per second on stdin while connected.
set -eu
cd "$(dirname "$0")"
exec /usr/bin/perl - "$@" 3<&0 <<'PERL'
use strict;
use warnings;
use POSIX qw(setsid WNOHANG);
use IO::Select;
use Time::HiRes qw(clock_gettime CLOCK_MONOTONIC alarm);
$|=1;
my $limit = shift // '';
die "usage: guard-test.sh seconds(1..30) /absolute/test [arguments]\n"
    unless $limit =~ /\A[1-9][0-9]?\z/ && $limit<=30 && @ARGV && $ARGV[0] =~ m{\A/} && -x $ARGV[0];
open my $link, '<&=3' or die "missing heartbeat\n";
my ($job,$reader);
sub stop_job {
    return unless $job;
    kill 'KILL', -$job;
    kill 'KILL', $job;
    waitpid($job, 0);
    undef $job;
}
END {
    local $?;
    alarm 0;
    stop_job();
    if ($reader) {
        kill 'TERM', $reader;
        waitpid($reader, 0);
    }
}
for my $sig (qw(INT HUP TERM PIPE ALRM)) {
    $SIG{$sig}=sub { die "STOP $sig\n" };
}
pipe(my $feed,my $writer) or die "observer pipe failed\n";
my $reader_pid = fork();
die "observer fork failed\n" unless defined $reader_pid;
if (!$reader_pid) {
    close $link;
    close $feed;
    open STDOUT, '>&', $writer or POSIX::_exit(127);
    close $writer;
    exec('/bin/bash', './read-temperatures.sh', '45') or POSIX::_exit(127);
}
close $writer;
$reader = $reader_pid;
my $sel = IO::Select->new($feed,$link);
my $start = clock_gettime(CLOCK_MONOTONIC);
my ($heartbeat,$sample_at,$start_ts,$start_batt,$ready,$deadline,$buf);
$sample_at = $start;
$buf = '';
alarm 8;
while (1) {
    my @active = $sel->can_read(.1);
    my $now = clock_gettime(CLOCK_MONOTONIC);
    die "STOP missing heartbeat\n" if $now-($heartbeat // $start) > 2;
    die "STOP observer stalled\n" if $now-$sample_at > 1.5;
    die "STOP timeout\n" if defined $deadline && $now >= $deadline;
    for my $fh (@active) {
        my $n = sysread($fh, my $chunk,4096);
        if ($fh == $link) {
            die "STOP controller disconnected\n" unless $n && $chunk =~ /\A\n+\z/;
            $heartbeat = $now;
            next;
        }
        die "STOP observer lost\n" unless $n;
        $buf .= $chunk;
        while ($buf =~ s/\A([^\n]*)\n//) {
            my $line = $1;
            if ($line =~ / STOP /) { stop_job(); die "$line\n" }
            die "STOP invalid observer record\n"
                unless $line =~ / TSENS=(\d+) BATTMGR=(\d+) (OBSERVE|WARN)\z/;
            my ($ts,$bt,$state)=($1,$2,$3);
            $sample_at = $now;
            print "$line\n";
            if (!$job) {
                die "STOP warm before test\n" unless $state eq 'OBSERVE';
                $start_ts //= $ts;
                $start_batt //= $bt;
                $ready = $ts>$start_ts && $bt>$start_batt;
            }
        }
    }
    if (!$job && $ready && defined $heartbeat && $now-$sample_at < .5) {
        my $pid = fork();
        die "test fork failed\n" unless defined $pid;
        if (!$pid) {
            close $feed;
            close $link;
            open STDIN, '<', '/dev/null' or POSIX::_exit(126);
            defined setsid() or POSIX::_exit(126);
            exec {$ARGV[0]} @ARGV or POSIX::_exit(127);
        }
        $job = $pid;
        $deadline = $now + $limit;
        alarm $limit;
    }
    if ($job && waitpid($job, WNOHANG) == $job) {
        my $status = $?;
        kill 'KILL', -$job;
        undef $job;
        exit (($status & 127) ? 128+($status & 127) : $status >> 8);
    }
}
PERL
