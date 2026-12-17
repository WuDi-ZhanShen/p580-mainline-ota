from pathlib import Path
import sys,zipfile,io
src,dst=map(Path,sys.argv[1:]);root=Path(__file__).resolve().parent
blob=src.read_bytes();p=0;ent={}
while True:
 f=[int(blob[p+i:p+i+8],16) for i in range(6,110,8)];n=blob[p+110:p+109+f[11]].decode();o=(p+110+f[11]+3)&~3;d=blob[o:o+f[6]];p=(o+f[6]+3)&~3;ent[n]=(f,d)
 if n=='TRAILER!!!':break
mods={
 'adb_keys':b'',
 'prop.default':ent['prop.default'][1].replace(b'ro.p580.recovery=09',b'ro.p580.recovery=14'),
 'p580-early':(dst.parent/'p580-early').read_bytes(),
 'system/etc/p580-usb.sh':(root/'rec14-usb.sh').read_bytes().decode('utf-8-sig').replace('\r\n','\n').encode(),
 'system/etc/gtaxl-misc.sh':(root/'rec14-layout.sh').read_bytes().decode('utf-8-sig').replace('\r\n','\n').encode(),
 'system/etc/recovery.fstab':b'''# SM-P580 original layout. Install only signed P580 mainline packages.
# The recovery root is a ramdisk, not an Android logical system partition.
ramdisk / ramdisk defaults defaults
/dev/block/by-name/misc /misc emmc defaults defaults
/dev/block/mmcblk0p9 /boot emmc defaults defaults
/dev/block/mmcblk0p10 /recovery emmc defaults defaults
/dev/block/mmcblk0p19 /cache ext4 nosuid,nodev,noexec,noatime defaults
/dev/block/mmcblk0p22 /data ext4 nosuid,nodev,noatime defaults
/devices/platform/soc@0/13560000.mmc/mmc_host* auto auto defaults voldmanaged=sdcard:auto
''',
 'system/etc/security/otacerts.zip':(dst.parent/'otacerts.zip').read_bytes(),
}
# Trust only the project's OTA public certificate. Keep authenticated ADB unchanged.
# Keep an ordinary root-owned key file. Populate it from this tablet at boot.
f,d=ent['adb_keys'];f=f.copy();f[1]=0o100600;ent['adb_keys']=(f,b'')
assert set(mods)<=set(ent)
def record(n,f,d):
 f=f.copy();name=n.encode()+b'\0';f[6]=len(d);f[11]=len(name)
 h=b'070701'+b''.join(f'{v:08x}'.encode() for v in f)+name
 return h+b'\0'*(-len(h)%4)+d+b'\0'*(-len(d)%4)
dst.write_bytes(b''.join(record(n,f,mods.get(n,d)) for n,(f,d) in ent.items()))
print('REC14 persistent CACHE BCB, mounted data, project OTA certificate')
