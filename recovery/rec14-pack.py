from pathlib import Path
import os, hashlib, lzma, struct, sys
p=Path(__file__).resolve().parent
b=Path(sys.argv[1]); pg=2048
rev=sys.argv[2] if len(sys.argv)>2 else "03"
assert rev=="14"
raw=Path(os.environ['P580_TEMPLATE']).read_bytes()
assert len(raw)==77824*512 and raw.startswith(b'ANDROID!')
u=lambda n:struct.pack('<I',n)
pad=lambda x:x+b'\0'*(-len(x)%pg)
k,ka,r,ra,s,sa,ta,pages,d,ver=struct.unpack_from('<10I',raw,8)
assert (ka,ra,s,sa,ta,pages,d)==(0x10008000,0x11000000,0,0x10f00000,0x10000100,2048,0x37800)
at=pg+len(pad(bytes(k)))+len(pad(bytes(r)))
dtb=raw[at:at+d];assert dtb[:12]==b'DTBH\x02\0\0\0\x02\0\0\0'
assert raw[at+len(pad(dtb)):at+len(pad(dtb))+16]==b'SEANDROIDENFORCE'
assert hashlib.sha1(raw[pg:pg+k]+u(k)+raw[pg+len(pad(bytes(k))):pg+len(pad(bytes(k)))+r]+u(r)+u(0)+dtb+u(d)).digest()==raw[576:596]
loader=(b/'rec.bin').read_bytes(); xz=(b/'recovery.cpio.xz').read_bytes()
assert lzma.decompress(xz)==(b/'recovery.cpio').read_bytes()
syms={x[2]:int(x[0],16) for x in (l.split() for l in (b/'rec.map').read_text().splitlines()) if len(x)==3}
base=syms['_start'];assert base==0x40080000 and base+len(loader)==syms['initrd_end']<0x42700000
assert loader[syms['kernel_lz4']-base:syms['kernel_end']-base]==(b/'Image.lz4').read_bytes()
assert loader[syms['board']-base:syms['board_end']-base]==(b/'diag.dtb').read_bytes()
assert loader[syms['initrd']-base:]==xz
assert not {'pmic_read','gpt_find','emmc_read','ext4_read_file','set_asv'}.intersection(syms)
# Keep a small outer archive in the P580 boot header as in the proven Android BOOT.
fields=[0,0,0,0,1,0,0,0,0,0,0,11,0]
trailer=b'070701'+b''.join(f'{v:08x}'.encode() for v in fields)+b'TRAILER!!!\0'
outer=lzma.compress(trailer.ljust(512,b'\0'),format=lzma.FORMAT_XZ,check=lzma.CHECK_CRC32)
assert hashlib.sha256(dtb).hexdigest()=='29bd1a5d4b4a3ec2cb2d75ea8b3747867c050bd29be92b528c19f54874820840'
# Build a clean header. Never copy command-line data or padding from a device.
header=bytearray(pg)
struct.pack_into('<8s10I16s512s',header,0,b'ANDROID!',0,ka,0,ra,0,sa,ta,pg,d,537133364,b'SRPPG02A000RU',b'buildvariant=eng')
header[8:12]=u(len(loader));header[16:20]=u(len(outer))
parts=(loader,outer,b'',dtb)
header[576:596]=hashlib.sha1(b''.join(z+u(len(z)) for z in parts)).digest()
img=bytes(header)+b''.join(pad(z) for z in parts)+b'SEANDROIDENFORCE'
assert len(img)<=len(raw)
(b/f'P580-rev02-LineageREC{rev}.img').write_bytes(img.ljust(len(raw),b'\0'))
print('PASS original P580 RECOVERY DTBH and boot header; exact P580 kernel, DTB and verified donor ramdisk embedded')
print('Bytes:',len(img),'SHA256:',hashlib.sha256(img.ljust(len(raw),b'\0')).hexdigest())
