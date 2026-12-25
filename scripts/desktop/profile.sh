#!/bin/bash
# Reconcile only the console account. No system jobs, persistent-apps or sign-in changes.
set -euo pipefail
export PATH=/usr/bin:/bin:/usr/sbin:/sbin LC_ALL=C
umask 077
uid=$(id -u)
[[ $uid == 501 ]] || exit 0
here=$(cd "$(dirname "$0")" && pwd)
state="$HOME/Library/Application Support/OPD2513"
gui="gui/$uid"
requested=${1:-}
case "$requested" in
    developer|full) ;;
    status) cat "$state/profile"; launchctl print-disabled "$gui"; exit ;;
    *) exit 64 ;;
esac
if [[ ${2:-} == login ]]; then
    for ((n=0; n<60; ++n)); do
        if [[ $(stat -f %u /dev/console) == "$uid" ]] && pgrep -x -u "$uid" Dock >/dev/null; then break; fi
        sleep 1
    done
fi
[[ $(stat -f %u /dev/console) == "$uid" ]] || exit 1
mkdir -p "$state"
previous=$(cat "$state/profile" 2>/dev/null || echo full)
profile=$requested
if [[ ${2:-} == login && -f "$state/image" && $(cat "$state/image") == "$requested" ]]; then
    profile=$previous
fi
[[ $profile == developer || $profile == full ]] || exit 1
cd "$state"
touch changed
sort -u -o changed changed
: > wanted
if [[ $profile == developer ]]; then
    awk '/^[A-Za-z][A-Za-z0-9._-]*$/ {print "com.apple." $0}' "$here/agents.txt" | sort -u > wanted
fi
# Release overrides that this installation recorded, leaving pre-existing exclusions untouched.
comm -23 changed wanted > dropped
while read -r label; do
    [[ $label == com.apple.* ]] || exit 1
    launchctl enable "$gui/$label"
done < dropped
comm -12 changed wanted > retained
mv retained changed
if [[ -f background ]]; then
    # Undo only the priority changes on processes that still have the recorded label and PID.
    launchctl list | awk 'FILENAME==ARGV[1]{old[$2]=$1;next}
        $1~/^[0-9]+$/ && old[$3]==$1 {print $1}' background - | while read -r pid; do
        read -r owner < <(ps -p "$pid" -o uid=) || continue
        [[ $owner == "$uid" ]] || continue
        taskpolicy -B -p "$pid" || { ! kill -0 "$pid" 2>/dev/null || exit 1; }
    done
    mv background restored-background
fi
launchctl print-disabled "$gui" | awk -F'"' '/=> disabled/{print $2}' | sort -u > disabled.now
comm -23 wanted disabled.now > pending
while read -r label; do
    launchctl disable "$gui/$label"
    echo "$label" >> changed
done < pending
sort -u -o changed changed
if [[ -f idleTime.before ]]; then
    saved=$(cat idleTime.before)
    if [[ $(defaults -currentHost read com.apple.screensaver idleTime 2>/dev/null || echo absent) == 0 ]]; then
        if [[ $saved == absent ]]; then
            defaults -currentHost delete com.apple.screensaver idleTime
        elif [[ $saved =~ ^[0-9]+$ ]]; then
            defaults -currentHost write com.apple.screensaver idleTime -int "$saved"
        fi
    fi
    mv idleTime.before restored-idleTime
fi
# The active wallpaper, Dock icons and login settings belong to the user.
if [[ -f desktop.plist ]]; then
    osascript -l JavaScript "$here/appearance.js" "$state"
    mv desktop.plist restored-desktop.plist
fi
printf '%s\n' "$profile" > profile
if [[ ${2:-} == login ]]; then printf '%s\n' "$requested" > image; fi
