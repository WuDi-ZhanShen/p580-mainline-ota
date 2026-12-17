#!/usr/bin/env python3
"""Build/verify the REC14 microSD development package without buffering a ROM in RAM."""
import argparse, hashlib, json, os, shutil, struct, subprocess, tempfile, zipfile
from pathlib import Path
from ota_tools import verify as verify_boot

HERE = Path(__file__).resolve().parent
BASE = '13a9f7e9381cf1d9bb24cf5720eebc8de4da84b56a01e934c6e648844d9d3861'
SIZE = 3400 << 20
CHUNK = 32 << 20
INSTALL = 'META-INF/com/google/android/update-binary'
META = ['META-INF/com/android/metadata', 'META-INF/com/android/metadata.pb']

def require(value, message):
    if not value:
        raise ValueError(message)

def payload(src, dest):
    require(src.stat().st_size == SIZE, 'Unexpected length of SYSTEM image')
    digest = hashlib.sha256()
    chunks = []
    with src.open('rb') as f, zipfile.ZipFile(dest, 'x', zipfile.ZIP_DEFLATED, compresslevel=5) as z:
        while data := f.read(CHUNK):
            name = 'system/%03d.raw' % len(chunks)
            z.writestr(name, data)
            digest.update(data)
            chunks.append([name, len(data), hashlib.sha256(data).hexdigest()])
    require(digest.hexdigest() == BASE, 'Wrong SYSTEM image')
    return chunks

def installer(m):
    common = (HERE / 'update-binary.sh').read_text()
    start = common[:common.index('# Match this boot')].replace('REC12 or later', 'REC14')
    end = common[common.index("ui 'Installing boot image."):].replace('P580 boot update', 'P580 full package')
    calls = []
    for i, (name, length, sha) in enumerate(m['chunks']):
        calls.append(f'    part {name} {length} {sha} {32*i}')
    body = (HERE / 'full-install.sh.in').read_text().replace('@CHUNKS@', '\n'.join(calls))
    if m.get('rewrite_system') is True:
        # Test a complete write without deliberately damaging the installed system first.
        begin = body.index("ui 'Checking installed Android system...'")
        finish = body.index("    ui 'Checking all SYSTEM pieces")
        body = body[:begin] + "ui 'Full reinstall: rewriting SYSTEM even when already matched.'\n{\n" + body[finish:]
        body = body.replace('\nfi\ncheck_idle "$boot"', '\n}\ncheck_idle "$boot"')
    return (start + body + end).replace('@SYSTEM_HASH@', BASE).replace('@BOOT_HASH@', m['boot_sha256']).replace('@VERSION@', str(m['version'])).encode()

def cms(path, count, options):
    # openssl cms defaults to detached signatures. Feed only through the EOCD comment length offset.
    with subprocess.Popen(['head', '-c', str(count), str(path)], stdout=subprocess.PIPE) as stream:
        subprocess.run(['openssl', 'cms', *options], stdin=stream.stdout, check=True)
        require(stream.wait() == 0, 'Failed to stream signed bytes')

def sign(path, cert, key, temp):
    sig = temp / 'sig.der'
    length = path.stat().st_size - 2
    cms(path, length, ['-sign', '-binary', '-noattr', '-md', 'sha256', '-signer', str(cert), '-inkey', str(key), '-outform', 'DER', '-out', str(sig)])
    data = sig.read_bytes()
    comment = b'P580 full OTA\0' + data
    comment += struct.pack('<H2sH', len(data)+6, b'\xff\xff', len(comment)+6)
    require(len(comment) <= 65535 and b'PK\x05\x06' not in comment, 'Invalid comment')
    with path.open('r+b') as f:
        f.seek(length-20)
        end = f.read(22)
        require(end[:4] == b'PK\x05\x06' and end[-2:] == b'\0\0', 'Unexpected ZIP footer')
        f.seek(length)
        f.write(struct.pack('<H', len(comment)) + comment)

