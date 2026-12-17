#!/system/bin/sh
# Signed SM-P580 mainline boot update. Executed only after Recovery signature verification.
set -eu
export PATH=/system/bin
outfd=$2
package=$3
ui() { printf 'ui_print %s\nui_print\n' "$*" > /proc/self/fd/"$outfd"; }
fail() { ui "Installation aborted. $*"; exit 1; }
[ "$(getprop ro.product.device)" = gtanotexlwifi ] || fail 'SM-P580 required.'
rec=$(getprop ro.p580.recovery)
case "$rec" in [0-9][0-9]) ;; *) fail 'P580 recovery version is invalid.' ;; esac
[ "$rec" -ge 12 ] || fail 'P580 REC12 or later required.' 
[ "$(getprop p580.recovery.layout)" = ok ] || fail 'Partition layout probe failed.'
for spec in '9 BOOT 122880 65536' '10 RECOVERY 188416 77824' '18 SYSTEM 393216 7323648' '19 CACHE 7716864 409600' '22 USERDATA 8259584 22503424'; do
    set -- $spec
    d=/sys/class/block/mmcblk0p$1
    [ "$(sed -n 's/^PARTNAME=//p' "$d/uevent")" = "$2" ] || fail 'Partition name mismatch.'
    [ "$(cat "$d/start"):$(cat "$d/size")" = "$3:$4" ] || fail 'Partition geometry mismatch.'
done
battery=$(cat /sys/class/power_supply/battery/capacity)
case "$battery" in [0-9]|[1-9][0-9]|100) ;; *) fail 'Battery reading unavailable.' ;; esac
[ "$battery" -ge 5 ] || fail 'Battery below 5 percent.'
ui 'SM-P580 mainline update @VERSION@'
# Match this boot adaptation to the installed read-only Android system base.
ui 'Verifying installed Android base...'
h=$(sha256sum /dev/block/mmcblk0p18)
[ "${h%% *}" = '@SYSTEM_HASH@' ] || fail 'This package requires the matching P580 Android 17 system base.'
stage=$(mktemp -d /tmp/p580-ota.XXXXXX)
boot=/dev/block/mmcblk0p9
cleanup() { blockdev --setro "$boot"; rm -f "$stage/boot.img"; rmdir "$stage"; }
trap cleanup EXIT
unzip -p "$package" boot.img > "$stage/boot.img" || fail 'Cannot extract boot image.'
[ "$(stat -c %s "$stage/boot.img")" = 33554432 ] || fail 'Wrong boot image length.'
h=$(sha256sum "$stage/boot.img")
[ "${h%% *}" = '@BOOT_HASH@' ] || fail 'Boot image checksum mismatch.'
ui 'Installing boot image. User data is retained.'
blockdev --setrw "$boot"
dd if="$stage/boot.img" of="$boot" bs=1048576 conv=fsync || fail 'Boot write failed.'
sync
h=$(sha256sum "$boot")
[ "${h%% *}" = '@BOOT_HASH@' ] || fail 'Boot readback checksum mismatch.'
blockdev --setro "$boot"
printf 'P580 OTA @VERSION@ boot=@BOOT_HASH@ status=success\n' > /cache/recovery/p580-last-update
sync
ui 'P580 boot update installed and verified.'
exit 0
