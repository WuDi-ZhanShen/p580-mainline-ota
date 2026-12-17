#!/usr/bin/env python3
"""Exercise the full install write branch on temporary regular files, never block devices."""
import hashlib, json, re, subprocess, sys, tempfile, zipfile
from pathlib import Path
from full_ota import BASE, INSTALL, SIZE, installer

pkg = Path(sys.argv[1]).resolve()
with zipfile.ZipFile(pkg) as z:
    m = json.loads(z.read('p580-manifest.json'))
    s = installer(m).decode()
    if s.encode() != z.read(INSTALL) or m['base_system_sha256'] != BASE:
        raise ValueError('Not the expected installer')
# Use a generated template, not arbitrary supplied shell code.
if not re.fullmatch('[A-Za-z0-9._-]+', str(m['version'])) or len(m['chunks']) != 107:
    raise ValueError('Bad version or chunk count')
for i, (name, length, sha) in enumerate(m['chunks']):
    if type(length) is not int or name != 'system/%03d.raw' % i or length != min(32 << 20, SIZE-(i << 25)) or not re.fullmatch('[a-f0-9]{64}',sha):
        raise ValueError('Invalid chunk')
if not re.fullmatch('[a-f0-9]{64}',m['boot_sha256']):
    raise ValueError('Invalid boot digest')
script = '''set -euo pipefail
package=$1
stage=$PWD/fs
mkdir "$stage"
sys=$PWD/system
boot=$PWD/boot
ui() { echo "$*"; }
fail() { ui "$*"; exit 1; }
check_idle() { test -f "$1" && ! test -L "$1"; }
blockdev() { check_idle "$2"; echo "$*" >> access; }
''' + s[s.index('cleanup() {'):]
script = script.replace('$(cat /sys/class/power_supply/battery/capacity)', '85').replace('/cache/recovery/p580-last-update', 'last-update').replace('\nsync\n', '\n')
if '/dev/block' in script or '/sys/' in script:
    raise ValueError('Unmocked device path')
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    boot = root/'boot'; system = root/'system'
    boot.write_bytes(b'old')
    with system.open('wb') as f:
        f.seek(SIZE); f.write(b'untouched slack')
    def run(code, ok):
        res = subprocess.run(['bash','-c',code,'test',str(pkg)],cwd=tmp)
        if (res.returncode == 0) != ok:
            raise RuntimeError('Unexpected installer exit code')
    run(script.replace(m['chunks'][0][2], '0'*64), False)
    assert boot.read_bytes() == b'old' and '--setrw' not in (root/'access').read_text()
    run(script, True)
    with system.open('rb') as f:
        h = hashlib.sha256()
        for _ in range(SIZE >> 20):
            h.update(f.read(1<<20))
        assert h.hexdigest() == BASE and f.read() == b'untouched slack'
    assert hashlib.sha256(boot.read_bytes()).hexdigest() == m['boot_sha256']
    (root/'access').write_text('')
    run(script, True)
    assert (('--setrw '+str(system)) in (root/'access').read_text()) == bool(m.get('rewrite_system'))
    print('PASS: rejected incorrect digest before write, installed mismatched SYSTEM, preserved slack, verified BOOT, verified matching-base policy')