def verify(path, cert):
    size = path.stat().st_size
    with path.open('rb') as f, tempfile.TemporaryDirectory() as tmp:
        f.seek(-6, 2)
        n, marker, length = struct.unpack('<H2sH', f.read(6))
        require(6 < n <= length and marker == b'\xff\xff', 'Bad signature footer')
        f.seek(-22-length, 2)
        tail = f.read()
        require(tail[:4] == b'PK\x05\x06' and b'PK\x05\x06' not in tail[4:] and tail[20:22] == struct.pack('<H', length), 'Bad end record')
        sig = Path(tmp) / 'sig.der'
        sig.write_bytes(tail[-n:-6])
        cms(path, size-length-2, ['-verify', '-binary', '-nointern', '-certfile', str(cert), '-noverify', '-inform', 'DER', '-in', str(sig), '-content', '/dev/stdin', '-out', os.devnull])
    with zipfile.ZipFile(path) as z:
        m = json.loads(z.read('p580-manifest.json'))
        require(m['device'] == 'gtanotexlwifi' and m['update_scope'] == 'system+boot' and m['base_system_bytes'] == SIZE and m['base_system_sha256'] == BASE, 'Unknown target')
        require(m['recovery_minimum'] == 14 and m['kernel_su'] is False and m['retains_userdata'] is True, 'Invalid scope')
        actual = []
        h = hashlib.sha256()
        for i, off in enumerate(range(0, SIZE, CHUNK)):
            name = 'system/%03d.raw' % i
            require(z.getinfo(name).file_size == min(CHUNK, SIZE-off), 'Bad chunk size')
            data = z.read(name)
            h.update(data)
            actual.append([name, len(data), hashlib.sha256(data).hexdigest()])
        require(h.hexdigest() == BASE and actual == m['chunks'], 'Bad SYSTEM payload')
        entries = META + [INSTALL, 'boot.img', 'p580-manifest.json'] + [p[0] for p in actual]
        require(sorted(z.namelist()) == sorted(entries) and all(z.read(n) for n in META), 'Unexpected archive layout')
        boot = z.read('boot.img')
        require(len(boot) == 32<<20 and hashlib.sha256(boot).hexdigest() == m['boot_sha256'], 'Bad BOOT payload')
        require(z.read(INSTALL) == installer(m), 'Installer differs from template')
    with path.open('rb') as f:
        return dict(m, package_size=size, package_sha256=hashlib.file_digest(f,'sha256').hexdigest())

def assemble(boot_zip, cert, key, path, chunks, temp, rewrite_system=False):
    b = verify_boot(boot_zip, cert)
    require(b.get('base_system_bytes') == SIZE and b['base_system_sha256'] == BASE, 'Incompatible BOOT update')
    with zipfile.ZipFile(boot_zip) as src, zipfile.ZipFile(path, 'a', zipfile.ZIP_DEFLATED) as z:
        m = json.loads(src.read('p580-manifest.json'))
        m.update(update_scope='system+boot', recovery_minimum=14, chunks=chunks, transport='REC14-microSD')
        if rewrite_system:
            m['rewrite_system'] = True
        for name in META + ['boot.img']:
            z.writestr(name, src.read(name))
        z.writestr(INSTALL, installer(m))
        z.writestr('p580-manifest.json', json.dumps(m, indent=2))
    sign(path, cert, key, temp)
    return verify(path, cert)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('package', type=Path)
    p.add_argument('--cert', type=Path, default=HERE / 'release.x509.pem')
    p.add_argument('--system', type=Path)
    p.add_argument('--boot-ota', type=Path)
    p.add_argument('--key', type=Path)
    p.add_argument('--rewrite-system', action='store_true', help='Build a full reinstall ZIP. Always rewrite SYSTEM. Never wipe DATA.')
    a = p.parse_args()
    if a.system or a.boot_ota or a.key or a.rewrite_system:
        require(a.system and a.boot_ota and a.key and not a.package.exists(), 'Provide all inputs and a new output path')
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/'full.zip'
            m = assemble(a.boot_ota, a.cert, a.key, path, payload(a.system, path), Path(td), a.rewrite_system)
            with path.open('rb') as src, a.package.open('xb') as out:
                shutil.copyfileobj(src, out, 1<<20)
            a.package.with_suffix('.manifest.json').write_text(json.dumps(m,indent=2)+'\n')
    else:
        m = verify(a.package, a.cert)
    print(m['package_sha256'], m['package_size'], len(m['chunks']), 'chunks')

if __name__ == '__main__':
    main()
