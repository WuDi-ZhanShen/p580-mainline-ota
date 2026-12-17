#!/usr/bin/env python3
"""SM-P580 signed BOOT OTA utilities. Private signing keys are external inputs."""
from __future__ import annotations
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile
from urllib.parse import urlsplit
import zipfile

HERE = Path(__file__).resolve().parent
DEVICE = 'gtanotexlwifi'

def sha256(data):
    return hashlib.sha256(data).hexdigest()

def protobuf(number, value):
    def varint(n):
        b = bytearray()
        while n > 127:
            b.append((n & 127) | 128)
            n >>= 7
        b.append(n)
        return bytes(b)
    if isinstance(value, int):
        return varint(number << 3) + varint(value)
    if isinstance(value, str):
        value = value.encode()
    return varint(number << 3 | 2) + varint(len(value)) + value

def https_url(value):
    u = urlsplit(value)
    if u.scheme != 'https' or not u.hostname or u.username or u.password or u.fragment or any(c.isspace() for c in value):
        raise ValueError('An HTTPS URL without credentials, fragments or whitespace is required')
    return value

def verify(path, certificate):
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import pkcs7, Encoding
    if Path(path).stat().st_size > 64 << 20:
        raise ValueError('BOOT packages are limited to 64 MiB. For full packages use full_ota.py')
    data = Path(path).read_bytes()
    if len(data) < 28:
        raise ValueError('Truncated OTA')
    signature_start, marker, comment_size = struct.unpack('<H2sH', data[-6:])
    if marker != b'\xff\xff' or not (6 < signature_start <= comment_size <= 65535):
        raise ValueError('Invalid Android OTA signature footer')
    eocd_at = len(data) - comment_size - 22
    if eocd_at < 0 or data[eocd_at:eocd_at + 4] != b'PK\x05\x06':
        raise ValueError('ZIP end record is missing')
    if struct.unpack('<H', data[eocd_at + 20:eocd_at + 22])[0] != comment_size:
        raise ValueError('ZIP comment length does not match footer')
    if b'PK\x05\x06' in data[eocd_at + 4:]:
        raise ValueError('Ambiguous ZIP end record')
    signature = data[-signature_start:-6]
    cert = x509.load_pem_x509_certificate(Path(certificate).read_bytes())
    included = pkcs7.load_der_pkcs7_certificates(signature)
    if len(included) != 1 or included[0].public_bytes(Encoding.DER) != cert.public_bytes(Encoding.DER):
        raise ValueError('Unexpected OTA signing certificate')
    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        (directory / 'signature.der').write_bytes(signature)
        (directory / 'content').write_bytes(data[:eocd_at + 20])
        subprocess.run(['openssl', 'cms', '-verify', '-binary', '-inform', 'DER', '-in', str(directory / 'signature.der'), '-content', str(directory / 'content'), '-noverify', '-out', os.devnull], check=True, capture_output=True)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if archive.testzip() is not None:
            raise ValueError('ZIP integrity failure')
        manifest = json.loads(archive.read('p580-manifest.json'))
        if manifest['device'] != DEVICE or manifest['update_scope'] != 'boot' or manifest['kernel_su']:
            raise ValueError('Unsupported package scope')
        boot = archive.read('boot.img')
        if len(boot) != 33554432 or sha256(boot) != manifest['boot_sha256']:
            raise ValueError('BOOT payload integrity failure')
        if len(archive.read('META-INF/com/android/metadata.pb')) == 0:
            raise ValueError('Missing updater metadata')
    return dict(manifest, package_sha256=sha256(data), package_size=len(data))

