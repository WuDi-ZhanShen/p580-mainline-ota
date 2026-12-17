#!/usr/bin/env python3
"""Run the real installer map reader on synthetic files. No devices or privileges needed."""
from pathlib import Path
import subprocess, tempfile

source = (Path(__file__).resolve().parent / 'update-binary.sh').read_text()
parser = source[source.index('case "$package" in'):source.index('unzip -p')]
script = '''set -eu
fail() { echo "$*" >&2; exit 1; }
stage=$PWD
package=@$PWD/block.map
''' + parser.replace('/cache/recovery/block.map', '$PWD/block.map').replace('/dev/block/mmcblk0p22', '$PWD/userdata')
with tempfile.TemporaryDirectory() as tmp:
    stage = Path(tmp)
    blocks = [bytes([i])*4096 for i in range(6)]
    (stage/'userdata').write_bytes(b''.join(blocks))
    def check(mapping, expected=None):
        (stage/'block.map').write_text(f'{stage}/userdata\n' + mapping)
        result = subprocess.run(['sh', '-c', script], cwd=stage, capture_output=True)
        if expected is None:
            assert result.returncode != 0, mapping
        else:
            assert not result.returncode, result.stderr
            assert (stage/'package.zip').read_bytes() == expected, mapping
    check('4096 4096\n1\n0 1\n', blocks[0])
    check('8195 4096\n2\n4 6\n1 2\n', blocks[4]+blocks[5]+blocks[1][:3])
    check('8192 4096\n2\n1 2\n3 4\n', blocks[1]+blocks[3])
    bad = ['1:2 3','1 2:3','00 1','2 2','-1 0','2 3 4','2 1','2812928 2812929','9 10','1 3','1 2\n3 4','1 2\ntail']
    for line in bad:
        check('4096 4096\n1\n'+line+('' if line.endswith('tail') else '\n'))
    for header in ['0 4096','04096 4096','67108865 4096','4096 512','4096 4096 1','x 4096']:
        check(header+'\n1\n1 2\n')
    for count in ['0','2','x','16385']:
        check('4096 4096\n'+count+'\n1 2\n')
    print('PASS: 3 valid maps, 22 malformed, incomplete or out-of-bounds maps rejected')
