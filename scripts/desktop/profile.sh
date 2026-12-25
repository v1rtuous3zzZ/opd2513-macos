#!/bin/bash
# Apply one profile to the first local user's Aqua session, then exit.
set -euo pipefail
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
umask 077
uid=$(id -u)
[[ $uid == 501 ]] || exit 0
here=$(cd "$(dirname "$0")" && pwd)
state="$HOME/Library/Application Support/OPD2513"
gui="gui/$uid"
profile=${1:-}
case "$profile" in
    developer|full) ;;
    status)
        if [[ -f "$state/profile" ]]; then cat "$state/profile"; fi
        launchctl print-disabled "$gui"
        exit ;;
    *) exit 64 ;;
esac
login=${2:-manual}
if [[ $login == login ]]; then
    # Runs once per Aqua login. No polling daemon or KeepAlive job.
    for ((n=0; n<60; ++n)); do
        if [[ $(stat -f %u /dev/console) == "$uid" ]] && pgrep -x -u "$uid" Dock >/dev/null &&
            defaults read com.apple.dock persistent-apps >/dev/null 2>&1; then break; fi
        sleep 1
    done
fi
[[ $(stat -f %u /dev/console) == "$uid" ]] || exit 1
mkdir -p "$state"
# A manual selection lasts until a different image profile is requested.
previous=$(cat "$state/profile" 2>/dev/null || echo full)
requested=$profile
if [[ $login == login && -f "$state/image" && $(cat "$state/image") == "$requested" ]]; then
    profile=$previous
fi
[[ $profile == developer || $profile == full ]] || exit 1
disabled() {
    launchctl print-disabled "$gui" | awk -F'"' '/=> disabled/ {print $2}'
}
restore_priority() {
    [[ -f "$state/background" ]] || return 0
    # Restore only a live PID still registered under the original label.
    launchctl list | awk 'FILENAME==ARGV[1]{keep[$1]=1;next}
        FILENAME==ARGV[2]{if(!keep[$2]) old[$2]=$1;next}
        $1~/^[0-9]+$/ && old[$3]==$1 {print $1}' \
        "$1" "$state/background" - | while read -r pid; do
        taskpolicy -B -p "$pid"
    done
}
# Save only keys this profile owns. The GUI session can clear service
# overrides at login, independently of the user's saved desktop settings.
if [[ $profile == developer ]]; then
    if [[ ! -f "$state/idleTime.before" ]]; then
        if ! defaults -currentHost read com.apple.screensaver idleTime > "$state/idleTime.before" 2>/dev/null; then
            echo absent > "$state/idleTime.before"
        fi
    fi
    defaults -currentHost write com.apple.screensaver idleTime -int 0
    disabled > "$state/disabled.now"
    touch "$state/changed"
    # Release only our own overrides when a later image drops a job.
    awk '/^[A-Za-z][A-Za-z0-9._-]*$/ {print "com.apple." $0}' "$here/agents.txt" | sort -u > "$state/wanted"
    sort -u -o "$state/changed" "$state/changed"
    comm -23 "$state/changed" "$state/wanted" > "$state/dropped"
    while read -r label; do
        [[ $label == com.apple.* ]] && launchctl enable "$gui/$label"
    done < "$state/dropped"
    comm -12 "$state/changed" "$state/wanted" > "$state/retained"
    mv "$state/retained" "$state/changed"
    launchctl list | awk 'NR>1{print $3}' > "$state/loaded.now"
    awk 'FILENAME==ARGV[1]{loaded[$1]=1;next}
         FILENAME==ARGV[2]{off[$1]=1;next}
         loaded[$1] && !off[$1]' \
        "$state/loaded.now" "$state/disabled.now" "$state/wanted" > "$state/pending"
    while read -r label; do
        if launchctl disable "$gui/$label"; then echo "$label" >> "$state/changed"; fi
    done < "$state/pending"
    sort -u -o "$state/changed" "$state/changed"
    disabled > "$state/disabled.now"
    # IPC relaunches Apple helpers during login. Let them finish at lower
    # priority instead of forcing another round of initialization.
    launchctl list | awk 'FILENAME==ARGV[1]{off[$1]=1;next}
        FILENAME==ARGV[2]{if(off[$1]) ours[$1]=1;next}
        $1~/^[0-9]+$/ && ours[$3]{print $1,$3}' \
        "$state/disabled.now" "$state/changed" - > "$state/running"
    restore_priority "$state/changed"
    : > "$state/background"
    while read -r pid label; do
        read -r owner < <(ps -p "$pid" -o uid=) || continue
        [[ $owner == "$uid" ]] || continue
        if taskpolicy -b -p "$pid"; then
            echo "$pid $label" >> "$state/background"
        fi
    done < "$state/running"
    rm -f "$state/loaded.now" "$state/pending" "$state/wanted" "$state/dropped"
elif [[ -f "$state/desktop.plist" ]]; then
    if [[ -f "$state/idleTime.before" ]]; then
        saved=$(cat "$state/idleTime.before")
        if [[ $saved == absent ]]; then
            defaults -currentHost delete com.apple.screensaver idleTime 2>/dev/null || true
        elif [[ $saved =~ ^[0-9]+$ ]]; then
            defaults -currentHost write com.apple.screensaver idleTime -int "$saved"
        fi
        mv "$state/idleTime.before" "$state/restored-idleTime"
    fi
    if [[ -f "$state/changed" ]]; then
        while read -r label; do
            [[ "$label" == com.apple.* ]] && launchctl enable "$gui/$label"
        done < "$state/changed"
        mv "$state/changed" "$state/restored"
    fi
    if [[ -f "$state/background" ]]; then
        restore_priority /dev/null
        mv "$state/background" "$state/restored-background"
    fi
fi
# Saved preferences persist. Avoid rewriting the desktop on repeat logins.
if [[ $profile == developer && ( $previous != developer || $login != login || ! -f "$state/desktop.plist" ) ||
      $profile == full && -f "$state/desktop.plist" ]]; then
    osascript -l JavaScript "$here/appearance.js" "$profile" "$state/desktop.plist"
    if [[ $profile == full ]]; then mv "$state/desktop.plist" "$state/restored.plist"; fi
    if [[ $previous != "$profile" || $login != login ]]; then
        killall -u "$(id -un)" Dock 2>/dev/null || true
    fi
fi
printf '%s\n' "$profile" > "$state/profile"
if [[ $login == login ]]; then printf '%s\n' "$requested" > "$state/image"; fi
