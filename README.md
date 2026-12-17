# SM-P580 mainline Android OTA

Development tooling and update feed for gtanotexlwifi. KernelSU is not included.

## Current status

The dedicated REC12 and REC14 can read a 128 GB exFAT microSD card, browse its directories and install an OTA ZIP from it. Whole-file signature verification and BOOT readback passed on the development tablet. The SD card controller and its dedicated regulator are enabled in the Recovery device tree.

Small Android OTA ZIPs update BOOT and require an exact Android 17 SYSTEM base. Full development ZIPs carry SYSTEM and BOOT and require local installation from microSD with REC14. Neither format repartitions the device or formats user data. This does **not** imply compatibility with arbitrary existing user data.

Two local Android Updater installations (dev101 to dev102 and dev102 to dev103) completed on REC12. Android imported the ZIP, ran uncrypt, rebooted to Recovery, installed the signed BOOT image and returned to Android. The dev103 readback matched the package. Android booted with SELinux enforcing and authenticated ADB. Recovery currently uses permissive SELinux. A modified ZIP failed Recovery signature verification and installation was cancelled. Always decline a signature override.

On REC14, dev104 was installed from microSD and dev105 and dev106 through Android Updater local import. The menu reboot returned to Android and the local OTA rebooted automatically. dev105 successfully checked the empty online list via jsDelivr after GitHub Raw timed out. A complete online download and installation is not yet tested. The feed is intentionally empty while public images are being prepared. Do not use a T580 repartition package on the P580.

## Recovery requirement

Use [P580 REC14](recovery/) for new tests. REC12 is the minimum known working version for BOOT-only updates. Full packages require REC14. Do not use REC13: it failed to enumerate after restart. REC10 and REC11 contain a null-pointer crash during signed-package installation. REC12 declares its RAM root in recovery.fstab, avoiding that crash. The development REC12 image contains a lab ADB public key and other device-specific settings, so it is not published here as a general-use binary.

For SD-card installation, use **Apply update → Choose from disk**, browse to the ZIP and confirm. The tested filesystem is exFAT. Other filesystems and adopted-storage decryption have not been tested. Keep ZIP signature verification enabled. A failure means the package has not been authenticated by the expected project key.

## Local update transport

Recovery can pass either a ZIP path (including microSD) or `@/cache/recovery/block.map` from Android. The installer reconstructs mapped packages in RAM in logical order, including physically out-of-order extents. It accepts only the expected USERDATA partition, 4096-byte blocks and packages up to 64 MiB. It verifies the signed BOOT digest before enabling writes. The updated installer passed the dev105 local update. A non-monotonic physical extent sequence was separately tested on the host.

Run `python3 tools/test_block_map.py` on Linux to test the actual parser against temporary files. The test uses no block devices. Use `python3 tools/ota_tools.py verify <package.zip>` to check a package against the project certificate.

## Packaging

The tools require Python 3, cryptography and OpenSSL. The signing private key stays outside this repository. Use `python3 tools/ota_tools.py --help` for build, verify and feed commands. A package carries whole-file RSA/SHA256 signing, metadata.pb, a BOOT digest and a SYSTEM-base digest. Recovery checks the layout and a battery threshold of 5 percent before writing BOOT.

The public certificate in tools/release.x509.pem is the project trust anchor. Never publish its private key, a Git credential, an ADB authorization key, factory radio addresses or an EFS image.

The new installed Lineage updater consumes a top-level JSON array. The feed tools match that schema. Online delivery is considered ready only after a released image passes device-side update validation.

## Full package (development only)

REC14 installed the dev107 full ZIP from a 128 GB exFAT microSD card on the 16 GB SM-P580 rev02. Whole-file RSA verification passed, SYSTEM already matched and was not rewritten, BOOT readback matched and Android 17 started with enforcing SELinux and authenticated ADB. BOOT checks ext4 structure rather than a single filesystem UUID. The non-matching SYSTEM path was exercised using regular files on Linux and again in REC14 on an exFAT microSD card. The REC14 rehearsal verified and wrote all 107 pieces, checked the 3400 MiB result and verified the temporary BOOT file in 268 seconds. Real BOOT and SYSTEM stayed read-only throughout this rehearsal. No migration from a different eMMC base has been tested. This is **not** a tested migration path from stock or another ROM. Only the original partition geometry, mountable unencrypted 4 KiB ext4 DATA and ext4 CACHE have been tested. There is no automatic data wipe, A/B fallback or power-loss rollback. Recovery itself is permissive. No binary distribution is implied.

Use Linux, Python 3.11+, cryptography, OpenSSL and GNU head. Supply the exact clean 3,565,158,400-byte Android 17 LP image, **not** a backup of a tablet partition. Pass `--system-sha256 13a9f7e9381cf1d9bb24cf5720eebc8de4da84b56a01e934c6e648844d9d3861` to `ota_tools.py build` when building the matching BOOT ZIP. Only this known digest selects a 3400 MiB prefix check; other BOOT digests retain the old full-partition check. BOOT packages for the full installer must declare `base_system_bytes`. Use a signing key trusted by the target Recovery; the repository only supplies the public certificate.

```sh
python3 tools/full_ota.py full.zip --system "$CLEAN_LP_IMAGE" --boot-ota boot-signed.zip --key "$SIGNING_KEY" --cert "$CERT"
python3 tools/full_ota.py full.zip --cert "$CERT"
python3 tools/test_full.py full.zip
```

Verification pins the supplied certificate, checks the signed bytes, every payload, archive layout and the installer against this checkout. Use the same tool revision as the build. The optional Linux test runs a file-backed version of the write path with temporary regular files; allow at least 4 GiB of scratch space, bash and unzip. It tests a corrupt piece, a different SYSTEM, preservation of the unused tail and an already matching SYSTEM.

Full ZIPs are not Android `block.map` updates. The installer stages BOOT, checks the local base and, when needed, checks all 107 SYSTEM chunks before enabling writes. It rechecks each piece (at most 32 MiB) before writing, then reads back SYSTEM before installing and verifying BOOT. Data, EFS, partition table, Recovery and bootloader are not installation targets. Recovery may log a missing `super` partition during generic probing: this adaptation uses the existing physical SYSTEM partition instead. Verify the final install status; never override a failed signature check.

## dev108 full-write test

Pass `--rewrite-system` at build time to include a signed **always rewrite** installer. This is for testing a complete reinstall without first corrupting the existing partition. Without this flag the matching-base skip remains the default. Neither mode formats DATA. The additional write wears eMMC and should not be the normal update path.

On the same rev02 unit the dev108 ZIP passed RSA verification and REC14 wrote the actual 3400 MiB SYSTEM payload and BOOT from exFAT in 261 seconds. Independent readback of both matched their expected SHA-256 digests. Recovery remained unchanged. The boot-only trial had previously reached Android with ASV working, but the first attempt restarted once; the observed persisted reason was `Checkpoint commit failed`. A separate test then created a new empty ext4 USERDATA with a fresh UUID after full installation. On this tablet the full install and first-run wizard on blank DATA were confirmed over reauthorized USB ADB. Android reported boot count 1, both setup flags set, enforcing SELinux, secure ADB, a non-debuggable build, mounted microSD and no user-installed apps. No checkpoint commit failure was observed on that clean boot. Do not confuse this with a successful migration from another ROM.
