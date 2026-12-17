import hashlib, os, struct, zipfile
from pathlib import Path
if not __debug__: raise RuntimeError('Run with Python assertions enabled')
image=Path(os.environ['DONOR_IMAGE']).read_bytes()
assert hashlib.sha256(image).hexdigest()=='501ff94d83f042da899a7bf800d395eea340854bdf69623712ddab2144b95eca'
base=2048+0x100000
magic,flags,_,_,_,_,_,offset,size,_,_=struct.unpack_from('<8s10I',image,base)
assert magic==b'GXPAYLD1' and flags==1
ramdisk=image[base+offset:base+offset+size]
assert hashlib.sha256(ramdisk).hexdigest()=='99b10c304b6ad70cde327b0e1cae8b827b7127a106adda86d993020ffe97c789'
Path('ramdisk').write_bytes(ramdisk)
cert=(Path(__file__).resolve().parents[1]/'tools/release.x509.pem').read_bytes()
assert cert.startswith(b'-----BEGIN CERTIFICATE-----') and b'PRIVATE KEY' not in cert
with zipfile.ZipFile('otacerts.zip','w') as z:
    z.writestr(zipfile.ZipInfo('p580-release.x509.pem'),cert)
