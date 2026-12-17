#!/bin/bash
set -euo pipefail
S=$(dirname "$(realpath "$0")")
REV=14
K=$(realpath "${KERNEL_SRC:?set KERNEL_SRC to the P580 kernel source}")
F="$K/scripts/dtc/libfdt"
L=$(realpath "${LOADER_SRC:?set LOADER_SRC to the gtaxl loader source}")
PUB=$(realpath "${KERNEL_OUT:?set KERNEL_OUT to the kernel build directory}")
export DONOR_IMAGE=$(realpath "${DONOR_IMAGE:?set DONOR_IMAGE to the donor recovery}")
export P580_TEMPLATE=$(realpath "${P580_TEMPLATE:?set P580_TEMPLATE to a compatible P580 recovery}")
T=$(realpath -m "${OUT:-$S/out}")
mkdir -p "$T"
cd "$T"
python3 "$S/extract.py"
dtc -q -I dts -O dtb "$S/rec14.dts" -o diag.dtb
cp "$PUB/p580-modules/p580-battery.ko" .
lz4 -q -f -l -12 --favor-decSpeed "$PUB/arch/arm64/boot/Image" Image.lz4
strings p580-battery.ko | grep -F "vermagic=$(cat "$PUB/include/config/kernel.release") "

sd=/soc@0/mmc@13560000
fdtput -t s diag.dtb "$sd" status okay
fdtput -t u diag.dtb "$sd" max-frequency 200000000
fdtput -t s diag.dtb /soc@0/i2c@10510000/pmic@66/regulators/ldo2 regulator-name vqmmc_microsd
test "$(fdtget diag.dtb "$sd" status)" = okay

if [[ "$REV" == 14 ]]; then
    mode=/soc@0/system-controller@10480000/reboot-mode
    test "$(fdtget -t s diag.dtb "$mode" compatible)" = syscon-reboot-mode
    test "$(fdtget -t x diag.dtb "$mode" offset)" = 80c
    test "$(fdtget -t x diag.dtb "$mode" mode-recovery)" = 12345674
    # The displayed "Reboot system now" issues the observed userrequested,recovery
    # restart command. Linux normalizes punctuation to '-' for the OF lookup.
    for key in normal userrequested userrequested-recovery; do
        fdtput -t x diag.dtb "$mode" "mode-$key" 12345670
        test "$(fdtget -t x diag.dtb "$mode" "mode-$key")" = 12345670
    done
fi
lz4 -q -d -c ramdisk > donor.cpio
aarch64-linux-gnu-gcc -static -Os -Wall -Wextra -Werror -Wno-unused-function -s "$S/rec${REV}-early.c" -o p580-early
python3 "$S/rec14-base-ramdisk.py" donor.cpio base.cpio
python3 "$S/rec14-ramdisk.py" base.cpio recovery.cpio
xz --threads=4 --check=crc32 -6 -c recovery.cpio > recovery.cpio.xz
xz -t recovery.cpio.xz
test "$(stat -c %s recovery.cpio.xz)" -lt 15300000
cat > payload.S <<'EOF'
.section .payload,"a"
.global kernel_lz4, kernel_end, board, board_end, initrd, initrd_end
kernel_lz4: .incbin "Image.lz4"
kernel_end:
.balign 8
board: .incbin "diag.dtb"
board_end:
.balign 4096
initrd: .incbin "recovery.cpio.xz"
initrd_end:
EOF
sed '/_end = \.;$/ { /\t_end = \.;$/a\        .payload 0x40180000 : { KEEP(*(.payload)) }
}' "$L/linker.lds" > rec.lds
echo 'ASSERT(initrd_end <= 0x42700000, "payload overflow")' >>rec.lds
objs=()
for file in "$L"/{start.S,mmu.c,lz4.c,libc.c} "$F"/{fdt,fdt_ro,fdt_rw,fdt_wip}.c "$S/rec${REV}-loader.c" payload.S; do
 obj=$(basename "$file").o
 clang --target=aarch64-none-elf -ffreestanding -fno-builtin -nostdinc \
        -isystem "$(clang -print-resource-dir)/include" -I "$L/include" -I "$F" -I "$L" \
        -O2 -Wall -Werror -mgeneral-regs-only -mstrict-align -fno-pic -fno-pie -mcmodel=small \
        -fno-stack-protector -fno-asynchronous-unwind-tables -ffunction-sections \
        -DRAW_SIZE="$(stat -c %s "$PUB/arch/arm64/boot/Image")" -c "$file" -o "$obj"
 objs+=("$obj")
done
ld.lld -T rec.lds --gc-sections -static -nostdlib -o rec.elf "${objs[@]}"
llvm-nm -n rec.elf > rec.map
llvm-objcopy -O binary rec.elf rec.bin
stat -c '%n %s' rec.bin recovery.cpio.xz
python3 "$S/rec14-pack.py" "$T" "$REV"
