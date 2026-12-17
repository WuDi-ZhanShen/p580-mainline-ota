# SM-P580 rev02 — Lineage Recovery 14 adaptation

REC14 is the port revision, not the Android version. This adapts a LineageOS 24.0 recovery ramdisk to the original Samsung SM-P580 rev02 layout. It is **not** a full ROM, an official LineageOS release or a generic T580 image. No repartitioning is supported. Do not flash the donor recovery.

## Tested on hardware

The development image booted with the independently built 7.3.8 kernel and matching monitor module, showed 82% battery, authenticated ADB using existing Android authorizations, mounted a 128 GB exFAT microSD, verified the project certificate and installed dev104 from **Apply update → Choose from disk**. BOOT readback matched. **Reboot system now** returned to Android. The next local Updater installation booted dev105 automatically. Recovery uses permissive SELinux and root ADB for previously authorized hosts. Android uses enforcing SELinux. The port currently expects accessible, unencrypted ext4 DATA and CACHE. It is not tested for encrypted data, formatting, restore, other filesystem types or other board revisions. A recovery log warning about missing `super` is possible: this original physical layout has SYSTEM rather than a dedicated super partition. The BOOT installer checks physical partition names and geometry independently.

## Inputs (supplied locally, never checked in)

* Build `WuDi-ZhanShen/android_kernel_samsung_gtanotexlwifi_mainline` using `bash p580/build.sh`. Point KERNEL_SRC to that checkout, KERNEL_OUT to its output. The Recovery DTS is a sanitized flattened snapshot from the SM-P580 Exynos7870 port based on alessandro-fontana/linux-exynos7870, 405038d55f42f9389d614bd2060851ac3561141e. It is separate from the Android DTS.
* LOADER_SRC: alessandro-fontana/android_external_gtaxl-loader, b6d03feb8e0036a9ed1d0bd5c982d522ee85213b. This repository provides the replacement entry logic; the upstream tree supplies the startup assembly, headers, linker script, MMU, LZ4 and C helpers.
* DONOR_IMAGE: gtaxlwifi-recovery.img from the December 8, 2026 LineageOS 24.0 mainline build. SHA-256 `501ff94d83f042da899a7bf800d395eea340854bdf69623712ddab2144b95eca`. Only the ramdisk is extracted. The donor kernel, charger module list and OTA trust store are not used.
* P580_TEMPLATE: a 39,845,888-byte P580 recovery image with a compatible Samsung DTBH. Only the validated DTBH is reused; the header is rebuilt. Expected DTBH SHA-256 `29bd1a5d4b4a3ec2cb2d75ea8b3747867c050bd29be92b528c19f54874820840`. A template is a local build input, not something to upload.
* `../tools/release.x509.pem` is the public trust anchor. If maintaining your own fork, substitute your public certificate and sign packages with the matching private key kept outside the tree.

## Offline build

Install the kernel build dependencies plus `lz4`, `xz-utils`, `device-tree-compiler`, `binutils`, `gcc-aarch64-linux-gnu`, `clang`, `llvm`, `lld` and Python 3. Run from the repository root on Linux. Use a dedicated output directory. Leave Python assertions enabled.

```sh
export KERNEL_SRC=/path/to/kernel KERNEL_OUT=/path/to/kernel-output
export LOADER_SRC=/path/to/android_external_gtaxl-loader
export DONOR_IMAGE=/path/to/gtaxlwifi-recovery.img
export P580_TEMPLATE=/path/to/P580-recovery.img
export OUT="$PWD/recovery/out"
bash recovery/build.sh
sha256sum "$OUT/P580-rev02-LineageREC14.img"
```

The script builds an image only. It has no USB or flashing step. The portable build completed on Ubuntu. Compared with the hardware-tested build, kernel bytes and decompiled DT matched; ramdisk entries matched apart from ZIP encoding of the same public certificate. The portable output is not a byte-identical, independently flashed release. Do not override failed signature verification.
