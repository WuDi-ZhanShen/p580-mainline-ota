// SPDX-License-Identifier: GPL-2.0-only
/* SM-P580, rev02 only. Recovery loader. No partition I/O. */
#include <libfdt.h>
#include "loader.h"
#define KERNEL_ADDR 0x50000000UL
#define KERNEL_LIMIT 0x02a00000UL
#define FDT_ADDR 0x4a000000UL
#define FDT_SPACE 0x00100000UL
extern const char kernel_lz4[], kernel_end[], board[], board_end[], initrd[], initrd_end[];
/* S-BOOT's 1200 x 1920, 4800-byte stride scanout; stay within its top 88 lines. */
static void stage(unsigned int n, uint32_t pixel, int cache)
{
    volatile uint32_t *fb = (volatile uint32_t *)0x67000000UL;
    for (unsigned int y = 8; y < 88; y++) {
        volatile uint32_t *p = fb + 1200*y + 16 + 192*n;
        for (unsigned int i=0; i<160; i++) p[i] = pixel;
        if (cache) for (unsigned int i=0; i<160; i+=16)
            asm volatile("dc cvac, %0" : : "r"(p+i) : "memory");
    }
    asm volatile("dsb sy" ::: "memory");
}
static void __attribute__((noreturn)) stop(unsigned int n, int cache)
{
    stage(n, 0xffff2020, cache);
    for (;;) asm volatile("wfi");
}
void __attribute__((noreturn)) loader_main(const void *unused)
{
    void *fdt = (void *)FDT_ADDR;
    const char *args = "console=tty0 rdinit=/p580-early loglevel=4 consoleblank=0 "
                       "clk_ignore_unused regulator_ignore_unused maxcpus=8 "
                       "extcon_sm5502.boot_redetect=0 log_buf_len=4M printk.devkmsg=on "
                       "loop.max_part=7 rw vt.global_cursor_default=0 "
                       "drm_kms_helper.fbdev_emulation=0 "
                       "androidboot.serialno=P580REC14 androidboot.boot_devices=soc@0/13540000.mmc "
                       "androidboot.hardware=gtanotexlwifi androidboot.verifiedbootstate=orange "
                       "androidboot.init_fatal_reboot_target=bootloader androidboot.init_fatal_panic=false "
                       "androidboot.selinux=permissive enforcing=0";
    long n;
    int chosen;
    (void)unused;
    if ((unsigned long)initrd_end > 0x42700000UL || mmu_enable()) stop(1, 0);
    n = lz4_legacy_decompress(kernel_lz4, (unsigned long)kernel_end-(unsigned long)kernel_lz4,
                              (void *)KERNEL_ADDR, KERNEL_LIMIT);
    if (n != RAW_SIZE || *(volatile uint32_t *)(KERNEL_ADDR + 56) != 0x644d5241 ||
        *(volatile uint64_t *)(KERNEL_ADDR + 16) > KERNEL_LIMIT) stop(2, 1);
    if (fdt_check_header(board) || fdt_totalsize(board) != (unsigned long)board_end-(unsigned long)board ||
        fdt_open_into(board, fdt, FDT_SPACE) || fdt_node_check_compatible(fdt, 0, "samsung,gtanotexlwifi")) stop(3, 1);
    chosen = fdt_path_offset(fdt, "/chosen");
    if (chosen < 0 || fdt_setprop_string(fdt, chosen, "bootargs", args) ||
        fdt_setprop_u64(fdt, chosen, "linux,initrd-start", (unsigned long)initrd) ||
        fdt_setprop_u64(fdt, chosen, "linux,initrd-end", (unsigned long)initrd_end) || fdt_pack(fdt)) stop(3, 1);
    mmu_disable();
    jump_to_kernel(KERNEL_ADDR, FDT_ADDR);
}
