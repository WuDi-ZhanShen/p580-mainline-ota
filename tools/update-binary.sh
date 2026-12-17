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
# This exact LP image ends at 3400 MiB. Ignore unused physical partition slack.
case '@SYSTEM_HASH@' in
    13a9f7e9381cf1d9bb24cf5720eebc8de4da84b56a01e934c6e648844d9d3861)
        set -o pipefail
        h=$(dd if=/dev/block/mmcblk0p18 bs=1048576 count=3400 status=none | sha256sum) || fail 'SYSTEM read failed.' ;;
    *) h=$(sha256sum /dev/block/mmcblk0p18) ;;
esac
[ "${h%% *}" = '@SYSTEM_HASH@' ] || fail 'This package requires the matching P580 Android 17 system base.'
stage=$(mktemp -d /tmp/p580-ota.XXXXXX)
boot=/dev/block/mmcblk0p9
cleanup() { blockdev --setro "$boot"; rm -f "$stage/boot.img" "$stage/package.zip"; rmdir "$stage"; }
trap cleanup EXIT
# Recovery supplies an @block.map path for updates imported inside Android.
case "$package" in
    @*)
        map=${package#@}
        [ "$map" = /cache/recovery/block.map ] || fail 'Unexpected update block map.'
        exec 3< "$map"
        IFS= read -r device <&3 || fail 'Missing mapped device.'
        [ "$device" = /dev/block/mmcblk0p22 ] || fail 'Unexpected mapped device.'
        read -r bytes blocksize extra <&3 || fail 'Missing block-map size.'
        case "$bytes" in ''|*[!0-9]*|0?*) fail 'Invalid mapped package size.' ;; esac
        [ "${#bytes}" -le 9 ] && [ "$bytes" -ge 28 ] && [ "$bytes" -le 67108864 ] || fail 'Mapped package size exceeds BOOT OTA limit.'
        [ "$blocksize" = 4096 ] && [ -z "$extra" ] || fail 'Unsupported block-map block size.'
        IFS= read -r count <&3 || fail 'Missing range count.'
        case "$count" in ''|*[!0-9]*|0?*) fail 'Invalid range count.' ;; esac
        [ "${#count}" -le 5 ] && [ "$count" -ge 1 ] && [ "$count" -le 16384 ] || fail 'Range count exceeds limit.'
        i=0; total=0
        : > "$stage/package.zip"
        while [ "$i" -lt "$count" ]; do
            read -r first end extra <&3 || fail 'Truncated block map.'
            # uncrypt records logical file order. Physical extents can run backwards.
            case "$first" in ''|*[!0-9]*|0?*) fail 'Invalid block start.' ;; esac
            case "$end" in ''|*[!0-9]*|0?*) fail 'Invalid block end.' ;; esac
            [ "${#first}" -le 7 ] && [ "${#end}" -le 7 ] && [ -z "$extra" ] || fail 'Invalid block range length.'
            [ "$end" -gt "$first" ] && [ "$end" -le 2812928 ] || fail 'Block range outside USERDATA.'
            blocks=$((end-first)); total=$((total+blocks))
            [ "$total" -le $(((bytes+4095)/4096)) ] || fail 'Mapped data exceeds declared size.'
            dd if="$device" bs=4096 skip="$first" count="$blocks" status=none >> "$stage/package.zip" || fail 'Cannot read mapped update.'
            i=$((i+1))
        done
        extra=; if IFS= read -r extra <&3 || [ -n "$extra" ]; then fail 'Unexpected block-map data.'; fi
        exec 3<&-
        [ "$total" -eq $(((bytes+4095)/4096)) ] || fail 'Incomplete mapped update.'
        [ "$(stat -c %s "$stage/package.zip")" -eq $((total*4096)) ] || fail 'Short mapped update read.'
        truncate -s "$bytes" "$stage/package.zip"
        package="$stage/package.zip"
        ;;
esac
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