def build(args):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.serialization import pkcs7
    if args.output.exists():
        raise ValueError('Output exists. Choose a new package filename')
    if not re.fullmatch(r'[a-f0-9]{64}', args.system_sha256):
        raise ValueError('Expected the known LP base digest or a whole SYSTEM partition SHA256')
    for value in (args.fingerprint, args.incremental, args.security_patch):
        if not value or '\n' in value or '\r' in value:
            raise ValueError('Invalid build metadata')
    if args.timestamp <= 0 or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', args.security_patch):
        raise ValueError('Invalid timestamp or security patch level')
    boot = args.boot.read_bytes()
    if len(boot) != 33554432 or boot[:8] != b'ANDROID!':
        raise ValueError('Expected a padded 32 MiB Android boot image')
    boot_hash = sha256(boot)
    script = (HERE / 'update-binary.sh').read_text().replace('@VERSION@', args.incremental).replace('@BOOT_HASH@', boot_hash).replace('@SYSTEM_HASH@', args.system_sha256)
    # The incremental string is used only as literal UI text and success metadata.
    if not re.fullmatch(r'[A-Za-z0-9._-]+', args.incremental):
        raise ValueError('Incremental identifier contains unsupported characters')
    state = b''.join(protobuf(n, v) for n, v in [(1, DEVICE), (2, args.fingerprint), (3, args.incremental), (4, args.timestamp), (5, str(args.sdk)), (6, args.security_patch)])
    metadata_pb = protobuf(1, 2) + protobuf(5, protobuf(1, DEVICE)) + protobuf(6, state)
    metadata = '\n'.join(['ota-type=BLOCK', 'ota-required-cache=0', f'pre-device={DEVICE}', f'post-build={args.fingerprint}', f'post-build-incremental={args.incremental}', f'post-sdk-level={args.sdk}', f'post-security-patch-level={args.security_patch}', f'post-timestamp={args.timestamp}', ''])
    manifest = dict(device=DEVICE, version=args.incremental, recovery_minimum=12, base_system_sha256=args.system_sha256, boot_sha256=boot_hash, kernel_su=False, retains_userdata=True, update_scope='boot', timestamp=args.timestamp, sdk=args.sdk, security_patch=args.security_patch)
    if args.system_sha256 == '13a9f7e9381cf1d9bb24cf5720eebc8de4da84b56a01e934c6e648844d9d3861':
        manifest['base_system_bytes'] = 3400 << 20
    memory = io.BytesIO()
    with zipfile.ZipFile(memory, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for name, contents in [('META-INF/com/android/metadata', metadata), ('META-INF/com/android/metadata.pb', metadata_pb), ('META-INF/com/google/android/update-binary', script), ('p580-manifest.json', json.dumps(manifest, indent=2)), ('boot.img', boot)]:
            archive.writestr(name, contents)
    raw = memory.getvalue()
    key = serialization.load_pem_private_key(args.key.read_bytes(), None)
    certificate = x509.load_pem_x509_certificate(args.cert.read_bytes())
    if key.public_key().public_numbers() != certificate.public_key().public_numbers():
        raise ValueError('Certificate does not match signing key')
    signature = pkcs7.PKCS7SignatureBuilder().set_data(raw[:-2]).add_signer(certificate, key, hashes.SHA256()).sign(serialization.Encoding.DER, [pkcs7.PKCS7Options.DetachedSignature, pkcs7.PKCS7Options.Binary, pkcs7.PKCS7Options.NoAttributes])
    comment = b'P580 mainline OTA\0' + signature
    comment += struct.pack('<H2sH', len(signature) + 6, b'\xff\xff', len(comment) + 6)
    if len(comment) > 65535 or b'PK\x05\x06' in comment:
        raise ValueError('Signature cannot be represented by the Android OTA footer')
    signed = raw[:-2] + struct.pack('<H', len(comment)) + comment
    args.output.write_bytes(signed)
    try:
        result = verify(args.output, args.cert)
    except Exception:
        args.output.unlink()
        raise
    args.output.with_suffix('.manifest.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))

def feed(args):
    https_url(args.url)
    manifest = verify(args.package, args.cert)
    with zipfile.ZipFile(args.package) as archive:
        metadata = dict(line.split('=', 1) for line in archive.read('META-INF/com/android/metadata').decode().splitlines() if '=' in line)
    # This installed Updater version consumes a JSON array of NetworkUpdate objects.
    result = [dict(datetime=int(metadata['post-timestamp']), type='UNOFFICIAL', version='24.0', files=[dict(filename=args.package.name, os_patch_level=metadata['post-security-patch-level'], os_sdk_level=int(metadata['post-sdk-level']), sha256=manifest['package_sha256'], size=manifest['package_size'], url=args.url)])]
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(args.output)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('verify', 'feed'):
        p = sub.add_parser(name)
        p.add_argument('package', type=Path)
        p.add_argument('--cert', type=Path, default=HERE / 'release.x509.pem')
        if name == 'feed':
            p.add_argument('--url', required=True)
            p.add_argument('--output', required=True, type=Path)
    p = sub.add_parser('build')
    for name in ('boot', 'key', 'cert', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    for name in ('system-sha256', 'fingerprint', 'incremental', 'security-patch'):
        p.add_argument('--' + name, required=True)
    p.add_argument('--timestamp', type=int, required=True)
    p.add_argument('--sdk', type=int, default=37)
    args = parser.parse_args()
    if args.command == 'build':
        build(args)
    elif args.command == 'feed':
        feed(args)
    else:
        print(json.dumps(verify(args.package, args.cert), indent=2))

if __name__ == '__main__':
    main()
