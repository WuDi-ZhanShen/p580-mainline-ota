# SM-P580 mainline Android OTA

Development tooling and update feed for gtanotexlwifi. KernelSU is not included.

## Current status

The dedicated REC12 and REC14 can read a 128 GB exFAT microSD card, browse its directories and install an OTA ZIP from it. Whole-file signature verification and BOOT readback passed on the development tablet. The SD card controller and its dedicated regulator are enabled in the Recovery device tree.

Only the BOOT partition is updated by the current tooling. It requires the exact Android 17 SYSTEM base specified in the package manifest and the original P580 partition layout. User data is retained. This is a development integration, with full-ROM packaging still in progress.

Two local Android Updater installations (dev101 to dev102 and dev102 to dev103) completed on REC12. Android imported the ZIP, ran uncrypt, rebooted to Recovery, installed the signed BOOT image and returned to Android. The dev103 readback matched the package. Android booted with SELinux enforcing and authenticated ADB. Recovery currently uses permissive SELinux. A modified ZIP failed Recovery signature verification and installation was cancelled. Always decline a signature override.

On REC14, dev104 was installed from microSD and dev105 through Android Updater local import. The menu reboot returned to Android and the local OTA rebooted automatically. dev105 successfully checked the empty online list via jsDelivr after GitHub Raw timed out. A complete online download and installation is not yet tested. The feed is intentionally empty while public images are being prepared. Do not use a T580 repartition package on the P580.

## Recovery requirement

Use [P580 REC14](recovery/) for new tests. REC12 is the minimum known working version. Do not use REC13: it failed to enumerate after restart. REC10 and REC11 contain a null-pointer crash during signed-package installation. REC12 declares its RAM root in recovery.fstab, avoiding that crash. The development REC12 image contains a lab ADB public key and other device-specific settings, so it is not published here as a general-use binary.

For SD-card installation, use **Apply update → Choose from disk**, browse to the ZIP and confirm. The tested filesystem is exFAT. Other filesystems and adopted-storage decryption have not been tested. Keep ZIP signature verification enabled. A failure means the package has not been authenticated by the expected project key.

## Local update transport

Recovery can pass either a ZIP path (including microSD) or `@/cache/recovery/block.map` from Android. The installer reconstructs mapped packages in RAM in logical order, including physically out-of-order extents. It accepts only the expected USERDATA partition, 4096-byte blocks and packages up to 64 MiB. It verifies the signed BOOT digest before enabling writes. The updated installer passed the dev105 local update. A non-monotonic physical extent sequence was separately tested on the host.

Run `python3 tools/test_block_map.py` on Linux to test the actual parser against temporary files. The test uses no block devices. Use `python3 tools/ota_tools.py verify <package.zip>` to check a package against the project certificate.

## Packaging

The tools require Python 3, cryptography and OpenSSL. The signing private key stays outside this repository. Use `python3 tools/ota_tools.py --help` for build, verify and feed commands. A package carries whole-file RSA/SHA256 signing, metadata.pb, a BOOT digest and a SYSTEM-base digest. Recovery checks the layout and a battery threshold of 5 percent before writing BOOT.

The public certificate in tools/release.x509.pem is the project trust anchor. Never publish its private key, a Git credential, an ADB authorization key, factory radio addresses or an EFS image.

The new installed Lineage updater consumes a top-level JSON array. The feed tools match that schema. Online delivery is considered ready only after a released image passes device-side update validation.
