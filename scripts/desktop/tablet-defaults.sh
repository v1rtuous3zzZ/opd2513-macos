#!/bin/bash
# Run explicitly on the tablet as administrator. No launch daemon or automatic reboot.
set -euo pipefail
export PATH=/usr/bin:/bin:/usr/sbin:/sbin LC_ALL=C
umask 077
[[ $EUID == 0 ]] || exit 1
state=/private/var/db/opd2513-desktop
domain=/Library/Preferences/com.apple.SoftwareUpdate
keys=(AutomaticDownload AutomaticallyInstallMacOSUpdates ConfigDataInstall CriticalUpdateInstall)
values=(0 0 1 1)
job=com.apple.modelcatalogd
write_bool() {
    case "$2" in
        0) defaults write "$domain" "$1" -bool false;;
        1) defaults write "$domain" "$1" -bool true;;
        *) return 1;;
    esac
}
preference() { defaults read "$domain" "$1" 2>/dev/null || echo absent; }
disabled() {
    launchctl print-disabled system | awk -F'"' -v name="$job" '
        $2==name && /=> disabled/ {found=1}
        END {print found+0}'
}
case "${1:-}" in
    apply)
        [[ ! -L "$state" ]] || exit 1
        mkdir -p "$state"
        [[ $(stat -f %u "$state") == 0 ]] || exit 1
        if [[ ! -f "$state/before" ]]; then
            launchctl print "system/$job" >/dev/null
            {
                for k in "${keys[@]}"; do
                    v=$(preference "$k")
                    [[ $v == 0 || $v == 1 || $v == absent ]] || exit 1
                    echo "$k $v"
                done
                echo "$job $(disabled)"
            } > "$state/pending"
            mv "$state/pending" "$state/before"
        fi
        for i in "${!keys[@]}"; do
            write_bool "${keys[i]}" "${values[i]}"
            [[ $(preference "${keys[i]}") == "${values[i]}" ]] || exit 1
        done
        launchctl disable "system/$job"
        [[ $(disabled) == 1 ]] || exit 1
        ;;
    restore)
        [[ -f "$state/before" && ! -L "$state/before" && $(stat -f %u "$state/before") == 0 ]] || exit 1
        while read -r key value; do
            if [[ $key == "$job" && $value == 0 ]]; then launchctl enable "system/$job"; fi
            for i in "${!keys[@]}"; do
                [[ $key == "${keys[i]}" && $(preference "$key") == "${values[i]}" ]] || continue
                case "$value" in
                    absent) defaults delete "$domain" "$key";;
                    0|1) write_bool "$key" "$value";;
                    *) exit 1;;
                esac
            done
        done < "$state/before"
        mv "$state/before" "$state/restored"
        ;;
    status) ;;
    *) exit 64 ;;
esac
for k in "${keys[@]}"; do echo "$k $(preference "$k")"; done
echo "$job disabled=$(disabled)"
