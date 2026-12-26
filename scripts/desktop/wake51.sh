#!/bin/bash
# Run from the active desktop account. No passwords in arguments or files.
set -eu
test "$(id -u)" != 0
test "$(stat -f %u /dev/console)" = "$(id -u)"
test "$(defaults read /Library/Preferences/com.apple.loginwindow autoLoginUser)" = "$(id -un)"
case "${1:-status}" in
  status) exec /usr/sbin/sysadminctl -screenLock status ;;
  off|immediate) ;;
  *) exit 64 ;;
esac
/usr/sbin/sysadminctl -screenLock "$1" -password -
status=$(/usr/sbin/sysadminctl -screenLock status 2>&1)
printf '%s\n' "$status"
case "$1:$status" in
  off:*"screenLock is off"*) enabled=0 ;;
  immediate:*immediate*) enabled=1 ;;
  *) exit 1 ;;
esac
/usr/bin/defaults write com.apple.screensaver askForPassword -int "$enabled"
