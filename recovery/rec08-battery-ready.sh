#!/system/bin/sh
# Keep ADB independent of this gate. Wait for a real sample, not just a sysfs file.
export PATH=/system/bin
base=/sys/class/power_supply/battery
waited=0
while [ "$waited" -lt 160 ]; do
    if IFS= read -r present < "$base/present" && [ "$present" = 1 ] &&
       IFS= read -r capacity < "$base/capacity"; then
        case "$capacity" in
            [0-9]|[1-9][0-9]|100)
                printf '<6>P580_REC08 battery ready: %s%% after %s checks\n' "$capacity" "$waited" > /dev/kmsg
                setprop p580.recovery.battery ready
                exit 0
                ;;
        esac
    fi 2>/dev/null
    sleep 0.25
    waited=$((waited+1))
done
printf '<4>P580_REC08 battery sample timed out; starting diagnostic menu\n' > /dev/kmsg
setprop p580.recovery.battery timeout
