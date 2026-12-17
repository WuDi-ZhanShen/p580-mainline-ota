#!/system/bin/sh
# SM-P580 original physical layout. CACHE and USERDATA hold update state and files.
set -eu
export PATH=/system/bin
mkdir -p /dev/block/by-name
for i in $(seq 1 35); do
    [ -b /dev/block/mmcblk0p22 ] && break
    sleep 0.1
done
for spec in '9 BOOT 122880 65536' '10 RECOVERY 188416 77824' '18 SYSTEM 393216 7323648' '19 CACHE 7716864 409600' '22 USERDATA 8259584 22503424'; do
    set -- $spec
    dir=/sys/class/block/mmcblk0p$1
    test "$(sed -n 's/^PARTNAME=//p' "$dir/uevent")" = "$2"
    test "$(cat "$dir/start")" = "$3"
    test "$(cat "$dir/size")" = "$4"
done
for i in $(seq 1 22); do blockdev --setro /dev/block/mmcblk0p$i; done
for i in 19 22; do blockdev --setrw /dev/block/mmcblk0p$i; done
mount -t ext4 -o nosuid,nodev,noexec,noatime,errors=remount-ro /dev/block/mmcblk0p19 /cache
mount -t ext4 -o nosuid,nodev,noatime,errors=remount-ro /dev/block/mmcblk0p22 /data
mkdir -p /cache/recovery
# Discard legacy recovery command files only at first migration, before creating BCB.
if [ ! -e /cache/.p580-bcb ]; then
    rm -f /cache/recovery/command
    truncate -s 1048576 /cache/.p580-bcb
fi
test ! -L /cache/.p580-bcb
test "$(stat -c %s /cache/.p580-bcb)" = 1048576
chmod 0600 /cache/.p580-bcb
loop=$(losetup -f --show /cache/.p580-bcb)
ln -s "$loop" /dev/block/by-name/misc
# Use a key already authorized by this device, never an embedded developer key.
# A read-only ramdisk must not prevent an SD installation. ADB still requires authentication.
keys=/data/misc/adb/adb_keys
if [ -f "$keys" ] && [ ! -L "$keys" ] && [ "$(stat -c %u "$keys")" = 1000 ] && [ "$(stat -c %s "$keys")" -le 65536 ]; then
    if cat "$keys" > /dev/p580-adb-keys && chmod 0444 /dev/p580-adb-keys; then
        mount -o bind /dev/p580-adb-keys /adb_keys || echo 'Could not bind authorized ADB keys' >&2
    fi
fi
sync
setprop p580.recovery.layout ok
